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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.site_deploy import GENERATED  # noqa: E402


def git(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", "user.name=staging", "-c", "user.email=staging@localhost", *args],
                          capture_output=True, **{"check": True, **kw})


def add(number: int, base: str, head: str) -> bool:
    """Commit what the pull request changed since it left main (base..head); False, changing nothing, if it clashes."""
    names = git("diff", "--no-renames", "--name-only", "-z", base, head).stdout.decode().split("\0")
    files = [f for f in names if f and not GENERATED.match(f)]
    if not files:
        return True
    patch = git("diff", "--no-renames", "--binary", "--full-index", base, head, "--", *files).stdout
    if git("apply", "--3way", "--cached", input=patch, check=False).returncode:
        git("reset", "--quiet", "--hard")
        return False
    git("commit", "--quiet", "--allow-empty", "--message", f"Pull request {number}")
    git("reset", "--quiet", "--hard")   # the patch went to the index only, since data/ may not be checked out
    return True


def main(repo: str) -> None:
    # oldest first; nothing from forks, whose code must not run next to the bucket's keys
    pulls = [p for p in json.load(sys.stdin) if (p["head"]["repo"] or {}).get("full_name") == repo and not p["draft"]]
    for p in sorted(pulls, key=lambda p: p["number"]):
        head = p["head"]["sha"]
        base = subprocess.run(["gh", "api", f"repos/{repo}/compare/main...{head}?per_page=1", "--jq", ".merge_base_commit.sha"],
                              capture_output=True, check=True, text=True).stdout.strip()
        git("fetch", "--quiet", "--depth=1", "--filter=blob:none", "origin", base, head)
        ok = add(p["number"], base, head)
        print(f"- {'added' if ok else 'LEFT OUT, clashes with an earlier one:'} #{p['number']} {p['title']}")


if __name__ == "__main__":
    main(sys.argv[1])
