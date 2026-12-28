#!/usr/bin/env python3
"""
scrapers/tl_update.py
Fetch the newest league matches for one state without a full crawl.

For every league team of the state that is still playing (league dates end on
or after --since, or no dates but a match on or after --since, or no matches
yet), open ONE team page per subflight and its subflight Match Summary, which
lists every match of the subflight (ViewScore(<id>,7,...)). Flat flights use
the flight Match Summary; if neither lists matches, each team page's own list
is used. Match ids we don't have yet, and ones saved before a score was
entered, are fetched. Championship flights dated on or after --since are
re-collected too. Then every active team's Players list is re-read
(--no-rosters skips it), since players can join until late in the season.
On the same team page, TennisLink's own printed results are kept as they
appear, to check our computed winners against: the team's Team Matches rows
(teams[tid]["printed_results"]: date, opponent, result text such as
"Won 4-0 Confirmed", match_id) and its flight's standings rows
(teams[tid]["printed_standings"]).
A new season needs no first crawl: teams on its registration rosters
(data/tl_rosters_<year>_<code>.json, scrapers/tl_year_rosters.py) join the
store by themselves once their league's first play date has come, and a
championship flight that shows up on a team page is collected from then on.
Progress is saved as it goes.

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_update.py --year 2026 --state NEVADA [--since 2026-11-01]

Then: scrapers/resolve_tl_players.py --year Y and scripts/split_crawl.py Y.
"""
import argparse
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402
import scrapers.scrape_tl_teams as stt  # noqa: E402
from scrapers.tl_year_rosters import league_started  # noqa: E402
from scripts.split_crawl import DISTRICTS  # noqa: E402


def pending(m, since, today):
    """Saved before its final score: no line scored yet (TennisLink shows
    unplayed matches as "No Team Reported"), or reported but not confirmed.
    Only matches dated from --since (less 30 days) up to today."""
    x = _date(m.get("date", ""))
    if not x or x > today or x < since - dt.timedelta(days=30):
        return False
    if (m.get("status") or "").startswith("Dbl Default"):
        return False
    return (not any(ln.get("score") for ln in m.get("lines", []))
            or (m.get("status") or "").startswith("Reported by"))


_PRINTED_MATCHES = r"""() => {
  const tb = document.getElementById('TeamSummaryTeamStandings'); if (!tb) return null;
  const rows = [...tb.querySelectorAll('tr')];
  if (!rows.length) return null;
  const head = [...rows[0].children].map(c => c.innerText.trim());
  const half = head.length / 2;
  const w = head.length % 2 === 0 && head.slice(0, half).join() === head.slice(half).join() ? half : head.length;
  const out = [];
  for (const tr of rows.slice(1)) {
    const cells = [...tr.children];
    for (let i = 0; i + w <= cells.length; i += w) {
      const c = cells.slice(i, i + w);
      const a = c[0].querySelector('.hastooltip a') || c[0].querySelector('a');
      const date = a ? a.innerText.trim() : c[0].innerText.trim();
      if (!date) continue;
      const vs = c[0].querySelector('[onclick*="ViewScore("]');
      const res = c[w - 1].querySelector('span[style*="block"]') || c[w - 1];
      out.push({date, c1: c[1].innerText.trim(), opponent: c[2].innerText.trim(),
                result: res.innerText.trim().replace(/\s+/g, ' '),
                match_id: vs ? (vs.getAttribute('onclick').match(/ViewScore\((\d+)/) || [])[1] || null : null});
    }
  }
  return out;
}"""

_PRINTED_STANDINGS = r"""() => {
  const a = document.querySelector("a[id*='rptTeamStandings']"); if (!a) return null;
  return [...a.closest('table').querySelectorAll('tr')]
    .map(tr => [...tr.children].map(c => c.innerText.trim().replace(/\s+/g, ' '))).filter(r => r.some(Boolean));
}"""


def keep_printed(page, d, tid, t):
    """TennisLink's printed results on the open team page, as they appear."""
    try:
        rows = page.evaluate(_PRINTED_MATCHES)
        stand = page.evaluate(_PRINTED_STANDINGS)
    except Exception:
        return
    now = time.strftime("%Y-%m-%dT%H:%M")
    if rows:
        t["printed_results"] = {"read_at": now, "rows": rows}
    if stand:   # on the team (the per-state files keep teams whole)
        t["printed_standings"] = {"read_at": now, "rows": stand}


def _date(s):
    for f in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return dt.datetime.strptime((s or "").strip(), f).date()
        except ValueError:
            pass
    return None


def active_teams(d, state, since):
    out = {}
    for tid, t in d["teams"].items():
        if t.get("kind") != "league" or not t.get("url") or not tid.startswith(state + "|") or "|HOLDING" in tid:
            continue
        ld = t.get("league_dates", "")
        end = _date(ld.split("-")[-1]) if ld else None
        if end:
            keep = end >= since
        else:
            dates = [_date(d["matches"].get(f"L{m}", {}).get("date", "")) for m in t.get("match_ids", [])]
            dates = [x for x in dates if x]
            keep = not dates or max(dates) >= since
        if keep:
            out[tid] = t
    return out


SECTIONS = {"sf": "USTA/NO. CALIFORNIA", "dc": "USTA/MID ATLANTIC", "md": "USTA/MID ATLANTIC",
            "va": "USTA/MID ATLANTIC"}   # every other district we crawl is Intermountain


def add_registered_teams(d, state, year, today, data_dir=ROOT / "data"):
    """Teams from the season's registration rosters whose league has started and that the store doesn't have yet.
    The registration polls stop reading a league on its first play date (tl_year_rosters.league_started), which is
    when its results start here. Returns the new team ids."""
    code = next((c for c, name in DISTRICTS.items() if name == state), None)
    f = data_dir / f"tl_rosters_{year}_{code}.json"
    if not code or not f.exists():
        return []
    reg = json.loads(f.read_text())
    started = {lg: league_started(reg, lg, today.isoformat()) for lg in {t["league"] for t in reg["teams"].values()}}
    new = []
    for t in reg["teams"].values():
        if not t.get("url") or not started[t["league"]] or "HOLDING" in f"{t['league']} {t['name']}".upper():
            continue
        flight = t["flight"] + (f" / {t['subflight']}" if t.get("subflight") else "")
        tid = stt.team_id(state, t["league"], flight, t["name"])
        if tid in d["teams"]:
            continue
        d["teams"][tid] = {"name": t["name"], "section": SECTIONS.get(code, "USTA/INTERMOUNTAIN"), "district": state,
                           "league": t["league"], "flight": flight, "kind": "league",
                           "roster": [{"name": r["name"], "ntrp": r.get("ntrp")} for r in t.get("roster") or []],
                           "url": t["url"], "match_ids": list(t.get("match_ids") or []), "champs": [],
                           **{k: t[k] for k in ("captain", "co_captain", "facility", "facility_address",
                                                "league_dates") if t.get(k)}}
        new.append(tid)
    return new


def new_champs(page, d, tid, t):
    """Championship flights the open team page lists that this team doesn't have yet (it won its flight since the
    last pull): collect each one. The next pull fetches their scorecards. A team is in one championship a day, so
    the date tells a known one (older entries don't keep the link's text)."""
    have = {c["date"] for c in t.get("champs") or []}
    found = [c for c in stt.parse_team_page(page)["champs"] if c["date"] not in have]
    keys = d["_progress"].setdefault("champ_keys", {})
    for i, c in enumerate(found):
        pre = stt.champ_pre_key(t, c["name"], c["date"])
        if not keys.get(pre):
            keys[pre] = stt.crawl_champ(page, d, None, c, tid, t["url"], on_team_page=i == 0)
        if keys[pre]:
            t.setdefault("champs", []).append(stt.champ_ref(keys[pre], c["name"]))
            print(f"  {t.get('name')}: in {keys[pre]}", flush=True)
    return len(found)


def _ids_after_click(page, sel, wait=20):
    if not page.query_selector(sel):
        return None
    stt.click(page, sel)
    for _ in range(wait // 2):
        html = page.content()
        ids = re.findall(r"ViewScore\((\d+),7,", html)
        if ids:
            return list(dict.fromkeys(ids))
        page.wait_for_timeout(2000)
    return []


def subflight_ids(page, team_url):
    stt.goto(page, team_url)
    stt._check_blocked(page)
    own = list(dict.fromkeys(re.findall(r"ViewScore\((\d+),7,", page.content())))
    if page.query_selector("#ctl00_mainContent_lnkSubFlightForTeams"):
        stt.click(page, "#ctl00_mainContent_lnkSubFlightForTeams")
        ids = _ids_after_click(page, "#ctl00_mainContent_lnkMatchSummaryForSubFlight")
        if ids:
            return ids, own, "subflight"
        stt.goto(page, team_url)
    ids = _ids_after_click(page, "#ctl00_mainContent_lnkMatchSummaryForTeams")
    return (ids or own), own, "team"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2026)
    ap.add_argument("--state", required=True, help="district, e.g. NEVADA")
    ap.add_argument("--since", default="2026-11-01")
    ap.add_argument("--no-rosters", action="store_true",
                    help="skip re-reading each active team's Players list")
    ap.add_argument("--skip-list", action="store_true",
                    help="don't re-read match lists; only refetch pending known matches")
    a = ap.parse_args()
    since = dt.date.fromisoformat(a.since)
    today = dt.date.today()
    state = a.state.upper()
    stt.set_year(a.year)
    d = stt.load_store()
    joined = add_registered_teams(d, state, a.year, today)
    if joined:
        print(f"{len(joined)} teams from the registration rosters: their leagues have started", flush=True)
    teams = active_teams(d, state, since)
    groups = {}
    for tid, t in teams.items():
        groups.setdefault((t.get("league", "").upper(), t.get("flight", "").upper()), []).append(tid)
    champs = [(k, c) for k, c in d["champ_flights"].items()
              if (_date(c.get("date", "")) or dt.date.min) >= since
              and d["teams"].get(c.get("from_team", ""), {}).get("url")
              and c.get("from_team", "").startswith(state + "|")]
    print(f"{state} {a.year}: {len(teams)} active teams in {len(groups)} subflights; "
          f"{len(champs)} championship flights since {since}", flush=True)
    q = d["_progress"]["match_queue"]
    todo = set()
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun")
            ctx.close()
            sys.exit(stt.CAPTCHA_EXIT)
        t0 = time.time()
        for tid in teams:                      # known matches still waiting for a score
            for mid in d["teams"][tid].get("match_ids", []):
                m = d["matches"].get(f"L{mid}")
                if m and pending(m, since, today):
                    q.setdefault(f"L{mid}", {"tl_id": mid, "t": 7})
                    todo.add(f"L{mid}")
        print(f"  {len(todo)} known matches waiting for a score", flush=True)
        for i, (g, tids) in enumerate([] if a.skip_list else groups.items(), 1):
            seen = set()
            ids, own, how = subflight_ids(page, d["teams"][tids[0]]["url"])
            seen.update(ids)
            if how == "team":          # no subflight summary: read every team of the flight
                for tid in tids[1:]:
                    more, _, _ = subflight_ids(page, d["teams"][tid]["url"])
                    seen.update(more)
            for mid in seen:
                k = f"L{mid}"
                m = d["matches"].get(k)
                if not m or pending(m, since, today):
                    q.setdefault(k, {"tl_id": mid, "t": 7})
                    todo.add(k)
            for tid in tids:
                t = d["teams"][tid]
                t["match_ids"] = list(dict.fromkeys(t.get("match_ids", []) + [
                    x for x in seen if tid in (d["matches"].get(f"L{x}", {}).get("teams") or [])]))
            if i % 10 == 0 or i == len(groups):
                print(f"  {i}/{len(groups)} subflights ({how})  {len(todo)} to fetch  "
                      f"{(time.time() - t0) / i:.1f}s each", flush=True)
                stt.save_store(d)
        for ckey, c in ([] if a.skip_list else champs):
            name, date = ckey.rsplit("|", 1)
            try:
                stt.crawl_champ(page, d, ckey, {"name": name, "date": date}, c["from_team"],
                                d["teams"][c["from_team"]]["url"])
            except RuntimeError:
                raise
            except Exception as e:
                print(f"  [warn] {ckey}: {e}")
            for mid in d["champ_flights"][ckey]["match_ids"]:
                if f"C{mid}" not in d["matches"]:
                    todo.add(f"C{mid}")
        stt.save_store(d)
        todo = sorted(todo)
        print(f"fetching {len(todo)} scorecards", flush=True)
        for i, k in enumerate(todo, 1):
            stt.fetch_match(page, d, k, q.get(k) or {"tl_id": k[1:], "t": 7 if k[0] == "L" else 12})
            m = d["matches"][k]
            for tid in m.get("teams", []):
                if tid in d["teams"] and k[0] == "L":
                    ml = d["teams"][tid].setdefault("match_ids", [])
                    if k[1:] not in ml:
                        ml.append(k[1:])
            if i % 25 == 0:
                print(f"  {i}/{len(todo)}", flush=True)
                stt.save_store(d)
        if not a.no_rosters:   # players can join a team until late in the season
            added = changed = 0
            for i, tid in enumerate(teams, 1):
                t = d["teams"][tid]
                if not t.get("url"):
                    continue
                try:
                    stt.goto(page, t["url"])
                    stt._check_blocked(page)
                    roster = stt._extract_roster(page)
                    keep_printed(page, d, tid, t)
                    new_champs(page, d, tid, t)
                except RuntimeError:
                    raise
                except Exception as e:
                    print(f"  [warn] roster {tid}: {e}", flush=True)
                    continue
                if not roster or roster == t.get("roster"):
                    continue
                old = {stt.norm(r["name"]) for r in t.get("roster", [])}
                new = [r["name"] for r in roster if stt.norm(r["name"]) not in old]
                if new:
                    print(f"  {t.get('name')}: +{', '.join(new)}", flush=True)
                added += len(new)
                changed += 1
                t["roster"] = roster
                if i % 25 == 0:
                    stt.save_store(d)
            print(f"  rosters: {changed} teams changed, {added} players added", flush=True)
        ctx.close()
    stt.clean_store(d)
    stt.save_store(d)
    print(f"done: {len(todo)} scorecards fetched for {state}")


if __name__ == "__main__":
    main()
