#!/usr/bin/env python3
"""
scrapers/tl_dq_sweep.py
Find every Nevada player TennisLink marks disqualified, 2024 on.

1. Rosters: the Player Roster tab of any match page lists its flight's
   teams, with "(DQ)" after a disqualified player's name. One match per flight,
   then one for any team the pages so far didn't show.
2. Scorecards: every match a marked player played for that team, and in that
   year's playoffs, to tell "(DQ)" from "(DQ)*" (match awarded to the opponents).

The two known cases go first. If neither roster page shows its marker, or a page
can't be read, it stops with exit code 4 before the rest.

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_dq_sweep.py data/dq_sweep_nv.json

Reads data/crawl/<year>/nv.json. Saves after every page and skips finished ones,
so it can be stopped and rerun. OUT:
  {"rosters": {"<year>|<match id>": {flight, teams: [covered], dq: [names]}},
   "cards": {"<year>": {"<match key>": {marks: {name: DQ|DQ*|*}, wins, pct}}}}
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import scrapers.scrape_tl_teams as stt  # noqa: E402

YEARS = (2024, 2025, 2026)
KNOWN = [(2026, "L1011717655", "Kimberly Lippisch"), (2024, "L1010602529", "Gelico Agcaoili")]
# TennisLink's team result differs from ours and no marker is saved: read the card
EXTRA = [(2026, "L1011772864")]
ROSTER_TAB = "#ctl00_mainContent_lnkPlayerRosterForMatch"
CHECK_FAILED = 4
_DQ = re.compile(r"\s*-?\s*\(DQ\)\s*\*?\s*$", re.I)
# rows of innermost tables with exactly a name and a player number
J_ROWS = """() => [...document.querySelectorAll('tr')]
    .filter(r => !r.querySelector('table'))
    .map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))
    .filter(c => c.length === 2 && c[0] && /^\\d+$/.test(c[1])).map(c => c[0])"""


def roster_names(rows):
    """(every player's name, the ones marked (DQ)) from the report's name cells."""
    return [_DQ.sub("", r).strip() for r in rows], [_DQ.sub("", r).strip() for r in rows if _DQ.search(r)]


def covered(teams, names):
    """The teams whose roster is on the page: at least 60% of its players are."""
    on = {stt.norm(n) for n in names}
    return [k for k, ros in teams.items() if ros and sum(stt.norm(n) in on for n in ros) >= 0.6 * len(ros)]


def flights(crawl):
    """{"LEAGUE|FLIGHT": {team key: {"roster": [names], "matches": [keys, played first]}}}"""
    out = {}
    for k, t in crawl["teams"].items():
        if t.get("kind") == "league" and k.startswith("NEVADA|"):
            out.setdefault("|".join(k.split("|")[1:3]), {})[k] = {
                "roster": [r["name"] for r in t.get("roster") or []], "matches": []}
    for mk, m in sorted(crawl["matches"].items(), key=lambda x: not x[1].get("lines")):
        for t in m.get("teams") or []:
            f = "|".join(t.split("|")[1:3])
            if mk[0] == "L" and t in out.get(f, {}):
                out[f][t]["matches"].append(mk)
    return out


def cards_for(crawl, name, teams):
    """Match keys where `name` played for one of `teams`, or in the year's playoffs."""
    n, out = stt.norm(name), []
    for mk, m in crawl["matches"].items():
        for i, side in enumerate(("players_home", "players_away")):
            if (mk[0] == "C" or m["teams"][i] in teams) and any(
                    stt.norm(p) == n for ln in m.get("lines") or [] for x in ln.get(side) or [] for p in stt._names(x)):
                out.append(mk)
                break
    return out


def totals(txt):
    """The card's own team score and game winning %, home first: ([2, 1], [68.52, 31.48])."""
    t = txt[txt.upper().rfind("TOTAL TEAM SCORE"):] if "TOTAL TEAM SCORE" in txt.upper() else ""
    wins = [int(x) for x in re.findall(r"\)\s*(\d+)\s+WINS?\b", t, re.I)][:2]
    return wins, [float(x) for x in re.findall(r"\)\s*([\d.]+)\s*%", t)][:2]


def open_rows(page, y, mk):
    """The Player Roster tab of a match page. The tabs are postbacks with no address of their own."""
    stt.goto(page, f"{stt.SS_URL}?t=7&par1={mk[1:]}&par2={y}&par3=0")
    stt._check_blocked(page)
    stt.click(page, ROSTER_TAB)
    for _ in range(10):
        rows = page.evaluate(J_ROWS)
        if rows:
            return rows
        page.wait_for_timeout(1000)
    return []


def sweep(page, out_p):
    res = json.loads(out_p.read_text()) if out_p.exists() else {}
    rosters, cards = res.setdefault("rosters", {}), res.setdefault("cards", {})
    save = lambda: out_p.write_text(json.dumps(res, indent=1, ensure_ascii=False))  # noqa: E731
    crawls = {y: json.loads((ROOT / "data" / "crawl" / str(y) / "nv.json").read_text()) for y in YEARS}
    fl = {y: flights(c) for y, c in crawls.items()}

    def read(y, f, mk):
        key = f"{y}|{mk}"
        if key not in rosters:
            names, dq = roster_names(open_rows(page, y, mk))
            teams = covered({k: t["roster"] for k, t in fl[y][f].items()}, names)
            rosters[key] = {"flight": f, "players": len(names), "teams": teams, "dq": dq}
            save()
            print(f"{key} {f}: {len(names)} players, {len(teams)}/{len(fl[y][f])} teams, dq {dq}", flush=True)
        return rosters[key]

    ok = 0
    for y, mk, name in KNOWN:
        f = "|".join(crawls[y]["matches"][mk]["teams"][0].split("|")[1:3])
        r = read(y, f, mk)
        if not r["players"] or not r["teams"]:
            debug = Path("/tmp") / f"dq_sweep_{mk}.html"
            debug.write_text(page.content())
            del rosters[f"{y}|{mk}"]
            save()
            print(f"[check] no roster read from {page.url}; page saved to {debug}", flush=True)
            return CHECK_FAILED
        hit = stt.norm(name) in map(stt.norm, r["dq"])
        ok += hit
        print(f"[check] {name}: {'marked' if hit else 'NOT marked'} on the roster page", flush=True)
    if not ok:
        return CHECK_FAILED

    missed = []
    for y in YEARS:
        for f, teams in fl[y].items():
            done = {t for r in rosters.values() if r["flight"] == f for t in r["teams"]}
            for t, v in teams.items():
                tries = 0
                # home matches first, in case the page shows only the home team
                ms = sorted(v["matches"], key=lambda x: crawls[y]["matches"][x]["teams"][0] != t)
                while t not in done and tries < min(3, len(ms)):
                    done |= set(read(y, f, ms[tries])["teams"])
                    tries += 1
                if t not in done:
                    missed.append(f"{y}|{t}")
    res["teams_not_read"] = missed
    save()

    todo = {k: 1 for k in EXTRA}
    for key, r in list(rosters.items()):
        y = int(key.split("|")[0])
        for name in r["dq"]:
            mine = [t for t, v in fl[y][r["flight"]].items() if stt.norm(name) in map(stt.norm, v["roster"])]
            for mk in cards_for(crawls[y], name, mine):
                todo[(y, mk)] = 1
    for i, (y, mk) in enumerate(todo, 1):
        if mk in cards.setdefault(str(y), {}):
            continue
        stt.goto(page, f"{stt.SS_URL}?t={7 if mk[0] == 'L' else 12}&par1={mk[1:]}&par2={y}&par3=0")
        stt._check_blocked(page)
        lines = stt._parse_match_detail_page(page)
        wins, pct = totals(page.inner_text("body"))
        cards[str(y)][mk] = {"lines": len(lines), "wins": wins, "pct": pct, "marks": stt._marks(
            *[ln.get(s) or "" for ln in lines for s in ("players_home", "players_away")])}
        save()
        print(f"card {i}/{len(todo)} {y} {mk}: {cards[str(y)][mk]}", flush=True)
    print(f"DONE: {len(rosters)} roster pages, {len(todo)} scorecards, {len(missed)} teams not read", flush=True)
    return 0


def main():
    from playwright.sync_api import sync_playwright
    out_p = Path(sys.argv[1])
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
            code = sweep(page, out_p)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun", flush=True)
            code = stt.CAPTCHA_EXIT
        finally:
            ctx.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
