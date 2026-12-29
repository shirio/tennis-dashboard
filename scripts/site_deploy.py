"""Decide how much work a site deploy needs, and build the quick kind.

    python3 scripts/site_deploy.py plan <live commit or ""> <changed files on stdin>   -> none | quick | full
    python3 scripts/site_deploy.py quick <_site folder>
    python3 scripts/site_deploy.py icons <_site folder>
    python3 scripts/site_deploy.py differing <_site folder> <"md5;path" lines on stdin>    -> paths that aren't in the list

A full deploy rebuilds every page from the crawl data. Most changes don't need that: player pages link assets/ at
stable addresses, so new CSS or JS, FAQ text or Sectionals dates only touch a handful of files. "quick" writes just
those. The few root pages that carry a ?v=<hash> on their asset links are redone too: the small ones from
engine/site_pages.py, and the big directories by swapping the hash in the live copy (already downloaded into _site).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Rebuilt by every deploy that needs them, so the committed copies never decide anything
GENERATED = re.compile(r"(players|sitedata)/|[a-z]{2}_directory\.html$|"
                       r"(index|leagues|league|team|match|playoff|explorer|schedule|matchups|team-matchups|faq)\.html$")
QUICK = re.compile(r"assets/|engine/faq_body\.html$|data/schedule/events-|[^/]+\.html$")
# Code and data the build reads. Anything not listed here or above (notes, docs, tests, scrapers) isn't on the site.
FULL = re.compile(r"engine/(?!test_)|data/|scripts/(site_deploy|make_sitemap)\.py$|\.github/(workflows/deploy-r2\.yml|actions/build-site/)")


def plan(live: str, files: list[str]) -> str:
    """The smallest deploy that puts these changed files on the site; full when we don't know what is live."""
    if not live:
        return "full"
    need = "none"
    for f in files:
        if GENERATED.match(f):
            continue
        if QUICK.match(f):
            need = "quick"
        elif FULL.match(f):
            return "full"
    return need


def quick(site: Path) -> None:
    """Fill _site with the files a quick deploy uploads. sitedata/states.js and *_directory.html are there already,
    downloaded from the live site."""
    import json
    import shutil
    from engine import schedule, site_pages
    js = (site / "sitedata" / "states.js").read_text(encoding="utf-8")
    states = [tuple(x) for x in json.loads(js[js.index("["):js.rindex("]") + 1])]
    root = Path(".")
    if not root.joinpath("sitedata").is_dir():
        root.joinpath("sitedata").mkdir()
    site_pages.write_shells(states)
    schedule.write_all(out=site / "sitedata")
    for f in root.glob("*.html"):
        if not f.name.endswith("_directory.html"):  # the committed directories are Nevada-only builds
            shutil.copy(f, site / f.name)
    shutil.copytree("assets", site / "assets", dirs_exist_ok=True)
    root_icons(site)
    n = 0
    for f in site.glob("*_directory.html"):
        old = f.read_text(encoding="utf-8")
        new = re.sub(r"assets/([\w.-]+)\?v=[0-9a-f]+", lambda m: f"assets/{m[1]}{site_pages.asset_v(m[1])}", old)
        n += new != old
        f.write_text(new, encoding="utf-8")
    print(f"quick deploy: {len(list(site.glob('*.html')))} root pages, {n} directories with new asset links")


def root_icons(site: Path) -> None:
    """/apple-touch-icon.png and /favicon.ico, where phones and link previews look when they don't read a page's own icon
    links (Shirin, 2026-12-29). Made from assets/, so a new icon changes all of them."""
    import shutil
    import struct
    shutil.copy("assets/apple-touch-icon.png", site / "apple-touch-icon.png")
    png = Path("assets/favicon-32.png").read_bytes()
    # an .ico holding the 32px PNG as it is
    (site / "favicon.ico").write_bytes(struct.pack("<3H4B2H2I", 0, 1, 1, 32, 32, 0, 0, 1, 32, len(png), 22) + png)


def differing(site: Path, listing) -> list[str]:
    """Files in _site that the live site doesn't have, or has with other contents. One listing of the bucket answers
    this in seconds; rclone's own --compare-dest asks about every file separately, 25 minutes for the whole site."""
    import hashlib
    live = dict(reversed(x.rstrip("\n").split(";", 1)) for x in listing if ";" in x)
    return [name for f in sorted(site.rglob("*")) if f.is_file()
            for name in [f.relative_to(site).as_posix()] if live.get(name) != hashlib.md5(f.read_bytes()).hexdigest()]


if __name__ == "__main__":
    if sys.argv[1] == "plan":
        print(plan(sys.argv[2], [x.strip() for x in sys.stdin if x.strip()]))
    elif sys.argv[1] == "icons":
        root_icons(Path(sys.argv[2]))
    elif sys.argv[1] == "differing":
        sys.stdout.writelines(f"{x}\n" for x in differing(Path(sys.argv[2]), sys.stdin))
    else:
        quick(Path(sys.argv[2]))
