#!/usr/bin/env python3
"""
scrapers/tl_refetch_matches.py
Re-read scorecards the crawler parsed badly, after a parser fix: finds matches
whose line "players" are really line labels ("-0.5 Doubles #2", from Tri-Level
cards labeled by handicap) or suspension notes ("(SP) ..."), fetches them again
in the saved TennisLink session, and rebuilds the players index. Run the
identity pass afterwards (resolve_tl_players.py --year Y).

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_refetch_matches.py --year 2026 [--dry-run]
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402
import scrapers.scrape_tl_teams as stt  # noqa: E402

BAD = re.compile(r"^-?\d\.\d\s+(Singles|Doubles)|\(SP\)|was suspended", re.I)


def bad_matches(d):
    return sorted(k for k, m in d["matches"].items()
                  if any(BAD.search(x) for ln in m.get("lines", [])
                         for x in ln["players_home"] + ln["players_away"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    stt.set_year(a.year)
    d = stt.load_store()
    keys = bad_matches(d)
    print(f"{a.year}: {len(keys)} scorecards to re-read")
    if a.dry_run or not keys:
        return
    q = d["_progress"]["match_queue"]
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun")
            ctx.close()
            sys.exit(stt.CAPTCHA_EXIT)
        for i, k in enumerate(keys, 1):
            stt.fetch_match(page, d, k, q.get(k) or {"tl_id": k[1:], "t": 7 if k[0] == "L" else 12})
            if i % 10 == 0:
                print(f"  {i}/{len(keys)}")
        ctx.close()
    stt.clean_store(d)
    stt.save_store(d)
    left = bad_matches(d)
    print(f"re-read {len(keys)}; still bad: {len(left)} {left[:5]}")


if __name__ == "__main__":
    main()
