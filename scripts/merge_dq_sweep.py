#!/usr/bin/env python3
"""
scripts/merge_dq_sweep.py
Put the markers a DQ sweep read (scrapers/tl_dq_sweep.py) into data/dq_marks.json, and list every player with a
(DQ) tag who isn't in data/dq_known.json yet, whether the sweep or a regular match pull found the tag. A (DQ) tag
makes a player a D, so Shirin sees that list before the change merges.

    python3 scripts/merge_dq_sweep.py data/dq_sweep/<date>.json [--accept]

Exits with 2 when there are new ones. --accept adds them to data/dq_known.json, once she has been told.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
MARKS, KNOWN = ROOT / "data" / "dq_marks.json", ROOT / "data" / "dq_known.json"


def add_marks(marks: dict, sweep: dict) -> int:
    """Add a sweep's scorecard markers to dq_marks.json's content; how many were new or different."""
    n = 0
    for y, cards in (sweep.get("cards") or {}).items():
        for mk, c in cards.items():
            for name, mark in (c.get("marks") or {}).items():
                if mark in ("DQ", "DQ*", "*") and marks.setdefault(y, {}).setdefault(mk, {}).get(name) != mark:
                    marks[y][mk][name] = mark
                    n += 1
    return n


def tagged(crawl: dict, year: int) -> dict[str, dict]:
    """{"<year>|<name>|<district>": {teams, lines, awarded}} for the players a scorecard tags (DQ) or (DQ)*.
    A championship line is listed under the player's league district when they have one."""
    from engine.crawl_events import dq_names
    rows = []
    for mk, m in crawl["matches"].items():
        for ln in m.get("lines") or []:
            for n in dq_names(ln):
                t = m["teams"][0 if n in (ln.get("players_home") or []) else 1]
                rows.append((n, t, (ln.get("marks") or {}).get(n, "").endswith("*")))
    home = {}
    for n, t, _ in rows:
        if not t.startswith("CHAMP|"):
            home.setdefault(n, t.split("|")[0])
    out = {}
    for n, t, star in rows:
        area = home.get(n, "CHAMP") if t.startswith("CHAMP|") else t.split("|")[0]
        e = out.setdefault(f"{year}|{n}|{area}", {"teams": [], "lines": 0, "awarded": 0})
        e["lines"] += 1
        e["awarded"] += star
        if t not in e["teams"]:
            e["teams"].append(t)
    return out


def main():
    from engine.crawl_events import crawl_years, load_crawl
    ap = argparse.ArgumentParser()
    ap.add_argument("sweep", type=Path, nargs="*")
    ap.add_argument("--accept", action="store_true")
    a = ap.parse_args()
    marks = json.loads(MARKS.read_text())
    n = sum(add_marks(marks, json.loads(f.read_text())) for f in a.sweep)
    MARKS.write_text(json.dumps(marks, indent=1, ensure_ascii=False) + "\n")
    print(f"{n} markers added")
    known = json.loads(KNOWN.read_text()) if KNOWN.exists() else []
    new = {k: v for y in crawl_years() for k, v in tagged(load_crawl(y) or {"matches": {}}, y).items() if k not in known}
    print(f"{len(new)} players with a (DQ) tag we didn't know:")
    for k, v in sorted(new.items()):
        print(f"  {k}: {v['lines']} lines, {v['awarded']} awarded to the opponents; {'; '.join(v['teams'])}")
    if a.accept:
        KNOWN.write_text(json.dumps(sorted([*known, *new]), indent=1, ensure_ascii=False) + "\n")
    sys.exit(2 if new and not a.accept else 0)


if __name__ == "__main__":
    main()
