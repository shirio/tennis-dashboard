"""
engine/parallel.py
Run parts of the site build on every core.

The build loads ~4 GB of crawl data once and then does work that is
independent per state (sitedata/) and per player (players/). Workers are
forked, so they see everything already loaded without copying it; only
results travel back.

BUILD_WORKERS=1 runs everything in one process (easier to debug).
"""
from __future__ import annotations

import gc
import multiprocessing as mp
import os
import sys
import traceback


def workers(each_mb: int = 0) -> int:
    """How many processes to use: BUILD_WORKERS, else every core, but no more than fit in the free memory at each_mb
    apiece (what a worker adds to the shared data by touching it). 1 where fork isn't available."""
    if "fork" not in mp.get_all_start_methods():
        return 1
    if n := os.environ.get("BUILD_WORKERS"):
        return max(1, int(n))
    n = os.cpu_count() or 1
    if each_mb:
        try:
            with open("/proc/meminfo") as f:
                free_kb = next(int(ln.split()[1]) for ln in f if ln.startswith("MemAvailable"))
            n = min(n, free_kb // 1024 // each_mb)
        except (OSError, StopIteration):
            n = min(n, 2)
    return max(1, n)


class _Failed:
    def __init__(self, text: str):
        self.text = text


def _take(conn, proc):
    """The worker's next message; its error (or sudden death, e.g. out of memory) stops the build."""
    try:
        got = conn.recv()
    except EOFError:
        proc.join()
        raise RuntimeError(f"a build worker died (exit code {proc.exitcode})") from None
    if isinstance(got, _Failed):
        raise RuntimeError("a build worker failed:\n" + got.text)
    return got


def run(target, n: int, then=None) -> list:
    """Fork n workers running target(i, sync) and return what each returns, in worker order.

    target may call sync(value) once: the parent collects every worker's value, calls then(values) and hands its
    result back to each worker, which carries on. That is how states learn each other's links halfway."""
    ctx = mp.get_context("fork")
    sys.stdout.flush()
    sys.stderr.flush()
    # Everything loaded so far leaves the garbage collector's reach: workers never walk it, so its memory stays shared
    gc.collect()
    gc.freeze()

    def child(i, conn):
        gc.enable()  # only what this worker makes itself: the loaded data is frozen

        def sync(value):
            conn.send(value)
            return conn.recv()
        try:
            conn.send(target(i, sync) if then else target(i, None))
        except BaseException:  # noqa: BLE001 - reported by the parent
            conn.send(_Failed(traceback.format_exc()))
        finally:
            sys.stdout.flush()
            conn.close()
            os._exit(0)

    procs, conns = [], []
    try:
        for i in range(n):
            here, there = ctx.Pipe()
            p = ctx.Process(target=child, args=(i, there), daemon=True)
            p.start()
            there.close()
            procs.append(p)
            conns.append(here)
        if then:
            back = then([_take(c, p) for c, p in zip(conns, procs)])
            for c in conns:
                c.send(back)
        out = [_take(c, p) for c, p in zip(conns, procs)]
        for p in procs:
            p.join()
        return out
    finally:
        for p in procs:
            if p.is_alive():
                p.terminate()
        gc.unfreeze()


def counter():
    """A number workers share: next(counter) hands out 0, 1, 2... so each picks up the next job when free."""
    v = mp.get_context("fork").Value("i", 0)

    def take() -> int:
        with v.get_lock():
            v.value += 1
            return v.value - 1
    return take
