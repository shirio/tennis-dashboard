"""Put every open pull request on top of main in the current checkout, for staging.tennismenace.app/all/.

    gh api "repos/<owner>/<repo>/pulls?state=open&per_page=100" | python3 scripts/combine_prs.py <owner>/<repo>

Only source files are combined: the generated pages (scripts/site_deploy.py GENERATED) are rebuilt afterwards, so their
conflicts never matter. Each pull request becomes one commit. One that clashes with an earlier one is left out and
named in the output, and still has its own /pr-<number>/ preview. Works on a shallow, sparse checkout.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.site_deploy import GENERATED  # noqa: E402


def git(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "user.name=staging", "-c", "user.email=staging@localhost", *args],
                          capture_output=True, **{"check": True, **kw})


def add(number: int, base: str, head: str) -> bool:
    """Commit what the pull request changed since it left main (base..head); False, changing nothing, if it clashes."""
    raw = git("diff", "--no-renames", "--raw", "--no-abbrev", "-z", base, head).stdout.decode().split("\0")
    changes = {f: r.split() for r, f in zip(raw[::2], raw[1::2]) if not GENERATED.match(f)}  # [:mode, mode, blob, blob, kind]
    if not changes:
        return True
    now = {}  # what's here now: {file: blob}
    for line in filter(None, git("ls-files", "-s", "-z", "--", *changes).stdout.decode().split("\0")):
        meta, f = line.split("\t", 1)
        now[f] = meta.split()[1]
    # a file nobody else changed is taken as it is; making a patch of the big data files takes over a minute
    same = {f: c for f, c in changes.items() if now.get(f, "0" * 40) == c[2]}
    index = "".join(f"{c[1]} {c[3]}\t{f}\0" for f, c in same.items())
    git("update-index", "-z", "--index-info", input=index.encode())
    files = [f for f in changes if f not in same]
    if files:
        patch = git("diff", "--no-renames", "--binary", "--full-index", base, head, "--", *files).stdout
        if git("apply", "--3way", "--cached", input=patch, check=False).returncode:
            git("reset", "--quiet", "--hard")
            return False
    git("commit", "--quiet", "--allow-empty", "--message", f"Pull request {number}")
    git("reset", "--quiet", "--hard")   # the changes went to the index only, since data/ may not be checked out
    for f, c in changes.items():
        if c[4] == "D":
            Path(f).unlink(missing_ok=True)
    return True


def left_main(head: str) -> str:
    """The commit where a pull request left main. From the commits alone: GitHub's compare refuses one that changes
    thousands of generated pages (#506, 2026-12-29). In a repository of its own, since commits without their files here
    would make git ask for those files one by one."""
    url = git("remote", "get-url", "origin").stdout.decode().strip()
    config = git("rev-parse", "--path-format=absolute", "--git-path", "config").stdout.decode().strip()
    with tempfile.TemporaryDirectory() as t:
        git("init", "--quiet", "--bare", t)
        git("-C", t, "config", "include.path", config)  # the checkout's sign-in
        git("-C", t, "fetch", "--quiet", "--filter=tree:0", url, "main", head)
        main = git("-C", t, "rev-parse", "FETCH_HEAD").stdout.decode().strip()
        return git("-C", t, "merge-base", main, head).stdout.decode().strip()


def main(repo: str) -> None:
    # oldest first; nothing from forks, whose code must not run next to the bucket's keys
    pulls = [p for p in json.load(sys.stdin) if (p["head"]["repo"] or {}).get("full_name") == repo and not p["draft"]]
    for p in sorted(pulls, key=lambda p: p["number"]):
        head = p["head"]["sha"]
        base = left_main(head)
        git("fetch", "--quiet", "--depth=1", "--filter=blob:none", "origin", base, head)
        ok = add(p["number"], base, head)
        print(f"- {'added' if ok else 'LEFT OUT, clashes with an earlier one:'} #{p['number']} {p['title']}")


if __name__ == "__main__":
    main(sys.argv[1])
