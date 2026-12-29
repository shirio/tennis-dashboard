#!/usr/bin/env python3
"""
scrapers/tl_dq_sweep.py
Find the players TennisLink marks disqualified, and lines it awarded after our pull.

1. Rosters: the Player Roster tab of any match page lists its flight's teams,
   with "(DQ)" after a disqualified player's name. One match per flight, then
   one for any team the pages so far didn't show.
2. Scorecards: every match a marked player played for that team, and in that
   year's playoffs, to tell "(DQ)" from "(DQ)*" (line awarded to the opponents).
3. Standings (skipped with --no-standings), after 1 and 2 for every region: each
   flight's printed wins, losses and lines won against ours. A team that differs
   gets its printed match results compared, and only the scorecards that differ are
   read again: that is how a "*" added after our pull shows up. Standings the match
   pull saved in the last 4 days (tl_update.py) are used without opening a page.

Every week (flights still playing, or with a match in the last 6 weeks):
    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_dq_sweep.py data/dq_sweep/<date>.json
After a season, or after year-end ratings (every flight of the year):
    ... scrapers/tl_dq_sweep.py data/dq_sweep/<date>_full.json --full --years 2026

--states ut id ... picks regions (default: all). One known case is read first; if
its marker doesn't show, it stops with exit code 4. Exit code 3: a CAPTCHA or
signed out; sign in with scrapers/tl_signin.py and rerun. Reads
data/crawl/<year>/<code>.json. Saves after every page and skips finished ones, so
it can be stopped and rerun. Then: scripts/merge_dq_sweep.py OUT. OUT:
  {"rosters": {"<year>|<match id>": {flight, teams: [covered], dq: [names]}},
   "cards": {"<year>": {"<match key>": {marks: {name: DQ|DQ*|*}, wins, pct, printed?}}},
   "standings": {"<year>|<team>": {at, rows}}, "results": {"<year>|<team>": {at, rows}},
   "teams_not_read": [...], "unexplained": [...], "failed": [...]}
"""
from __future__ import annotations  # the Mac runs Python 3.9

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import scrapers.scrape_tl_teams as stt  # noqa: E402
from scrapers.tl_update import _PRINTED_MATCHES, _PRINTED_STANDINGS, _date  # noqa: E402
from scripts.split_crawl import DISTRICTS  # noqa: E402

KNOWN = (2026, "va", "L1011847618", "Sheel Galliara")
WEEKS = 6            # a flight counts as just finished this long after its last match
FRESH_DAYS = 4       # standings saved by a match pull this recently are not read again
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


def flights(crawl, district, since=None, today=None):
    """{"LEAGUE|FLIGHT": {team key: {"roster": [names], "matches": [keys, played first]}}} of a district's teams.
    With `since`: only flights with a match on or after it, or whose league dates run past it and have begun."""
    out, live, today = {}, set(), today or dt.date.today()
    by_id = {}
    for k, t in crawl["teams"].items():
        if t.get("kind") != "league" or not k.startswith(district + "|") or "HOLDING" in k:
            continue
        f = "|".join(k.split("|")[1:3])
        out.setdefault(f, {})[k] = {"roster": [r["name"] for r in t.get("roster") or []], "matches": []}
        for i in t.get("match_ids") or []:
            by_id.setdefault(f"L{i}", []).append(k)
        a, _, b = (t.get("league_dates") or "").partition(" - ")
        if since and _date(a) and _date(b) and _date(a) <= today and _date(b) >= since:
            live.add(f)
    for mk, m in sorted(crawl["matches"].items(), key=lambda x: not x[1].get("lines")):
        if mk[0] != "L":
            continue
        for t in dict.fromkeys([*(m.get("teams") or []), *by_id.get(mk, [])]):
            f = "|".join(t.split("|")[1:3])
            if t in out.get(f, {}):
                out[f][t]["matches"].append(mk)
                if since and (_date(m.get("date")) or dt.date.min) >= since:
                    live.add(f)
    return {f: ts for f, ts in out.items() if (not since or f in live) and any(v["matches"] for v in ts.values())}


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


def side_of(m, tid, roster):
    """0 home, 1 away: the team's side of a match, by its key, else by whose players are on its roster
    (a renamed team, or a match page whose header didn't give the teams)."""
    if tid in m["teams"]:
        return m["teams"].index(tid)
    ros = {stt.norm(n) for n in roster}
    on = [sum(stt.norm(n) in ros for ln in m.get("lines") or [] for n in ln.get(k) or [])
          for k in ("players_home", "players_away")]
    return None if on[0] == on[1] else on.index(max(on))


def our_result(m, side):
    """("Won" | "Lost" | "", our lines, their lines) as TennisLink's team score counts them."""
    from engine.build_site import match_result
    h, a, w = match_result(m)
    return (("Won" if w == "ha"[side] else "Lost") if w else "", *((h, a) if side == 0 else (a, h)))


def our_record(crawl, tid, v):
    """[wins, losses, lines won] of a team from the scorecards we have."""
    out = [0, 0, 0]
    for mk in v["matches"]:
        m = crawl["matches"][mk]
        side = side_of(m, tid, v["roster"])
        if side is None:
            continue
        r, mine, _ = our_result(m, side)
        out[0] += r == "Won"
        out[1] += r == "Lost"
        out[2] += mine
    return out


def printed_records(rows):
    """{TEAM NAME: [wins, losses, lines won]} from a printed standings table; None for a name listed twice. Leagues
    ranked by points (Mid-Atlantic) print 0 wins and every match as a loss: their wins and losses are None."""
    star = lambda c: c.replace("*", "").strip()  # noqa: E731   "Wins*" in most sections, "Wins" in Mid-Atlantic
    head = next((r for r in rows if {"Team Name", "Wins", "Losses", "Indiv. Wins"} <= set(map(star, r))), None)
    if not head:
        return {}
    names = list(map(star, head))
    w, l_, lines, mp = (names.index(c) for c in ("Wins", "Losses", "Indiv. Wins", "Matches Played"))
    body = [r for r in rows if len(r) == len(head) and r is not head and all(r[c].isdigit() for c in (w, l_, lines, mp))]
    points = any(int(r[lines]) for r in body) and all(r[w] == "0" and r[l_] == r[mp] for r in body)
    out = {}
    for r in body:
        rec = [None, None, int(r[lines])] if points else [int(r[w]), int(r[l_]), int(r[lines])]
        out[r[0].upper()] = None if r[0].upper() in out else rec
    return out


def same_record(printed, ours):
    return all(p is None or p == o for p, o in zip(printed, ours))


def result_text(r):
    """("Won", 2, 1) -> "Won 2-1"; a points league prints no Won or Lost."""
    return f"{r[0]} {r[1]}-{r[2]}".strip()


def differing(crawl, tid, v, rows):
    """[(match key, printed result, ours)] where a team's printed results differ from our scorecards."""
    out = []
    for r in rows:
        mk, g = f"L{r.get('match_id')}", re.match(r"(?:(Won|Lost)\s+)?(\d+)-(\d+)", r.get("result") or "")
        m = crawl["matches"].get(mk)
        side = side_of(m, tid, v["roster"]) if m else None
        if not g or side is None or not any(ln.get("winner") for ln in m.get("lines") or []):
            continue   # not played, not pulled yet, or a double default
        p, ours = (g.group(1) or "", int(g.group(2)), int(g.group(3))), our_result(m, side)
        # no word on one side: a points league, or a 2-2 whose winner our tiebreak rules leave open (build_site.py)
        if p[1:] != ours[1:] or (p[0] and ours[0] and p[0] != ours[0]):
            out.append((mk, result_text(p), result_text(ours)))
    return out


def tl_url(y, mk):
    return f"{stt.SS_URL}?t={7 if mk[0] == 'L' else 12}&par1={mk[1:]}&par2={y}&par3=0"


class Sweep:
    def __init__(self, page, out_p, full, years, states):
        self.page, self.out_p, self.today = page, out_p, dt.date.today()
        self.since = None if full else self.today - dt.timedelta(weeks=WEEKS)
        self.areas = [(y, c) for y in years for c in states if (ROOT / "data" / "crawl" / str(y) / f"{c}.json").exists()]
        self.res = json.loads(out_p.read_text()) if out_p.exists() else {}
        for k in ("rosters", "cards", "standings", "results"):
            self.res.setdefault(k, {})
        for k in ("teams_not_read", "unexplained", "failed"):
            self.res[k] = []
        self.bad = 0
        self.seen = {}      # scorecards an earlier run already read for the same printed result
        for f in sorted(out_p.parent.glob("*.json")):
            if f != out_p:
                for y, cs in (json.loads(f.read_text()).get("cards") or {}).items():
                    self.seen.update({(y, mk, c["printed"]): 1 for mk, c in cs.items() if c.get("printed")})

    def save(self):
        self.out_p.parent.mkdir(parents=True, exist_ok=True)
        self.out_p.write_text(json.dumps(self.res, indent=1, ensure_ascii=False))

    def load(self, y, c):
        crawl = json.loads((ROOT / "data" / "crawl" / str(y) / f"{c}.json").read_text())
        return crawl, flights(crawl, DISTRICTS[c], self.since, self.today)

    def attempt(self, what, fn):
        """fn(), once more after a minute if the page fails; then it is noted and skipped. Signed out or five
        failures in a row stop the run."""
        for again in (True, False):
            try:
                out = fn()
                self.bad = 0
                return out
            except RuntimeError:
                raise
            except Exception as e:   # a page that timed out
                print(f"  [warn] {what}: {str(e).splitlines()[0]}", flush=True)
                if again:
                    self.page.wait_for_timeout(60_000)
        self.bad += 1
        self.res["failed"].append(what)
        if self.bad >= 5:
            raise RuntimeError("five pages in a row failed")
        return None

    def roster(self, y, f, mk, teams):
        key, rosters = f"{y}|{mk}", self.res["rosters"]
        if key not in rosters:
            rows = self.attempt(key, lambda: open_rows(self.page, y, mk))
            if rows is None:
                return {"teams": [], "dq": [], "players": 0}
            names, dq = roster_names(rows)
            on = covered({k: t["roster"] for k, t in teams.items()}, names)
            rosters[key] = {"flight": f, "players": len(names), "teams": on, "dq": dq}
            self.save()
            print(f"{key} {f}: {len(names)} players, {len(on)}/{len(teams)} teams, dq {dq}", flush=True)
        return rosters[key]

    def card(self, y, mk, printed=None):
        cards = self.res["cards"].setdefault(str(y), {})
        if mk not in cards:
            def read():
                stt.goto(self.page, tl_url(y, mk))
                stt._check_blocked(self.page)
                lines = stt._parse_match_detail_page(self.page)
                if not lines and self.page.evaluate(stt._FIX_LINE_LABELS):
                    lines = stt._parse_match_detail_page(self.page)
                return lines, self.page.inner_text("body")
            got = self.attempt(f"{y}|{mk}", read)
            if not got:
                return None
            wins, pct = totals(got[1])
            cards[mk] = {"lines": len(got[0]), "wins": wins, "pct": pct, "marks": stt._marks(
                *[ln.get(s) or "" for ln in got[0] for s in ("players_home", "players_away")])}
            print(f"card {y} {mk}: {cards[mk]}", flush=True)
        if printed:
            cards[mk]["printed"] = printed
        self.save()
        return cards[mk]

    def rosters_and_cards(self, y, c):
        crawl, fl = self.load(y, c)
        print(f"== {c} {y}: {len(fl)} flights, {sum(map(len, fl.values()))} teams", flush=True)
        todo = {}
        for n, (f, teams) in enumerate(fl.items(), 1):
            done, dq = set(), {}
            for key, r in self.res["rosters"].items():
                if r["flight"] == f and key.startswith(f"{y}|") and r["teams"] and r["teams"][0] in teams:
                    done |= set(r["teams"])
                    dq.update(dict.fromkeys(r["dq"]))
            for t, v in teams.items():
                # home matches first, in case the page shows only the home team
                ms = sorted(v["matches"], key=lambda x: (crawl["matches"][x].get("teams") or [""])[0] != t)
                for mk in ms[:3]:
                    if t in done:
                        break
                    r = self.roster(y, f, mk, teams)
                    done |= set(r["teams"])
                    dq.update(dict.fromkeys(r["dq"]))
                if t not in done and v["matches"]:
                    self.res["teams_not_read"].append(f"{y}|{t}")
            for name in dq:
                mine = [t for t, v in teams.items() if stt.norm(name) in map(stt.norm, v["roster"])]
                for mk in cards_for(crawl, name, mine):
                    todo[mk] = 1
            if n % 25 == 0:
                print(f"  {c} {y}: {n}/{len(fl)} flights", flush=True)
        for mk in todo:
            self.card(y, mk)
        self.save()

    def team_page(self, y, tid, url):
        """Keep the open team's printed standings and match results."""
        def read():
            stt.goto(self.page, url)
            stt._check_blocked(self.page)
            return self.page.evaluate(_PRINTED_STANDINGS), self.page.evaluate(_PRINTED_MATCHES)
        got = self.attempt(f"{y}|{tid}", read) or (None, None)
        now = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
        for k, rows in zip(("standings", "results"), got):
            self.res[k][f"{y}|{tid}"] = {"read_at": now, "rows": rows or []}
        self.save()

    def printed(self, y, crawl, tid, kind):
        """The team's printed standings or results: read in this run, or saved by a recent match pull."""
        got = self.res[kind].get(f"{y}|{tid}")
        if got:
            return got["rows"]
        got = crawl["teams"][tid].get(f"printed_{kind}")
        if got and dt.date.fromisoformat(got["read_at"][:10]) >= self.today - dt.timedelta(days=FRESH_DAYS):
            return got["rows"]
        return None

    def standings(self, y, c):
        from engine import retire
        from engine.crawl_events import add_awarded_matches, add_dq_marks
        crawl, fl = self.load(y, c)
        add_dq_marks(crawl, y)
        add_awarded_matches(crawl, y)
        retire.learn([crawl])
        off = 0
        for f, teams in fl.items():
            left = {t: v for t, v in teams.items() if v["matches"]}
            recs, tried = {}, 0
            # a team page prints its own subflight's standings: open another team's until each is seen
            for t in sorted(left, key=lambda t: self.printed(y, crawl, t, "standings") is None):
                if crawl["teams"][t]["name"].upper() in recs:
                    continue
                rows = self.printed(y, crawl, t, "standings")
                if rows is None and crawl["teams"][t].get("url") and tried < (12 if recs else 2):
                    tried += 1
                    self.team_page(y, t, crawl["teams"][t]["url"])
                    rows = self.printed(y, crawl, t, "standings")
                for name, rec in printed_records(rows or []).items():
                    recs[name] = None if recs.get(name, rec) != rec else rec
            if left and not recs:
                self.res["failed"].append(f"{y}|{c}|{f}: no standings printed")
                continue
            for t, v in left.items():
                rec = recs.get(crawl["teams"][t]["name"].upper())
                if rec and same_record(rec, our_record(crawl, t, v)):
                    continue
                off += 1
                if self.printed(y, crawl, t, "results") is None and crawl["teams"][t].get("url"):
                    self.team_page(y, t, crawl["teams"][t]["url"])
                for mk, printed, ours in differing(crawl, t, v, self.printed(y, crawl, t, "results") or []):
                    m = crawl["matches"][mk]
                    if (str(y), mk, printed) in self.seen:
                        continue
                    got = self.card(y, mk, printed)
                    for ln in m["lines"] if got else []:
                        on = {n: k for n, k in got["marks"].items() if n in ln["players_home"] + ln["players_away"]}
                        if on:
                            ln["marks"] = {**(ln.get("marks") or {}), **on}
                    now = our_result(m, side_of(m, t, v["roster"]))
                    if printed not in (result_text(now), result_text(("", *now[1:]))):
                        self.res["unexplained"].append({"year": y, "match": mk, "team": t, "printed": printed, "ours": ours})
                        print(f"  [differs] {y} {mk} {t}: printed {printed}, ours {ours}", flush=True)
        self.save()
        print(f"== {c} {y}: standings compared, {off} teams looked at closer", flush=True)

    def known(self):
        y, c, mk, name = KNOWN
        crawl = json.loads((ROOT / "data" / "crawl" / str(y) / f"{c}.json").read_text())
        f = "|".join(crawl["matches"][mk]["teams"][0].split("|")[1:3])
        r = self.roster(y, f, mk, flights(crawl, DISTRICTS[c])[f])
        if stt.norm(name) in map(stt.norm, r["dq"]) and r["teams"]:
            print(f"[check] {name}: marked on the roster page", flush=True)
            return True
        debug = Path("/tmp") / f"dq_sweep_{mk}.html"
        debug.write_text(self.page.content())
        self.res["rosters"].pop(f"{y}|{mk}", None)
        self.save()
        print(f"[check] {name}: NOT marked; page saved to {debug}", flush=True)
        return False

    def run(self, standings=True):
        if not self.known():
            return CHECK_FAILED
        for y, c in self.areas:
            self.rosters_and_cards(y, c)
        n = sum(map(len, self.res["cards"].values()))
        print(f"ROSTERS DONE: {len(self.res['rosters'])} roster pages, {n} scorecards, "
              f"{len(self.res['teams_not_read'])} teams not read", flush=True)
        for y, c in self.areas if standings else []:
            self.standings(y, c)
        self.save()
        print(f"DONE: {len(self.res['unexplained'])} results still differ, {len(self.res['failed'])} pages failed", flush=True)
        return 0


def main():
    from playwright.sync_api import sync_playwright
    now = dt.date.today().year
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--full", action="store_true", help="every flight, not only the ones playing or just finished")
    ap.add_argument("--years", type=int, nargs="+", default=[now - 1, now, now + 1])
    ap.add_argument("--states", nargs="+", default=[c for c in DISTRICTS if c != "nm"], choices=list(DISTRICTS))
    ap.add_argument("--no-standings", action="store_true")
    a = ap.parse_args()
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
            code = Sweep(page, a.out, a.full, a.years, a.states).run(not a.no_standings)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun", flush=True)
            code = stt.CAPTCHA_EXIT
        except RuntimeError as e:
            print(f"[stopped] {e}. Sign in with scrapers/tl_signin.py if needed, then rerun", flush=True)
            code = stt.CAPTCHA_EXIT
        finally:
            ctx.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
