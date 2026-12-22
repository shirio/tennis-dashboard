#!/usr/bin/env python3
"""
scrapers/tl_year_rosters.py
Every Nevada league team's roster for one season (name + NTRP at roster time),
without crawling matches. Leagues are found from players' pages (the year's
ratings lists); each league's Team Standings report lists all of its teams,
and each team page's Players table gives the roster with levels.

Players already seen on a roster that season are not opened (one roster
level per player-year is the goal), so once the big leagues are read most
players are skipped. Resumable: progress is kept in the output file.

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_year_rosters.py --year 2022 \
        --lists data/ntrp_raw/nv_2022_p01.html,data/ntrp_nv_2024.json

Writes data/tl_rosters_<year>_nv.json:
  {"year", "leagues": {league: url},
   "teams": {"LEAGUE|FLIGHT[/SUB]|TEAM": {league, flight, subflight, name, url,
             captain..., roster: [{name, ntrp}]}},
   "_players_done": [history_url, ...],
   "flight_schedules": {"LEAGUE|FLIGHT": {fetched_at, matches: [{match_id, date, time,
             home, home_captain, visitor, visitor_captain, facility}]}}}
Once a league's schedule is posted, each team's schedule rows also get time,
home (True/False), facility and match_id from the flight's Match Schedule report.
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
from scrapers.ntrp_list import parse_results_html  # noqa: E402

STAND = "#ctl00_mainContent_lnkTeamStandsingForLeagueAnchor"


def load_players(paths):
    out, seen = [], set()
    for p in paths:
        p = Path(p)
        rows = parse_results_html(p.read_text()) if p.suffix == ".html" else json.loads(p.read_text())
        for r in rows:
            hu = r.get("history_url")
            if hu and hu not in seen:
                seen.add(hu)
                out.append({"name": r["name"], "history_url": hu})
    return out


def on_team_page(page):
    sh = page.query_selector("#ctl00_mainContent_lnkShare")
    return bool(sh) and "t=3&" in (sh.get_attribute("href") or "")


def wait_team(page, tries=20):
    for _ in range(tries):
        if on_team_page(page):
            return True
        page.wait_for_timeout(1000)
    return False


def share_url(page):
    sh = page.query_selector("#ctl00_mainContent_lnkShare")
    return (stt.SS_URL.rsplit("/", 1)[0] + "/" + sh.get_attribute("href")) if sh else ""


def standings_links(page):
    return page.evaluate(r"""() => {
      const out = [];
      document.querySelectorAll("[id$='_lnkFlightForTeamStandings']").forEach(f => {
        const base = f.id.replace(/_lnkFlightForTeamStandings$/, '');
        const sub = document.getElementById(base + '_lnkSubFlightForTeamStandings');
        document.querySelectorAll(`a[id^='${base}_rptTeamStandingsForTeamStandings'][id$='LinkButton37']`)
          .forEach(a => out.push({id: a.id, team: a.innerText.trim(), flight: f.innerText.trim(),
                                  sub: sub ? sub.innerText.trim().replace(/^\/\s*/, '') : ''}));
      });
      return out;
    }""")


def open_standings(page, url):
    stt.goto(page, url)
    stt._check_blocked(page)
    stt.click(page, STAND)
    for _ in range(15):
        if page.query_selector("[id$='_lnkFlightForTeamStandings']"):
            return True
        page.wait_for_timeout(1000)
    return False


_SCHEDULE = r"""() => {
  if (document.getElementById('ctl00_mainContent_tbodayNoMatchesForTeam')) return null;
  const t = document.getElementById('ctl00_mainContent_tblTeamsummaryForMatches');
  if (!t) return null;
  let el = t.nextElementSibling;
  while (el && !el.querySelector('table') && el.tagName !== 'TABLE') el = el.nextElementSibling;
  const tbl = el && (el.tagName === 'TABLE' ? el : el.querySelector('table'));
  if (!tbl || tbl.id === 'ctl00_mainContent_tblTeamsummaryForPlayers') return null;
  const rows = [...tbl.querySelectorAll('tr')].map(tr => [...tr.children].map(c => c.innerText.trim()));
  const head = rows.find(r => r.length > 2) || [];
  const body = rows.filter(r => r.length > 2 && r !== head && r.some(Boolean));
  return body.length ? {header: head, rows: body} : null;
}"""


_MATCH_IDS = r"""() => [...document.querySelectorAll('#ctl00_mainContent_tblTeamsummaryForMatches ~ * [onclick*="ViewScore("], [onclick*="ViewScore("]')]
  .map(a => (a.getAttribute('onclick').match(/ViewScore\((\d+)/) || [])[1]).filter(Boolean)"""

_FLIGHT_SCHED = r"""() => {
  const out = [];
  for (const tb of document.querySelectorAll('table')) {
    const rows = [...tb.querySelectorAll('tr')].map(tr => [...tr.children].map(c => c.innerText.trim()));
    const h = rows.findIndex(r => r.includes('Schedule Time') && r.includes('Home Team'));
    if (h < 0 || rows[h].length > 12) continue;
    out.push({header: rows[h], rows: rows.slice(h + 1).filter(r => r.length === rows[h].length && /^\d+$/.test(r[0]))});
  }
  return out;
}"""


def flight_schedule(page, match_id, year):
    """The flight's Match Schedule report (one page lists every match of the flight:
    date, time, home and visiting team with captains, facility), opened from any of
    its matches; with subflights, the table of the match's own subflight.
    [] if TennisLink doesn't show it."""
    stt.goto(page, f"{stt.SS_URL}?t=7&par1={match_id}&par2={year}&par3=0")
    stt._check_blocked(page)
    page.get_by_text("Match Schedule", exact=True).first.click()
    page.wait_for_selector("text=Schedule Time", timeout=45_000)
    tables = page.evaluate(_FLIGHT_SCHED) or []
    # one table per subflight: keep the one with the match we came from
    got = next((t for t in tables if any(r[0] == str(match_id) for r in t["rows"])), None)
    if not got:
        return []
    keys = {"Match ID": "match_id", "Schedule Date": "date", "Schedule Time": "time", "Home Team": "home",
            "Visiting Team": "visitor", "Facility/Match Site": "facility"}
    out = []
    for r in got["rows"]:
        m, cap = {}, 0
        for h, v in zip(got["header"], r):
            v = " ".join(v.split())   # long team names wrap in the report ("LIFE TIME\nFITNESS/GV")
            if h.startswith("Captain"):
                m["home_captain" if cap == 0 else "visitor_captain"] = v
                cap += 1
            elif h in keys:
                m[keys[h]] = v
        out.append(m)
    return out


def add_times(team, matches):
    """Put time, home/away, facility and match id on a team's schedule rows."""
    me = " ".join(team["name"].split()).upper()
    by = {}
    for m in matches:
        for side, other in (("home", "visitor"), ("visitor", "home")):
            if (m.get(side) or "").upper() == me:
                by[(m.get("date"), (m.get(other) or "").upper())] = (m, side == "home")
    for r in (team.get("schedule") or {}).get("rows", []):
        hit = by.get((r.get("date"), " ".join((r.get("opponent") or "").split()).upper()))
        if hit:
            m, home = hit
            r.update({"time": m.get("time"), "home": home, "facility": m.get("facility"), "match_id": m.get("match_id")})


def team_schedule(page):
    """The team's Team Matches rows once the league office posts the schedule
    (date, opponent, home/away as TennisLink lists them), else None."""
    try:
        got = page.evaluate(_SCHEDULE)
    except Exception:
        return None
    if not got:
        return None
    # TennisLink lays the matches out two to a row: Date | (home/away) | Opponent | Result
    w = len(got["header"]) // 2 if len(got["header"]) % 2 == 0 and got["header"][:len(got["header"]) // 2] == got["header"][len(got["header"]) // 2:] else len(got["header"])
    hdr = [h.lower() or f"c{i}" for i, h in enumerate(got["header"][:w])]
    rows = []
    for r in got["rows"]:
        for i in range(0, len(r), w):
            cells = r[i:i + w]
            if any(cells):
                rows.append(dict(zip(hdr, cells)))
    return {"header": got["header"][:w], "rows": rows} if rows else None


def league_started(out, league, today):
    """True once the league's first play date (from its teams' League Date) has come."""
    starts = []
    for t in out["teams"].values():
        if t["league"].upper() == league.upper() and t.get("league_dates"):
            m = re.match(r"(\d\d)/(\d\d)/(\d{4})", t["league_dates"])
            if m:
                starts.append(f"{m.group(3)}-{m.group(1)}-{m.group(2)}")
    return bool(starts) and min(starts) <= today


_REFRESHED: set = set()   # teams re-read in this --refresh run


def drop_subflight_twins(out, tid, seen=()):
    """TennisLink sometimes splits a forming flight into subflights ("3.5 WOMEN- 40 & OVER" -> ".../A") or merges
    them back. The same team then has a second key that differs only by subflight: drop the copy not just read, so
    the file holds each team once (2026-12-16: every NV team showed twice on the site)."""
    t = out["teams"][tid]
    me = (t["league"], t["flight"].upper(), t["name"].upper())
    for k, o in list(out["teams"].items()):
        if k != tid and k not in seen and (o.get("league"), (o.get("flight") or "").upper(),
                                            (o.get("name") or "").upper()) == me:
            print(f"    dropped {k} (now {tid})", flush=True)
            del out["teams"][k]


def drop_gone_teams(out, league, listed):
    """When registration closes, TennisLink drops every team that didn't reach its minimum roster (and a flight
    split into subflights lists only the teams that made it). A team of this league that its standings no longer
    list is gone: drop it from the file (Shirin, 2026-12-16: 7 zero-player 40+ W 3.5 teams still showed)."""
    for k, t in list(out["teams"].items()):
        if t.get("league") == league and k not in listed:
            print(f"    gone from TennisLink: {k} ({len(t.get('roster') or [])} players)", flush=True)
            del out["teams"][k]


def walk_league(page, out, league, url, names, save, refresh=False):
    if not open_standings(page, url):
        print(f"  [warn] {league}: no Team Standings", flush=True)
        return
    links = standings_links(page)
    seen = _REFRESHED if refresh else set()
    todo = [l for l in links if "HOLDING" not in l["team"].upper()]
    print(f"  league {league}: {len(todo)} teams", flush=True)
    tid_of = lambda l: "|".join([league, l["flight"].upper() + ("/" + l["sub"].upper() if l["sub"] else ""),
                                 l["team"].upper()])
    if refresh and todo:
        drop_gone_teams(out, league, {tid_of(l) for l in todo})
    for l in todo:
        tid = tid_of(l)
        known = out["teams"].get(tid)
        if known and not (refresh and tid not in seen):
            continue
        try:
            opened = False
            if known and known.get("url"):   # refresh: open the team page directly
                stt.goto(page, known["url"])
                stt._check_blocked(page)
                # a team re-created by the league office gets a new id; then go by standings
                opened = "\nTeam: " in page.inner_text("body")
            if not opened:
                if not open_standings(page, url):
                    raise ValueError("standings did not open")
                stt.click(page, "#" + l["id"])
                if not wait_team(page):
                    raise ValueError(f"team page did not open ({page.url})")
            info = stt.parse_team_page(page)
        except RuntimeError:
            save()
            raise
        except Exception as e:
            print(f"    [warn] {tid}: {e}", flush=True)
            continue
        rec = {"league": league, "flight": l["flight"], "subflight": l["sub"], "name": l["team"],
               "url": info["url"], "roster": [{"name": r["name"], "ntrp": r.get("ntrp")} for r in info["roster"]]}
        rec.update({k: v for k, v in info["head"].items() if v})
        sched = team_schedule(page)
        if sched:
            rec["schedule"] = sched
            try:
                ids = page.evaluate(_MATCH_IDS)
            except Exception:
                ids = []
            if ids:
                rec["match_ids"] = list(dict.fromkeys(ids))
            posted = out.setdefault("schedule_posted", {})
            if league not in posted:
                posted[league] = time.strftime("%Y-%m-%dT%H:%M")
                print(f"SCHEDULE POSTED: {league} ({len(sched['rows'])} matches for {l['team']})", flush=True)
        if known:
            was = {stt.norm(r["name"]) for r in known.get("roster", [])}
            add = [r["name"] for r in rec["roster"] if stt.norm(r["name"]) not in was]
            if add:
                print(f"    {tid}: +{', '.join(add)}", flush=True)
        elif refresh:
            print(f"    new team {tid}", flush=True)
        out["teams"][tid] = rec
        seen.add(tid)
        drop_subflight_twins(out, tid, seen)
        for r in rec["roster"]:
            names.add(stt.norm(r["name"]))
        print(f"    {tid}: {len(rec['roster'])} players", flush=True)
        save()
    fetch_flight_schedules(page, out, league, save)


def fetch_flight_schedules(page, out, league, save):
    """Once per poll, each scheduled flight's Match Schedule report: times, home/away, sites."""
    fs = out.setdefault("flight_schedules", {})
    flights = {}
    for t in out["teams"].values():
        if t["league"] == league and t.get("schedule") and t.get("match_ids"):
            flights.setdefault((t["flight"], t.get("subflight") or ""), t["match_ids"][0])
    year = out.get("year")
    for (fl, sub), mid in flights.items():
        key = f"{league}|{fl}" + (f"/{sub}" if sub else "")
        try:
            matches = flight_schedule(page, mid, year)
        except RuntimeError:
            save()
            raise
        except Exception as e:
            print(f"    [warn] {key}: match schedule: {e}", flush=True)
            continue
        if not matches:
            continue
        fs[key] = {"fetched_at": time.strftime("%Y-%m-%dT%H:%M"), "matches": matches}
        for t in out["teams"].values():
            if t["league"] == league and t["flight"] == fl and (t.get("subflight") or "") == sub:
                add_times(t, matches)
        print(f"    match schedule {key}: {len(matches)} matches", flush=True)
        save()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--lists", required=True, help="comma list of ratings lists (.json or raw .html)")
    ap.add_argument("--district", default="NEVADA")
    ap.add_argument("--code", help="file code (nv, ut, id, sf...); default nv for NEVADA")
    ap.add_argument("--stop-after", type=int, default=0,
                    help="stop looking for leagues after this many players in a row add none")
    ap.add_argument("--refresh", action="store_true",
                    help="re-read every team of the leagues already found (new teams and roster changes); no player pages")
    a = ap.parse_args()
    Y, dist = a.year, a.district.upper()
    code = a.code or ("nv" if dist == "NEVADA" else re.sub(r"[^a-z]+", "", dist.lower()))
    out_p = ROOT / "data" / f"tl_rosters_{Y}_{code}.json"
    out = json.loads(out_p.read_text()) if out_p.exists() else {"year": Y, "leagues": {}, "teams": {}, "_players_done": []}
    done = set(out["_players_done"])
    names = {stt.norm(r["name"]) for t in out["teams"].values() for r in t["roster"]}
    save = lambda: out_p.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    players = load_players(a.lists.split(","))
    print(f"{Y}: {len(players)} players on the lists; {len(out['leagues'])} leagues, "
          f"{len(out['teams'])} teams so far", flush=True)
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun", flush=True)
            ctx.close()
            sys.exit(stt.CAPTCHA_EXIT)
        # leagues already found but not finished (resume)
        if a.refresh:
            before = len(out["teams"])
            today = time.strftime("%Y-%m-%d")
            for lg, url in list(out["leagues"].items()):
                if league_started(out, lg, today):   # results crawl keeps its rosters from here on
                    print(f"  league {lg}: started; no registration refresh", flush=True)
                    continue
                walk_league(page, out, lg, url, names, save, refresh=True)
            out["refreshed_at"] = time.strftime("%Y-%m-%dT%H:%M")
            save()
            ctx.close()
            print(f"REFRESHED {Y}: {len(out['teams'])} teams ({len(out['teams']) - before} new), "
                  f"{sum(len(t['roster']) for t in out['teams'].values())} roster rows, "
                  f"schedules posted: {len(out.get('schedule_posted', {}))} of {len(out['leagues'])} leagues", flush=True)
            return
        for lg, url in list(out["leagues"].items()):
            walk_league(page, out, lg, url, names, save)
        skipped = 0
        dry = 0   # players in a row that added no league
        for i, pl in enumerate(players, 1):
            if a.stop_after and dry >= a.stop_after:
                print(f"[{i}/{len(players)}] no new league in {dry} players; stopping", flush=True)
                break
            if pl["history_url"] in done:
                continue
            dry += 1
            if stt.norm(pl["name"]) in names:
                skipped += 1
                continue
            try:
                stt.goto(page, pl["history_url"])
                stt._check_blocked(page)
                rows = [r for r in stt.player_team_rows(page)
                        if r["year"] == Y and stt.norm_area(r["district"]) == dist]
                for r in rows:
                    lg = r["league"].strip().upper()
                    if lg in out["leagues"]:
                        continue
                    stt.goto(page, pl["history_url"])
                    stt.click(page, f"#{r['el_id']}")
                    if not wait_team(page):
                        raise ValueError(f"team page did not open ({page.url})")
                    stt.click(page, "#ctl00_mainContent_lnkLeagueForTeams")
                    for _ in range(15):
                        if "t=4&" in (share_url(page) or ""):
                            break
                        page.wait_for_timeout(1000)
                    url = share_url(page)
                    if "t=4&" not in url:
                        raise ValueError(f"league page did not open ({page.url})")
                    out["leagues"][lg] = url
                    dry = 0
                    print(f"[{i}/{len(players)}] {pl['name']}: new league {lg}", flush=True)
                    save()
                    walk_league(page, out, lg, url, names, save)
            except RuntimeError:
                save()
                raise
            except Exception as e:
                print(f"[{i}/{len(players)}] {pl['name']}: [warn] {e}", flush=True)
                continue
            done.add(pl["history_url"])
            out["_players_done"].append(pl["history_url"])
            if i % 50 == 0:
                print(f"[{i}/{len(players)}] {len(out['leagues'])} leagues, {len(out['teams'])} teams, "
                      f"{skipped} players skipped (already on a roster)", flush=True)
                save()
        ctx.close()
    save()
    print(f"DONE {Y}: {len(out['leagues'])} leagues, {len(out['teams'])} teams, "
          f"{sum(len(t['roster']) for t in out['teams'].values())} roster rows, {len(names)} players")


if __name__ == "__main__":
    main()
