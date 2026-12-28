"""engine/parallel.py: forked workers return in order, can trade values halfway, and a failure stops the build."""
import pytest

from engine import parallel

pytestmark = pytest.mark.skipif(parallel.workers() < 2, reason="needs fork")


def test_results_come_back_in_worker_order():
    assert parallel.run(lambda i, _sync: i * 10, 3) == [0, 10, 20]


def test_sync_hands_every_worker_the_merged_value():
    assert parallel.run(lambda i, sync: (i, sync({i})), 3, lambda got: set().union(*got)) == \
        [(i, {0, 1, 2}) for i in range(3)]


def test_counter_gives_each_job_to_one_worker():
    take = parallel.counter()

    def work(_i, _sync):
        out = []
        while (k := take()) < 20:
            out.append(k)
        return out
    assert sorted(sum(parallel.run(work, 4), [])) == list(range(20))


def test_a_worker_error_reaches_the_build():
    def work(i, sync):
        if i == 1:
            raise ValueError("bad state")
        return sync(i)
    with pytest.raises(RuntimeError, match="bad state"):
        parallel.run(work, 3, sum)


def test_a_killed_worker_stops_the_build():
    import os
    with pytest.raises(RuntimeError, match="died"):
        parallel.run(lambda i, _sync: os._exit(9) if i else 0, 2)


def test_workers_setting(monkeypatch):
    monkeypatch.setenv("BUILD_WORKERS", "1")
    assert parallel.workers() == 1
