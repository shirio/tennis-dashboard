#!/usr/bin/env python3
"""
scrapers/tl_team_captains.py
Backfill captain, co-captain, facility and league dates onto league teams
the crawler saved before it read them (new crawls get them for free: the
crawler parses them on the team page it already opens). One page load per
team, in the saved TennisLink session; progress is saved as it goes, so a
rerun picks up where it stopped.

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_team_captains.py --year 2026 --district NEVADA [--league FALL]

Writes onto data/tl_team_matches_<year>.json teams:
    captain, co_captain, facility, facility_address, league_dates
(scripts/split_crawl.py then carries them into data/crawl/<year>/*.json).
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402
import scrapers.scrape_tl_teams as stt  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--district", default="", help="team id prefix, e.g. NEVADA (default: all)")
    ap.add_argument("--league", default="", help="only leagues whose name contains this (e.g. FALL)")
    a = ap.parse_args()
    stt.set_year(a.year)
    d = stt.load_store()
    todo = [tid for tid, t in d["teams"].items()
            if t.get("kind") == "league" and t.get("url")
            and ("captain" not in t or (not t["captain"] and "t=0" in t["url"]))
            and "|HOLDING" not in tid
            and (not a.district or tid.startswith(a.district.upper() + "|"))
            and a.league.upper() in t.get("league", "").upper()]
    print(f"{a.year}: {len(todo)} teams to read", flush=True)
    if not todo:
        return
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun")
            ctx.close()
            sys.exit(stt.CAPTCHA_EXIT)
        for i, tid in enumerate(todo, 1):
            t = d["teams"][tid]
            stt.goto(page, t["url"])
            stt._check_blocked(page)
            if "t=0" in t["url"]:
                # some teams were saved with a player's page as their url: open
                # the team from that player's team list, and keep its real url
                want = (t.get("league", "").upper(), stt.strip_subflight(t.get("flight", "")).upper(),
                        t.get("name", "").upper())
                rows = [r for r in stt.player_team_rows(page) if r["year"] == a.year
                        and (r["league"].upper(), stt.strip_subflight(r["flight"]).upper(), r["team"].upper()) == want]
                if not rows:
                    print(f"  [skip] {tid}: not on the linked player's team list", flush=True)
                    continue
                stt.click(page, f"#{rows[0]['el_id']}")
                stt._check_blocked(page)
                info = stt.parse_team_page(page)
                if info.get("url"):
                    t["url"] = info["url"]
            head = stt.parse_team_head(page)
            d["teams"][tid].update({"captain": head.get("captain", "")},
                                   **{k: v for k, v in head.items() if v and k != "captain"})
            if i % 25 == 0:
                print(f"  {i}/{len(todo)}  e.g. {tid.rsplit('|', 1)[-1]}: {head.get('captain')}", flush=True)
                stt.save_store(d)
        ctx.close()
    stt.save_store(d)
    got = sum(1 for tid in todo if d["teams"][tid].get("captain"))
    print(f"done: {got}/{len(todo)} teams have a captain")


if __name__ == "__main__":
    main()
