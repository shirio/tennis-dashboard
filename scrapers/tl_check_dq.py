#!/usr/bin/env python3
"""
scrapers/tl_check_dq.py
Check players we presumed were disqualified (their roster level rose mid-season)
against TennisLink's own scorecard markers: "(DQ)", "(DQ)*" or "*" after a name.
For each player it opens a scorecard they played for each old-level team, using
the known match when there is one, else the team page's matches until they appear.

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_check_dq.py IN.json OUT.json
IN:  [{year, name, tl_pid, teams: [{team, level, url, match_ids: [known first]}]}]
OUT: {"<year>|<tl_pid>": {name, teams: [{team, level, match, mark, raw}]}}; mark is
"DQ" | "DQ*" | "*" | "" (played, no marker) | None (never found on a scorecard).
Saves after every player and skips finished ones, so it can be stopped and rerun.
"""
from __future__ import annotations  # the Mac runs Python 3.9

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import scrapers.scrape_tl_teams as stt  # noqa: E402


def find_player(lines: list[dict], name: str) -> tuple[str, str] | None:
    """(mark, raw text) for `name` on a parsed scorecard, None when not on it."""
    for ln in lines:
        for side in ("players_home", "players_away"):
            for raw in (ln.get(side) or "").split("/"):
                if stt.norm(stt._MARK.sub("", raw)) == stt.norm(name):
                    return next(iter(stt._marks(raw).values()), ""), raw.strip()
    return None


def check_team(page, year: int, name: str, t: dict) -> dict:
    out = {"team": t["team"], "level": t["level"], "match": None, "mark": None, "raw": ""}
    ids = list(t.get("match_ids") or [])
    if not ids:
        stt.goto(page, t["url"])
        stt._check_blocked(page)
        ids = stt.parse_team_page(page)["match_ids"]
    for mid in ids:
        stt.goto(page, f"{stt.SS_URL}?t=7&par1={mid}&par2={year}&par3=0")
        stt._check_blocked(page)
        hit = find_player(stt._parse_match_detail_page(page), name)
        if hit:
            out.update(match=mid, mark=hit[0], raw=hit[1])
            break
    return out


def main():
    from playwright.sync_api import sync_playwright
    people = json.loads(Path(sys.argv[1]).read_text())
    out_p = Path(sys.argv[2])
    res = json.loads(out_p.read_text()) if out_p.exists() else {}
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun", flush=True)
            ctx.close()
            sys.exit(stt.CAPTCHA_EXIT)
        for i, pl in enumerate(people, 1):
            key = f"{pl['year']}|{pl['tl_pid']}"
            if key in res:
                continue
            teams = [check_team(page, pl["year"], pl["name"], t) for t in pl["teams"]]
            res[key] = {"name": pl["name"], "year": pl["year"], "teams": teams}
            out_p.write_text(json.dumps(res, indent=1, ensure_ascii=False))
            print(f"{i}/{len(people)} {pl['year']} {pl['name']}: {[t['mark'] for t in teams]}", flush=True)
        ctx.close()


if __name__ == "__main__":
    main()
