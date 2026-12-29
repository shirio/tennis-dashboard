#!/usr/bin/env python3
"""
scripts/merge_dq_sweep.py
Put the markers a DQ sweep read (scrapers/tl_dq_sweep.py) into data/dq_marks.json, and list every player with a
(DQ) tag who isn't in data/dq_known.json yet, whether the sweep or a regular match pull found the tag. A (DQ) tag
makes a player a D, so Shirin sees that list before the change merges.

A match whose printed result gives one side every line, against the lines' own checkmarks and with no star to explain it,
was awarded whole: it goes into data/awarded_matches.json. Any other result that still differs is only listed.

    python3 scripts/merge_dq_sweep.py data/dq_sweep/<date>.json [--accept]

Exits with 2 when there are new ones. --accept adds them to data/dq_known.json, once she has been told.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
AWARDED = ROOT / "data" / "awarded_matches.json"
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


def add_awarded(awards: dict, sweep: dict, crawls: dict) -> list[str]:
    """Add the matches a sweep saw awarded whole to awarded_matches.json's content; the other differences, as text."""
    from engine.build_site import match_result
    from scrapers.tl_dq_sweep import side_of
    left = []
    for u in sweep.get("unexplained") or []:
        y, m = str(u["year"]), (crawls.get(int(u["year"])) or {"matches": {}})["matches"].get(u["match"])
        got = re.fullmatch(r"(?:(Won|Lost) )?(\d+)-(\d+)", u["printed"])
        team = (crawls.get(int(u["year"])) or {}).get("teams", {}).get(u["team"]) or {}
        side = side_of(m, u["team"], [r["name"] for r in team.get("roster") or []]) if m and got else None
        if side is None:
            left.append(f"{u['match']} {u['team']}: printed {u['printed']}, ours {u['ours']}")
            continue
        mine, theirs = int(got[2]), int(got[3])
        h, a = (mine, theirs) if side == 0 else (theirs, mine)
        ours = match_result(m)
        if (h, a) == ours[:2] and (not got[1] or (got[1] == "Won") == (ours[2] == "ha"[side])):
            continue  # our scoring agrees by now
        if 0 in (h, a) and h + a == sum(ours[:2]):
            awards.setdefault(y, {})[u["match"]] = "home" if h else "away"
        else:
            left.append(f"{u['match']} {u['team']}: printed {u['printed']}, ours {u['ours']}")
    return left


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
    sweeps = [json.loads(f.read_text()) for f in a.sweep]
    n = sum(add_marks(marks, s) for s in sweeps)
    MARKS.write_text(json.dumps(marks, indent=1, ensure_ascii=False) + "\n")
    print(f"{n} markers added")
    awards = json.loads(AWARDED.read_text())
    had = sum(len(v) for v in awards.values() if isinstance(v, dict))
    crawls = {y: load_crawl(y) for y in crawl_years()}
    left = [x for s in sweeps for x in add_awarded(awards, s, crawls)]
    AWARDED.write_text(json.dumps(awards, indent=1) + "\n")
    print(f"{sum(len(v) for v in awards.values() if isinstance(v, dict)) - had} matches awarded whole added")
    print(f"{len(left)} printed results still differ from ours:")
    for x in left:
        print(f"  {x}")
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
