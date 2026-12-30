"""
engine/crawl_events.py
Court events from the TennisLink team crawl (data/tl_team_matches_<year>.json,
written by scrapers/scrape_tl_teams.py and scrapers/resolve_tl_players.py).

Each crawled line becomes an engine CourtEvent. Players are identified by
the identity pass's ``people`` ids, then mapped onto players.json keys
(same name key, Nevada, or an ``aka`` alias) so the crawl and the existing
standings data rate the same person. Crawled people who aren't in
players.json get their own key, ``tl::<person id>``.

Lines already present in the standings data are dropped so nothing is
counted twice. A line matches when it has the same winners and losers within
30 days (the standings and TennisLink can disagree on the date of a
rescheduled match).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from engine import ratings as R

ROOT = Path(__file__).resolve().parent.parent


def is_mixed(m: dict) -> bool:
    """True for a mixed doubles match. Mixed never feeds shIQ or Bump (Shirin):
    it isn't rated toward NTRP, and men's and women's levels aren't one scale.
    TennisLink puts "Mixed" in the league, the flight, or (for some playoff
    matches) only in the level path, so all three are checked."""
    return bool(m.get("mixed")) or any("MIXED" in (m.get(f) or "").upper() for f in ("league", "flight", "level"))


def tag_mixed_playoffs(crawl: dict) -> int:
    """Mark matches of mixed playoff flights ("mixed": True). Their match rows can carry only the subflight or a
    combined level ("9.0", "League National Inv"), so the flight name or the mixed team that led to it says so.
    Returns how many matches were marked."""
    n = 0
    matches = crawl.get("matches") or {}
    for cf in (crawl.get("champ_flights") or {}).values():
        if "MIXED" not in f'{cf.get("name") or ""} {cf.get("from_team") or ""}'.upper():
            continue
        for i in cf.get("match_ids") or []:
            m = matches.get(f"C{i}")
            if m is not None and not m.get("mixed"):
                m["mixed"] = True
                n += 1
    return n


def crawl_path(year: int = 2026) -> Path:
    """The old combined file (still read when no per-state files exist)."""
    return ROOT / "data" / f"tl_team_matches_{year}.json"


def crawl_dir(year: int = 2026) -> Path:
    """Per-state crawl files: data/crawl/<year>/<state code>.json."""
    return ROOT / "data" / "crawl" / str(year)


_MERGE_BY_ID = ("teams", "matches", "champ_flights", "identity_person", "player_teams_by_url")


def merge_crawls(parts: list[dict]) -> dict:
    """One crawl dict from per-state files. Teams, matches, champ flights and
    the identity maps merge by id (a record in two state files is the same
    record). People merge by id with the union of their ``matches`` refs and
    ``teams``; other fields come from the first file that has the person."""
    out: dict = {k: {} for k in _MERGE_BY_ID}
    out["people"] = {}
    out["states"] = []
    for part in parts:
        out["states"].append(part.get("code") or part.get("state"))
        for k in _MERGE_BY_ID:
            v = part.get(k)
            if isinstance(v, dict):
                for kk, vv in v.items():
                    out[k].setdefault(kk, vv)
        for pid, per in (part.get("people") or {}).items():
            have = out["people"].get(pid)
            if have is None:
                out["people"][pid] = dict(per)
                continue
            seen = {tuple(r) for r in have.get("matches", [])}
            have["matches"] = list(have.get("matches", [])) + [
                r for r in per.get("matches", []) if tuple(r) not in seen]
            on = set(have.get("teams", []))
            have["teams"] = list(have.get("teams", [])) + [t for t in per.get("teams", []) if t not in on]
        for k, v in part.items():   # anything else (e.g. _resolve): first file wins
            if k not in out and k not in ("year", "state", "code"):
                out[k] = v
    if parts:
        out["year"] = parts[0].get("year")
    return out


def fill_blank_teams(crawl: dict) -> int:
    """Scorecards read without their two team names (eight Nevada Mixed 6.0 matches in spring 2025): each team's own page
    lists its matches, so the two pages that list this one are its teams, and the rosters say which was home. Left alone
    unless exactly two teams list it and everyone on a side is on that team's roster, and only that way round. Changes
    ``crawl`` in place; returns matches filled."""
    from engine.crawl_history import norm_name
    teams = crawl.get("teams") or {}
    blank = {m["tl_id"]: m for m in (crawl.get("matches") or {}).values()
             if m.get("kind") == "league" and m.get("lines") and not m.get("home") and not m.get("away") and m.get("tl_id")}
    listed: dict = {i: [] for i in blank}
    for tid, t in teams.items() if blank else ():
        for i in t.get("match_ids") or []:
            if i in listed:
                listed[i].append(tid)
    n = 0
    renamed: dict = {}  # match key -> (home team, away team)
    for i, m in blank.items():
        if len(listed[i]) != 2:
            continue
        side = [{norm_name(p) for ln in m["lines"] for p in ln.get(k) or []} for k in ("players_home", "players_away")]
        on = {t: {norm_name(p.get("name") or "") for p in teams[t].get("roster") or []} for t in listed[i]}
        ways = [(h, a) for h, a in (listed[i], listed[i][::-1]) if side[0] and side[1] and side[0] <= on[h] and side[1] <= on[a]]
        if len(ways) != 1:
            continue
        old = m.get("teams") or []
        m["teams"] = list(ways[0])
        m["home"], m["away"] = (teams[t].get("name") or "" for t in ways[0])
        renamed[f"L{i}"] = (set(old), ways[0])
        n += 1
    for p in (crawl.get("people") or {}).values() if renamed else ():
        got = [renamed[r[0]] + (r[2],) for r in p.get("matches") or [] if r[0] in renamed]
        if got:
            blanks = set().union(*(g[0] for g in got))
            p["teams"] = list(dict.fromkeys([t for t in p.get("teams") or [] if t not in blanks] +
                                            [g[1][0 if g[2] == "home" else 1] for g in got]))
    return n


def join_same_slots(crawl: dict) -> int:
    """One name on one side of one scorecard line is one person, even when two regions' files, resolved apart, gave
    them different ids: Nationals players are ``x:`` people in the files of their opponents' states and TennisLink
    ids in their own (2026-12-26, when Mid-Atlantic came in). The other id's matches for that team move to the
    TennisLink id, or to the first file's ``x:`` id when neither has one. Two TennisLink ids are never joined.
    Matches for other teams stay put: those may be a namesake's. Changes ``crawl`` in place; returns ids emptied."""
    from engine.crawl_history import norm_name
    people, matches = crawl.get("people") or {}, crawl.get("matches") or {}
    order = {pid: i for i, pid in enumerate(people)}
    slots: dict = {}
    for pid, p in people.items():
        nm = norm_name(p.get("name") or "")
        for mid, line, side in p.get("matches") or []:
            slots.setdefault((mid, line, side, nm), set()).add(pid)

    def team_of(mid, side):
        ts = (matches.get(mid) or {}).get("teams") or []
        i = 0 if side == "home" else 1
        return ts[i] if i < len(ts) else None

    moves: dict = {}  # (id, team) -> the id its matches for that team belong to
    for (mid, _line, side, _nm), pids in slots.items():
        real = [x for x in pids if not str(x).startswith("x:")]
        if len(pids) < 2 or len(real) > 1:
            continue
        keep, team = real[0] if real else min(pids, key=order.get), team_of(mid, side)
        for pid in pids - {keep}:
            if team and str(moves.get((pid, team)) or "x:").startswith("x:"):  # a TennisLink id, once found, stays
                moves[(pid, team)] = keep
    for k in moves:  # an id that itself moves for this team passes on what it gets
        while (moves[k], k[1]) in moves:
            moves[k] = moves[(moves[k], k[1])]
    gone = 0
    for pid in sorted({p for p, _ in moves}, key=order.get):
        p, stay = people[pid], []
        for r in p.get("matches") or []:
            keep = moves.get((pid, team_of(r[0], r[2])))
            if not keep:
                stay.append(r)
            elif r not in people[keep].setdefault("matches", []):
                people[keep]["matches"] = people[keep]["matches"] + [r]
        for team in p.get("teams") or []:
            keep = moves.get((pid, team))
            if keep and team not in (people[keep].get("teams") or []):
                people[keep]["teams"] = list(people[keep].get("teams") or []) + [team]
        p["matches"], p["teams"] = stay, [t for t in p.get("teams") or [] if (pid, t) not in moves]
        if not stay:
            del people[pid]
            gone += 1
    for k, pid in (crawl.get("identity_person") or {}).items():
        keep = moves.get((pid, k.split("#", 1)[1] if "#" in k else None))
        if keep:
            crawl["identity_person"][k] = keep
    return gone


_RAW: Optional[dict] = None     # year -> crawl as crawled, while the site build shares one copy (share_crawls)
_LOADED: Optional[dict] = None  # year -> crawl ready to use


def share_crawls() -> None:
    """From here on every load_crawl(year) in this process returns the same dict instead of reading ~300 MB of JSON
    again: the site build asks ten times. For callers that only read it."""
    global _RAW, _LOADED
    if _RAW is None:
        _RAW, _LOADED = {}, {}


def load_raw_crawl(year: int = 2026) -> Optional[dict]:
    """The year's crawl files merged, as crawled (no alias folding or fixes)."""
    if _RAW is None:
        return _read_crawl(year)
    if year not in _RAW:
        _RAW[year] = _read_crawl(year)
    return _RAW[year]


def _read_crawl(year: int) -> Optional[dict]:
    files = sorted(crawl_dir(year).glob("*.json")) if crawl_dir(year).is_dir() else []
    if files:
        crawl = merge_crawls([json.loads(f.read_text()) for f in files])
        fill_blank_teams(crawl)
        join_same_slots(crawl)
    else:
        p = crawl_path(year)
        crawl = json.loads(p.read_text()) if p.exists() else None
    return crawl


def load_crawl(year: int = 2026) -> Optional[dict]:
    """The year's crawl: every data/crawl/<year>/*.json merged, else the old
    combined data/tl_team_matches_<year>.json, else None. Crawl aliases with
    team evidence are folded into their real player (engine/crawl_alias.py)."""
    if _LOADED is not None and year in _LOADED:
        return _LOADED[year]
    from engine import crawl_alias
    amap = crawl_alias.alias_map()  # reads every season as crawled, so before this one is changed below
    crawl = load_raw_crawl(year)
    if crawl:
        crawl_alias.fold(crawl, amap, crawl_alias.real_records())
        from engine.midatlantic import rename_champ_teams
        rename_champ_teams(crawl)
        fix_tri_level_lines(crawl)
        tag_mixed_playoffs(crawl)
        fill_roster_levels(crawl)
        add_dq_marks(crawl, year)
        add_awarded_matches(crawl, year)
    if _LOADED is not None:
        _LOADED[year] = crawl
    return crawl


FIRST_YEAR = 2024   # oldest season in data/crawl/


def crawl_years() -> list[int]:
    """Every season with crawl files, oldest first. A new season joins by itself with its first results pull."""
    ys = {int(d.name) for d in (ROOT / "data" / "crawl").glob("20[0-9][0-9]") if any(d.glob("*.json"))}
    ys |= {int(f.stem[-4:]) for f in (ROOT / "data").glob("tl_team_matches_20[0-9][0-9].json")}
    return sorted(y for y in ys if y >= FIRST_YEAR)


def has_results(crawl: Optional[dict]) -> bool:
    """At least one match with a winner: before that a season is only schedules, which registration already shows."""
    return any(ln.get("winner") for m in ((crawl or {}).get("matches") or {}).values() for ln in m.get("lines") or [])


def seasons_since(year: int) -> list[int]:
    """Seasons after ``year`` that have results."""
    return [y for y in crawl_years() if y > year and has_results(load_crawl(y))]


def load_rated_crawl(year: int = 2026) -> Optional[dict]:
    """The crawl shIQ rates as the current season: ``year``'s, plus every later season's results so far. The rating
    runs straight on across New Year, so nobody's number moves until new lines come in, and then only through those
    lines. A person in both keeps ``year``'s record (their starting level)."""
    crawl = load_crawl(year)
    later = [load_crawl(y) for y in seasons_since(year)] if crawl else []
    return merge_crawls([crawl, *later]) if later else crawl


_ROSTERS = None


def _opponent_rosters() -> dict:
    """team key -> {normalized name: level} from every data/opponent_rosters/*.json (TennisLink team rosters of
    opponents we couldn't identify, crawled 2026-12-03 and 2026-12-11)."""
    global _ROSTERS
    if _ROSTERS is None:
        from engine.crawl_history import norm_name
        _ROSTERS = {}
        d = Path(__file__).resolve().parent.parent / "data" / "opponent_rosters"
        for f in sorted(d.glob("rosters_*.json")) if d.is_dir() else []:
            for k, t in (json.loads(f.read_text()).get("teams") or {}).items():
                got = _ROSTERS.setdefault(k, {})
                for r in t.get("roster") or []:
                    hit = re.match(r"\s*([1-5]\.[05])", str(r.get("level") or ""))
                    if hit and r.get("name"):
                        got.setdefault(norm_name(r["name"]), hit.group(1))
    return _ROSTERS


def fill_roster_levels(crawl: dict) -> int:
    """Give each player with no level the level on their team's TennisLink roster (Shirin, 2026-12-11: "We
    should always know the opponents ratings"), so ratings start them at their real NTRP instead of a guess.
    Changes ``crawl`` in place; returns how many players got a level."""
    rosters = _opponent_rosters()
    if not rosters:
        return 0
    from engine.crawl_history import norm_name
    matches = crawl.get("matches") or {}
    n = 0
    for person in (crawl.get("people") or {}).values():
        if _person_level(person) is not None:
            continue
        key = norm_name(person.get("name") or "")
        for mid, _line, side in person.get("matches") or []:
            teams = (matches.get(mid) or {}).get("teams") or []
            i = 0 if side == "home" else 1 if side == "away" else None
            if i is None or i >= len(teams):
                continue
            lvl = (rosters.get(teams[i]) or {}).get(key)
            if lvl:
                person["level"] = lvl
                person["level_source"] = "opponent_roster"
                n += 1
                break
    return n


def _person_level(person: dict) -> Optional[float]:
    """The player's NTRP level for that season: the season's roster level ("ntrp", e.g. "3" or "3.5") first,
    else their USTA "level". "level" is the level at crawl time, so on a past season's crawl it is today's level
    (Shirin, 2026-12-14: Nicole Palichat, a 3.0 in 2024, was rated as a 3.5 in 2024 mixed)."""
    for txt in (person.get("ntrp"), person.get("level")):
        hit = re.match(r"\s*([1-5](?:\.[05])?)(?![\d.])", str(txt or ""))
        if hit:
            return float(hit.group(1))
    return None


TRI_LEVEL_MAX_UP = 0.5   # Tri-Level: play at your level or one level up


def fix_tri_level_lines(crawl: dict) -> int:
    """Fix Tri-Level scorecards whose line levels are mislabeled (Shirin,
    2026-11-30). TennisLink sometimes prints the levels in the wrong order,
    e.g. #1 Doubles '4.5' when four 3.5 players played it and #3 Doubles
    '3.5' when three 4.5 players did. Nobody may play below their own level,
    so each line's level must be at least its highest-rated player's. When the
    printed levels break that rule and a reordering of the same levels fits,
    use the reordering closest to the printed one. Players may also play at
    most one level up (TRI_LEVEL_MAX_UP, Shirin 2026-11-30), so a line is at
    most half a point above its lowest-rated player; when no reordering meets
    both rules, only the first one is used. Changes ``crawl`` in place;
    returns how many lines changed."""
    from itertools import permutations
    people = crawl.get("people", {})
    on_line: dict[tuple[str, str], list[float]] = {}
    for pid, person in people.items():
        lv = _person_level(person)
        if lv is None:
            continue
        ms = person.get("matches") or []
        if isinstance(ms, str):
            continue
        for mid, line, _side in ms:
            on_line.setdefault((mid, line), []).append(lv)
    changed = 0
    for mid, m in (crawl.get("matches") or {}).items():
        lines = [l for l in m.get("lines") or [] if l.get("level")]
        if len(lines) < 2:
            continue
        try:
            printed = [float(l["level"]) for l in lines]
        except (TypeError, ValueError):
            continue
        if len(set(printed)) < 2:
            continue
        need = [max(on_line.get((mid, l.get("line")), [0.0])) for l in lines]
        cap = [min(on_line.get((mid, l.get("line")), [9.0])) + TRI_LEVEL_MAX_UP for l in lines]
        fits_low = lambda lv: all(p >= n for p, n in zip(lv, need))
        fits_both = lambda lv: fits_low(lv) and all(p <= c for p, c in zip(lv, cap))
        if fits_both(printed):
            continue
        best = None
        for rule in (fits_both, fits_low):
            for perm in set(permutations(printed)):
                if rule(perm):
                    moves = sum(a != b for a, b in zip(perm, printed))
                    if best is None or moves < best[0]:
                        best = (moves, perm)
            if best is not None:
                break
        if best is None or list(best[1]) == printed:
            continue
        for l, lv in zip(lines, best[1]):
            if float(l["level"]) != lv:
                l["printed_level"] = l["level"]
                l["level"] = f"{lv:.1f}"
                changed += 1
    return changed


def _level(m: dict, line: dict) -> str:
    """'3.0' style level for a line: the line's own (Tri-Level), else from flight/league."""
    if line.get("level"):
        return line["level"]
    for txt in (m.get("flight") or "", m.get("league") or ""):
        x = re.search(r"(\d\.\d)\s*W", txt.upper()) or re.search(r"\b(\d\.\d)\b", txt)
        if x:
            return x.group(1)
    return ""


def person_keys(crawl: dict, pbn: dict) -> dict[str, str]:
    """crawl person id -> engine player key."""
    nv_keys = {}
    for k, p in pbn.items():
        if (p.get("state") or "NV").upper() == "NV":
            nv_keys.setdefault(R._name_key(p.get("name", "")), k)
    # Colorado, Utah and Idaho players also have full seasons in players.json
    # (their own dashboards), so playoff opponents from those states are
    # linked by name and state and keep their own ShiQ/Bump. "INTERMOUNTAIN"
    # (section-level team names) is linked only when the name is unique
    # among those states.
    other: dict[tuple[str, str], str] = {}
    by_name: dict[str, list[str]] = {}
    for k, p in pbn.items():
        st = (p.get("state") or "NV").upper()
        if st in AREA_STATE.values():
            nk = R._name_key(p.get("name", ""))
            other.setdefault((nk, st), k)
            by_name.setdefault(nk, []).append(k)
    out = {}
    for pid, person in crawl.get("people", {}).items():
        key = None
        area = person.get("area") or ""
        names = [person["name"]] + list(person.get("aka") or [])
        for nm in names:
            nk = R._name_key(nm)
            if area == "NEVADA":
                key = nv_keys.get(nk)
            elif area in AREA_STATE:
                key = other.get((nk, AREA_STATE[area]))
            elif area == "INTERMOUNTAIN" and len(by_name.get(nk, [])) == 1:
                key = by_name[nk][0]
            if key:
                break
        out[pid] = key or f"tl::{pid}"
    return out


AREA_STATE = {"COLORADO": "CO", "UTAH": "UT", "IDAHO": "ID"}


def played_level(person: dict, matches: Optional[dict] = None) -> Optional[float]:
    """Lowest NTRP level a crawled player played at, from the levels printed
    on their match lines (or the league name). Players can play up but not
    down, so the lowest is the best guess at their own level. Combo leagues
    (6.0, 7.0, ...) don't say a player's own level and are skipped."""
    if not matches:
        return None
    found = []
    for mid, line, _side in person.get("matches") or []:
        m = matches.get(mid) or {}
        lv = next((l.get("level") for l in m.get("lines") or []
                   if l.get("line") == line and l.get("level")), None)
        if not lv:
            hit = re.search(r"(?<![\d.])([1-5]\.[05])(?![\d/])", m.get("league") or "")
            lv = hit.group(1) if hit else None
        try:
            v = float(lv)
        except (TypeError, ValueError):
            continue
        if 1.5 <= v <= 5.5:
            found.append(v)
    return min(found) if found else None


def combo_level(person: dict, matches: Optional[dict] = None) -> Optional[float]:
    """Lowest combo level (6.0-10.0) a crawled player played at in non-mixed leagues, from the levels printed
    on their match lines (or the league name); None if they played none."""
    if not matches:
        return None
    found = []
    for mid, line, _side in person.get("matches") or []:
        m = matches.get(mid) or {}
        if "MIXED" in (m.get("league") or "").upper():
            continue
        lv = next((l.get("level") for l in m.get("lines") or []
                   if l.get("line") == line and l.get("level")), None)
        if not lv:
            hit = re.search(r"(?<![\d.])(\d{1,2}\.[05])(?![\d/])", m.get("league") or "")
            lv = hit.group(1) if hit else None
        try:
            v = float(lv)
        except (TypeError, ValueError):
            continue
        if 6.0 <= v <= 10.0:
            found.append(v)
    return min(found) if found else None


OOS_TR_FILE = ROOT / "data" / "oos_playoff_opponents_tr.json"
_oos_tr: Optional[dict] = None


def tr_baseline(person: dict) -> Optional[float]:
    """TennisRecord dynamic rating going into their first playoff match vs NV,
    for out-of-state playoff opponents (hand-collected by Shirin, Nov 2026)."""
    global _oos_tr
    if _oos_tr is None:
        try:
            rows = json.loads(OOS_TR_FILE.read_text())
        except (OSError, ValueError):
            rows = []
        _oos_tr = {(r["name"].strip().lower(), (r.get("state") or "").strip().lower()): r["tr"]
                   for r in rows if isinstance(r.get("tr"), (int, float))}
    key = ((person.get("name") or "").strip().lower(), (person.get("area") or "").strip().lower())
    return _oos_tr.get(key)


def baseline_for(person: dict, matches: Optional[dict] = None) -> Optional[float]:
    """Starting guess for a crawled player with no TennisRecord baseline:
    a quarter below their USTA level (mid-level). Out-of-state players at
    Sectionals/Nationals often have no level on record; with ``matches``
    (the crawl's match table) they start mid-level at the level they played."""
    tr = tr_baseline(person)
    if tr is not None:
        return float(tr)
    lv = re.match(r"(\d\.\d)", person.get("level") or person.get("ntrp") or "")
    if lv:
        return float(lv.group(1)) - 0.25
    try:
        return float(person.get("ntrp")) - 0.25
    except (TypeError, ValueError):
        pass
    played = played_level(person, matches)
    if played is not None:
        return played - 0.25
    # only combo leagues (e.g. 65+ 9.0): start at half the combo, a quarter down (9.0 -> 4.25), not the
    # engine's 3.0 default (Shirin, 2026-12-08: Kurt Chan, a 4.5, crashed to 2.59 after four 9.0 Nationals
    # losses to opponents who all started at 3.0)
    combo = combo_level(person, matches)
    return None if combo is None else combo / 2 - 0.25


def _sig(winners: list[str], losers: list[str]) -> tuple:
    # Score text differs between sources (match tiebreak "1-0" vs "10-7"), so
    # the signature is who won and who lost.
    return frozenset(winners), frozenset(losers)


def _day(date: str) -> int:
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", date or "")
    if not m:
        return -10**6
    mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return y * 372 + mo * 31 + d


def crawl_events(crawl: dict, pbn: dict, existing: list[R.CourtEvent] = ()
                 ) -> tuple[list[R.CourtEvent], dict[str, str]]:
    keys = person_keys(crawl, pbn)
    side_people: dict[tuple[str, str, str], list[str]] = {}
    for pid, person in crawl.get("people", {}).items():
        for mid, line, side in person.get("matches", []):
            side_people.setdefault((mid, line, side), []).append(keys[pid])

    # sig -> [(day, existing event or None)]
    seen: dict[tuple, list[tuple[int, Optional[R.CourtEvent]]]] = {}
    for e in existing:
        seen.setdefault(_sig(e.winner_keys, e.loser_keys), []).append((_day(e.date), e))
    out = []
    for mid, m in crawl.get("matches", {}).items():
        if is_mixed(m):
            continue
        for ln in m.get("lines", []):
            win = ln.get("winner")
            if win not in ("home", "away") or not ln.get("score"):
                continue
            home = side_people.get((mid, ln["line"], "home"), [])
            away = side_people.get((mid, ln["line"], "away"), [])
            if not home or not away or len(home) != len(away):
                continue
            w, l = (home, away) if win == "home" else (away, home)
            sig, day = _sig(w, l), _day(m["date"])
            dup = next((e for d, e in seen.get(sig, []) if abs(day - d) <= 30), False)
            if dup is not False:
                # Same line already in the standings data. The crawl has the date
                # the match was PLAYED; the standings keep the scheduled date of a
                # rescheduled match (e.g. scheduled 3/14, played 3/19). Use the
                # played date so ratings timelines line up with the crawl pages.
                if dup is not None:
                    if dup.date != m["date"]:
                        dup.date = m["date"]
                    dup.crawl_ref = f"{mid}|{ln['line']}"
                continue
            # A crawl line is never a duplicate of another crawl line: each
            # (match id, line) is one real court. Same pair beating the same pair
            # twice within 30 days is a real rematch (e.g. Sectionals round
            # robin, then the playoff), so it is not added to ``seen``.
            out.append(R.CourtEvent(date=m["date"], match_id=mid, line_label=ln["line"],
                                    division=_level(m, ln), winner_keys=list(w),
                                    loser_keys=list(l), score=ln["score"]))
    return out, keys


_STAR = re.compile(r"\s-\s*\*$")


def saved_dq_marks(year: int) -> dict:
    """{match key: {name: marker}} read after the crawl (data/dq_marks.json)."""
    f = ROOT / "data" / "dq_marks.json"
    return (json.loads(f.read_text()) if f.exists() else {}).get(str(year)) or {}


def add_awarded_matches(crawl: dict, year: int) -> None:
    """Matches TennisLink awarded whole to one side, whatever the lines say (data/awarded_matches.json: year -> match key
    -> "home"/"away"). The scorecard keeps its checkmarks and carries no star; only its team score, the results list and the
    standings show it."""
    f = ROOT / "data" / "awarded_matches.json"
    for key, side in (json.loads(f.read_text()).get(str(year), {}) if f.exists() else {}).items():
        if key in crawl["matches"]:
            crawl["matches"][key]["awarded"] = side


def add_dq_marks(crawl: dict, year: int) -> None:
    """Scorecard markers read after the crawl (data/dq_marks.json: year -> match key -> {name: marker}), put on the
    lines those players played."""
    for key, marks in saved_dq_marks(year).items():
        for ln in ((crawl.get("matches") or {}).get(key) or {}).get("lines") or []:
            on = {n: marks[n] for n in (ln.get("players_home") or []) + (ln.get("players_away") or []) if n in marks}
            if on:
                ln["marks"] = {**(ln.get("marks") or {}), **on}
    # a "*" still on a name ("Eve Helmer - *"), stored before crawls kept markers apart
    for m in (crawl.get("matches") or {}).values():
        for ln in m.get("lines") or []:
            for k in ("players_home", "players_away"):
                star = [n for n in ln.get(k) or [] if _STAR.search(n)]
                if star:
                    ln["marks"] = {**{_STAR.sub("", n): "*" for n in star}, **(ln.get("marks") or {})}
                    ln[k] = [_STAR.sub("", n) for n in ln[k]]
    for p in (crawl.get("people") or {}).values():
        if _STAR.search(p.get("name") or ""):
            p["name"] = _STAR.sub("", p["name"])


def dq_names(line: dict) -> list[str]:
    """Players TennisLink marks disqualified on a line, "(DQ)" or "(DQ)*"."""
    marked = [n for n, k in (line.get("marks") or {}).items() if k.startswith("DQ")]
    return list(dict.fromkeys([*(line.get("dq") or []), *marked]))


def star_names(line: dict) -> list[str]:
    """Players with a bare "*": their line was awarded to the opponents, but they weren't disqualified."""
    return [n for n, k in (line.get("marks") or {}).items() if k == "*"]


def line_void(line: dict) -> bool:
    """Whether a line's result doesn't stand, so it stays out of W-L. A plain "(DQ)" stands; "(DQ)*" and "*" gave
    the match to the opponents (Shirin, 2026-12-28). An older line that only says who was disqualified, without
    which marker, stays out until its scorecard is read again."""
    marks = line.get("marks") or {}
    if any(k.endswith("*") for k in marks.values()):
        return True
    return bool(line.get("dq")) and not any(n in marks for n in line["dq"])


def awarded(line: dict) -> str | None:
    """The side ("home" / "away") TennisLink awarded a line to: the opponents of the player marked "(DQ)*" or "*",
    whoever won on court. "" when both sides are marked, None when no one is."""
    marks = line.get("marks") or {}
    h, a = (any(marks.get(n, "").endswith("*") for n in line.get(k) or []) for k in ("players_home", "players_away"))
    return None if not (h or a) else "" if h and a else "away" if h else "home"


def standing_lines(m: dict) -> list[dict]:
    """A match's lines as TennisLink's team score counts them: an awarded line is a 6-0 6-0 win for the side it went
    to (its scorecards' lines won and game winning % both work out that way: matches 1010602529 and DTC #3 v DTC #1,
    spring 2026). A match awarded whole counts every line that way (add_awarded_matches). For team results, standings and tiebreaks only; ratings and the page's lines keep the played score."""
    out = []
    for ln in m.get("lines") or []:
        side = m.get("awarded") or awarded(ln)
        out.append(ln if side is None else
                   {**ln, "winner": side, "score": "6-0 6-0" if side else "", "status": "Completed"})
    return out
