#!/usr/bin/env python3
"""
scrapers/tl_league_teams.py
Crawl every team of whole TennisLink leagues, team by team, instead of
player by player (scrape_tl_teams.py --ntrp-list). Used to fill a region
(NorCal 2026: 3,801 league teams) without opening 17,000+ player pages.

For each league in --leagues (a JSON {league name: {"t4": "StatsAndStandings.aspx?t=4&..."}},
the league page's share link), walk League -> Flights -> SubFlights -> Teams
and save each team not crawled yet with scrape_tl_teams.crawl_team (roster,
captain, match ids, championship flights). Then fetch every queued
scorecard, the same way scrape_tl_teams.run does. Writes to the same store
(data/tl_team_matches_<year>.json), so resolve_tl_players.py and
scripts/split_crawl.py work unchanged. Resumable: teams already in
_progress.teams_done are skipped, and the store is saved every few teams.

Usage:
    python3 scrapers/tl_league_teams.py --year 2026 --leagues data/tl_leagues/norcal_2026.json
    python3 scrapers/tl_league_teams.py --year 2026 --leagues ... --only "2026 COMBO"   # one league
    python3 scrapers/tl_league_teams.py --year 2026 --leagues ... --no-matches          # teams only
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scrapers"))

import scrape_tl_teams as stt  # noqa: E402

J_LINKS = r"""(pat) => [...document.querySelectorAll('a[id]')]
    .filter(a => a.innerText.trim() && a.id.includes(pat))
    .map(a => [a.id, a.innerText.trim()])"""


def share_url(page) -> str:
    sh = page.query_selector("#ctl00_mainContent_lnkShare")
    return (stt.SS_URL.rsplit("/", 1)[0] + "/" + sh.get_attribute("href")) if sh else ""


def links(page, pat: str) -> list[list[str]]:
    return page.evaluate(J_LINKS, pat)


def wait_for(page, pat: str, tries: int = 12) -> list[list[str]]:
    for _ in range(tries):
        got = links(page, pat)
        if got:
            return got
        page.wait_for_timeout(1000)
    return []


def header_row(page) -> dict:
    """Section / district / league / flight from a flight or subflight page header."""
    txt = page.inner_text("body")
    for line in txt.split("\n"):
        parts = line.split("\t")
        if len(parts) >= 4 and parts[1].startswith("USTA/"):
            # SubFlight page: SubFlight, Section, District, League, Flight
            if len(parts) >= 5:
                return {"sub": parts[0].strip(), "section": parts[1].strip(), "district": parts[2].strip(),
                        "league": parts[3].strip(), "flight": parts[4].strip()}
        if len(parts) >= 4 and parts[0].startswith("USTA/"):
            # Flight page: Section, District, League, Flight
            return {"sub": "", "section": parts[0].strip(), "district": parts[1].strip(),
                    "league": parts[2].strip(), "flight": parts[3].strip()}
    return {}


def team_groups(page, league_url: str):
    """Yield (group_url, header, [(el_id, team name)]) for every subflight (or flat flight)."""
    stt.goto(page, league_url)
    stt._check_blocked(page)
    flights = wait_for(page, "rptLeagueSummaryForLeagueSummary")
    for f_id, f_name in flights:
        stt.goto(page, league_url)
        stt.click(page, f"#{f_id}")
        subs = wait_for(page, "rptSubFlightsForFlightSummary", tries=8)
        flight_url = share_url(page)
        if not subs:  # flat flight: teams listed on the flight page itself
            teams = wait_for(page, "rptTeamsFor", tries=4)
            yield flight_url, header_row(page), teams
            continue
        for s_id, s_name in subs:
            stt.goto(page, flight_url)
            stt.click(page, f"#{s_id}")
            teams = wait_for(page, "rptTeamsForSubFlightSummary")
            yield share_url(page), header_row(page), teams


def fetch_queue(page, d) -> None:
    prog = d["_progress"]
    # only scorecards never opened; ones read with no lines (defaults, no team reported,
    # unplayed) are left to the results pull (tl_update), so a restart doesn't redo them
    queue = [(k, q) for k, q in prog["match_queue"].items() if k not in d["matches"]]
    print(f"fetching {len(queue)} matches", flush=True)
    for j, (k, q) in enumerate(queue, 1):
        try:
            stt.fetch_match(page, d, k, q)
        except RuntimeError:
            stt.save_store(d)
            raise
        except Exception as e:  # keep going; leave it queued
            print(f"  [warn] {k}: {e}", flush=True)
        if j % 10 == 0:
            print(f"  {j}/{len(queue)} matches", flush=True)
            stt.save_store(d)


def main():
    from dotenv import load_dotenv
    from playwright.sync_api import sync_playwright

    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=stt.YEAR)
    ap.add_argument("--leagues", required=True, help="JSON {league: {t4: share link}}")
    ap.add_argument("--only", help="crawl just this league")
    ap.add_argument("--no-matches", action="store_true", help="teams only; leave scorecards queued")
    a = ap.parse_args()
    stt.set_year(a.year)
    load_dotenv(ROOT / ".env")
    leagues = json.loads(Path(a.leagues).read_text())
    if a.only:
        leagues = {k: v for k, v in leagues.items() if k == a.only}
    base = stt.SS_URL.rsplit("/", 1)[0] + "/"

    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired as e:
            print(f"[captcha] {e}", flush=True)
            ctx.close()
            sys.exit(stt.CAPTCHA_EXIT)
        d = stt.load_store()
        prog = d["_progress"]
        done = set(prog["teams_done"])
        n_new = 0
        for li, (lg, info) in enumerate(sorted(leagues.items()), 1):
            league_url = info["t4"] if info["t4"].startswith("http") else base + info["t4"]
            print(f"=== [{li}/{len(leagues)}] {lg}", flush=True)
            try:
                groups = list(team_groups(page, league_url))
            except RuntimeError:
                stt.save_store(d)
                raise
            except Exception as e:
                print(f"  [warn] league walk failed: {e}", flush=True)
                continue
            for g_url, hdr, teams in groups:
                todo = []
                for el_id, name in teams:
                    tid = stt.team_id(hdr.get("district", ""), hdr.get("league", lg), hdr.get("flight", ""), name)
                    if tid not in done:
                        todo.append((el_id, name, tid))
                print(f"  {hdr.get('flight', '?')} / {hdr.get('sub', '-')}: {len(teams)} teams, "
                      f"{len(todo)} new", flush=True)
                for el_id, name, tid in todo:
                    row = {"el_id": el_id, "team": name, "section": hdr.get("section", ""),
                           "district": hdr.get("district", ""), "league": hdr.get("league", lg),
                           "flight": (hdr.get("flight", "") + (f" / {hdr['sub']}" if hdr.get("sub") else ""))}
                    try:
                        stt.goto(page, g_url)
                        stt.crawl_team(page, d, tid, row)
                    except RuntimeError:
                        stt.save_store(d)
                        raise
                    except Exception as e:
                        print(f"    [warn] {name}: {e}", flush=True)
                        continue
                    prog["teams_done"].append(tid)
                    done.add(tid)
                    n_new += 1
                    print(f"    + {name} ({len(d['teams'][tid]['match_ids'])} matches)", flush=True)
                    if n_new % stt.SAVE_EVERY == 0:
                        stt.save_store(d)
            stt.save_store(d)
            print(f"  league done: {n_new} new teams so far", flush=True)
        if not a.no_matches:
            fetch_queue(page, d)
        stt.clean_store(d)
        stt.save_store(d)
        ctx.close()
    print(f"done: {n_new} new teams", flush=True)


if __name__ == "__main__":
    main()
