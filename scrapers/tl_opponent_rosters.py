#!/usr/bin/env python3
"""
scrapers/tl_opponent_rosters.py
Rosters of the out-of-section teams our players met at playoffs and
Nationals. For each target team (data/opponent_rosters/targets_2024_2026.json,
from the site build), open one of its championship scorecards, click the
team's name (TennisLink opens the local league team it qualified from), and
read that team's roster: name and NTRP level for that season. One page load
plus one click per team, in the saved TennisLink session. Progress is saved
as it goes, so a rerun picks up where it stopped.

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_opponent_rosters.py [--limit N]

--targets / --out read and write other files, e.g. the mixed opponents
(targets_mixed_2024_2026.json -> rosters_mixed_2024_2026.json), whose match
refs are crawl keys ("2026:C3132548" championship, "2025:L1011..." league).

Writes data/opponent_rosters/rosters_2024_2026.json (state-agnostic):
    {"teams": {team_key: {team_key, name, tl_match_id, team_url, local_team,
                          section, district, league, flight,
                          roster: [{name, level}], matched: n}}}
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402
import scrapers.scrape_tl_teams as stt  # noqa: E402

DIR = ROOT / "data" / "opponent_rosters"
TARGETS = DIR / "targets_2024_2026.json"
OUT = DIR / "rosters_2024_2026.json"


def level(v: str) -> str:
    v = (v or "").strip()
    return f"{v}.0" if re.fullmatch(r"\d", v) else v


def key(n: str) -> str:
    return re.sub(r"[^a-z]", "", stt.norm(n).lower())


def open_team_from_card(page, year: str, mid: str, name: str):
    t = 12
    if mid[:1] in "CL":           # crawl match key: C = championship, L = league scorecard
        t, mid = (12 if mid[0] == "C" else 7), mid[1:]
    stt.goto(page, f"{stt.SS_URL}?t={t}&par1={mid}&par2={year}&par3=0")
    stt._check_blocked(page)
    sides = {}
    # championship cards (t=12) vs league cards (t=7) name the team links differently
    for sel in ("#ctl00_mainContent_lnkHomeTeam", "#ctl00_mainContent_lnkVisitingTeam",
                "#ctl00_mainContent_lnkHomeTeamForScoreCard", "#ctl00_mainContent_lnkVisitorTeamForScoreCard"):
        el = page.query_selector(sel)
        if el:
            sides[sel] = (el.inner_text() or "").strip()
    want = key(name)
    sel = next((s for s, n in sides.items() if key(n) == want), None)
    if not sel:
        return None, sides
    stt.click(page, sel)
    for _ in range(10):
        if page.query_selector("a[id*='rptPlayersForTeam']"):
            break
        page.wait_for_timeout(1000)
    stt._check_blocked(page)
    return stt.parse_team_page(page), sides


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--targets", default=str(TARGETS))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    out_p = Path(a.out)
    tg = json.loads(Path(a.targets).read_text())
    want_names = {}
    for p in tg.get("players", []):
        for tk in p["teams"]:
            want_names.setdefault(tk, set()).add(key(p["name"]))
    for t in tg["teams"]:           # targets that list their own players
        for n in (t["players"] if isinstance(t.get("players"), list) else []):
            want_names.setdefault(t["team_key"], set()).add(key(n))
    out = json.loads(out_p.read_text()) if out_p.exists() else {"teams": {}, "failed": {}}
    todo = [t for t in tg["teams"] if t["team_key"] not in out["teams"]]
    if a.limit:
        todo = todo[:a.limit]
    print(f"{len(todo)} teams to read ({len(out['teams'])} done)", flush=True)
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
        t_start = time.time()
        for i, t in enumerate(todo, 1):
            tk, wn = t["team_key"], want_names.get(t["team_key"], set())
            best, why = None, ""
            for m in t["matches"][:3]:
                year, mid = m.split(":")
                info, sides = open_team_from_card(page, year, mid, t["name"])
                if not info:
                    why = f"{m}: team not on card {list(sides.values())}"
                    continue
                got = sum(1 for r in info["roster"] if key(r["name"]) in wn)
                rec = {"team_key": tk, "name": t["name"], "tl_match_id": m,
                       "team_url": info["url"], "local_team": info["name"],
                       "section": info["section"], "district": info["district"],
                       "league": info["league"], "flight": info["flight"],
                       "roster": [{"name": r["name"], "level": level(r.get("ntrp"))}
                                  for r in info["roster"]],
                       "matched": got, "wanted": len(wn)}
                if not best or got > best["matched"]:
                    best = rec
                if wn and got >= len(wn) * 0.5:
                    break
                why = f"{m}: roster matched {got}/{len(wn)}"
            if best:
                out["teams"][tk] = best
                out["failed"].pop(tk, None)
            else:
                out["failed"][tk] = why
            if i % 10 == 0 or i == len(todo):
                out_p.write_text(json.dumps(out, indent=1))
                el = time.time() - t_start
                print(f"  {i}/{len(todo)}  {el / i:.1f}s/team  last: {t['name']} -> "
                      f"{best and best['local_team']} {best and best['matched']}/{len(wn)}", flush=True)
        ctx.close()
    out_p.write_text(json.dumps(out, indent=1))
    have = sum(1 for t in out["teams"].values())
    full = sum(1 for t in out["teams"].values() if t["matched"] >= t["wanted"])
    print(f"done: {have} teams with a roster ({full} with every wanted player), {len(out['failed'])} failed")


if __name__ == "__main__":
    main()
