"""Fold crawl aliases into the player they are, before anything reads the crawl.

The crawl gives a person with no TennisLink id an ``x:`` id. Often that is a
listed player whose name the crawl couldn't tie to their id on one team (e.g.
Nicole Reyes's 2026 mixed matches with Kyle Knecht). Page links already follow
those aliases (build_directory._crawl_aliases, PR 190); this moves the alias's
matches into the real player's crawl record so their match history, shIQ and
Bump count them too (Shirin, 2026-12-04).

Same rule as PR 190, on team evidence only: an ``x:`` alias joins the one
person with a TennisLink id, the same name and a compatible gender who played
on the same team (same captain + division for renamed STATE/CAPTAIN/DIVISION
teams, punctuation ignored), in any crawled season. No hit, or several, stays
as it is. A name-only match is never folded.

The best team evidence is the player's own TennisLink page, which lists every team they registered on, in any
district (the crawl keeps it as player_teams_by_url). The crawl ties names to ids one district at a time, so John
Shook of Las Vegas became a second, unrated person on his three Orange County teams (Shirin, 2026-12-29). An alias
on a team that one same-name player's own page lists is that player (_own_page_aliases), and those teams count as
theirs for the rule above. Pages read just to settle namesakes are in data/player_pages.json (7,898 players, 2026-12-30;
Shirin: "Read all").

A playoff team is renamed (Colorado's "TTA BLUE" played Sectionals as INTERMOUNTAIN/LE/18&OVER9.0XD), while pages keep
the club name. So an alias on a playoff team also joins when the player's page lists, that season, a team of the same
division with the same captain, a team of the same name, or the one club team that at least three of the playoff
team's players list (_playoff_aliases).

A disqualified player often splits in two: rosters from before the DQ show the
old level, the NTRP list the new one, and the two share no team. So an alias
TennisLink tags (DQ) also joins the one person with an id, the same name and
gender in the same district (_dq_aliases). The other way round too: when the tag is on the person with an id, an
untagged alias one or two levels up is their later roster (Parker Holland, 3.5 tagged (DQ), then 4.0 on a combo
team).
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote

from engine.normalize import _nkey

_MAP: dict | None = None
_REAL: dict = {}
_LISTS: dict | None = None
_PAGES: dict | None = None
ROOT = Path(__file__).resolve().parent.parent
# ratings-list code -> the district the crawl files its players under
LIST_DISTRICTS = {"nv": "NEVADA", "ut": "UTAH", "id": "IDAHO", "co": "COLORADO", "mt": "MONTANA", "wy": "WYOMING",
                  "dc": "WASHINGTON D.C.", "md": "MARYLAND", "va": "VIRGINIA", "nc": "NO. CALIFORNIA",
                  "sf": "NO. CALIFORNIA"}


def team_sig(key: str) -> tuple:
    """A team's identity across stages and years (see build_directory._team_sig)."""
    last = key.rsplit("|", 1)[-1]
    parts = last.split("/")
    if len(parts) >= 3:
        return ("R", parts[1].strip().upper(), re.sub(r"[^A-Z0-9]", "", "".join(parts[2:]).upper()))
    return ("K", key)


def _genders(years: dict) -> dict:
    from engine.build_directory import _people_genders
    return _people_genders(years)


def alias_map(years: dict | None = None) -> dict:
    """{x: alias pid: real pid} across every crawled season (cached)."""
    global _MAP
    cache = years is None
    if cache and _MAP is not None:
        return _MAP
    if cache:
        from engine.crawl_events import crawl_years, load_raw_crawl
        years = {y: c for y in crawl_years() if (c := load_raw_crawl(y))}
    gender = _genders(years)
    sigs: dict = defaultdict(set)
    names: dict = {}
    played: set = set()
    for c in years.values():
        for pid, person in (c.get("people") or {}).items():
            sigs[pid].update(team_sig(t) for t in person.get("teams") or [])
            names.setdefault(pid, _nkey(person.get("name") or ""))
            if person.get("matches"):
                played.add(pid)
    by_name: dict = defaultdict(list)
    for pid, nk in names.items():
        if not str(pid).startswith("x:") and nk:
            by_name[nk].append(pid)
    out, listed = _own_page_aliases(years, names)
    for pid, teams in listed.items():
        sigs[pid].update(team_sig(t) for t in teams)
        if pid not in names and pid in _list_people():  # on a ratings list, but every crawled match is an alias's
            names[pid] = _nkey(_list_people()[pid].get("name") or "")
            by_name[names[pid]].append(pid)
    out.update(_playoff_aliases(years, by_name, gender, out))
    for pid, nk in names.items():
        if not str(pid).startswith("x:") or pid in out:
            continue
        ga = gender.get(pid)
        hits = [real for real in by_name.get(nk, ())
                if not (ga and gender.get(real) and gender.get(real) != ga) and sigs[pid] & sigs[real]]
        if len(hits) == 1:
            out[pid] = hits[0]
    out.update(_dq_aliases(years, by_name, gender, out))
    out.update(_nickname_aliases(names, sigs, played, gender, out))
    if cache:
        _MAP = out
        reals = set(out.values())
        rows = _list_people()  # a player whose every crawled team is out of state has no record of their own
        _REAL.update({pid: rows[pid] for pid in reals if pid in rows})
        for y in sorted(years):  # newest season's record wins
            for pid, person in (years[y].get("people") or {}).items():
                if pid in reals:
                    _REAL[pid] = person
    return out


def _tl_id(history_url: str | None) -> str | None:
    """The TennisLink player id in a ratings-list link (its par1)."""
    m = re.search(r"[?&]par1=([^&]+)", history_url or "")
    return unquote(m.group(1)) if m else None


def _list_people() -> dict:
    """{TennisLink id: the start of a crawl record} for everyone on a ratings list; the newest list wins."""
    global _LISTS
    if _LISTS is None:
        _LISTS = {}
        from engine.ntrp_lists import list_files
        for f, _, code in list_files(data_dir=str(ROOT / "data")):  # newest year, then a state list, wins
            state_area = LIST_DISTRICTS.get(code) if len(code) == 2 else None
            if len(code) == 2 and not state_area:
                continue
            for r in json.loads(open(f).read()):
                # a section list's row names its district (SAN DIEGO, NORTH TEXAS ...)
                area = state_area or r.get("district") or (r.get("section") or "").replace("USTA/", "") or None
                if pid := _tl_id(r.get("history_url")):
                    _LISTS[pid] = {"name": r.get("name"), "area": area, "city": r.get("city"), "tl_pid": pid,
                                   "history_url": r["history_url"], "on_list": True, "on_nv_list": area == "NEVADA",
                                   "unresolved": False}
    return _LISTS


def _saved_pages() -> dict:
    """{TennisLink id: {"name", "teams": {year: [team keys]}}} read from players' own pages to settle namesakes."""
    global _PAGES
    if _PAGES is None:
        f = ROOT / "data" / "player_pages.json"
        _PAGES = json.loads(f.read_text()) if f.exists() else {}
    return _PAGES


def _year_pages(year, crawl: dict) -> dict:
    """{TennisLink id: teams their own page lists for a season}, from the crawl and the pages read since."""
    out: dict = defaultdict(set)
    for url, teams in (crawl.get("player_teams_by_url") or {}).items():
        if pid := _tl_id(url):
            out[pid].update(teams)
    for pid, rec in _saved_pages().items():
        if teams := rec["teams"].get(str(year)):
            out[pid].update(teams)
    return out


def _person_teams(person: dict, matches: dict) -> set:
    """A crawl person's teams, with the side they played for in each match (an opponent's record often lists none)."""
    out = set(person.get("teams") or [])
    for mid, _, side in person.get("matches") or []:
        pair = (matches.get(mid) or {}).get("teams") or []
        if len(pair) == 2 and side in ("home", "away"):
            out.add(pair[side == "away"])
    return out


def _own_page_aliases(years: dict, names: dict) -> tuple[dict, dict]:
    """({x: alias: real pid}, {real pid: teams their own TennisLink page lists}). An alias joins the player whose page
    lists one of its teams under its name. A team that two same-name players both list settles nothing, nor does an
    alias whose teams belong to two players."""
    pages: dict = defaultdict(set)
    found: dict = defaultdict(set)
    for y, c in years.items():
        claims: dict = defaultdict(set)
        for pid, teams in _year_pages(y, c).items():
            nk = names.get(pid) or _nkey((_list_people().get(pid) or {}).get("name") or "")
            if not nk:
                continue
            pages[pid].update(teams)
            for t in teams:
                claims[(nk, t)].add(pid)
        for pid, person in (c.get("people") or {}).items():
            if str(pid).startswith("x:"):
                nk = _nkey(person.get("name") or "")
                for t in _person_teams(person, c.get("matches") or {}):
                    found[pid].add(frozenset(claims.get((nk, t), ())))
    out = {}
    for pid, hits in found.items():
        hits = hits - {frozenset()}
        if len(hits) == 1 and len(who := next(iter(hits))) == 1:
            out[pid] = next(iter(who))
    return out, pages


def _division(key: str) -> tuple:
    """(tri-level, mixed, age group, top level) of a team, as far as its league and flight say."""
    p = key.split("|")
    s = re.sub(r"\d+/\d+/\d{4}|^\s*20\d\d", " ", " ".join(p[1:3]).upper())
    levels = {float(n) for n in re.findall(r"(?<!\d)(1?\d\.[05])(?!\d)", s)}
    age = re.search(r"\b(18|40|50|55|65|70|75)\b", s)
    return "TRI" in s, "MIX" in s or "MX" in s, age and age.group(1), max(levels, default=None)


def _same_division(a: str, b: str) -> bool:
    (tri, mixed, age, top), (tri2, mixed2, age2, top2) = _division(a), _division(b)
    return (tri, mixed, top) == (tri2, mixed2, top2) and top is not None and (tri or not age or not age2 or age == age2)


def _team_name(key: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", key.rsplit("|", 1)[-1].upper()) or key


def _captain(key: str) -> str | None:
    parts = key.rsplit("|", 1)[-1].split("/")
    return parts[1].strip().upper() if len(parts) >= 3 else None


def _playoff_aliases(years: dict, by_name: dict, gender: dict, taken: dict) -> dict:
    """{x: alias: real pid} for aliases on renamed playoff teams, from the club team the player's own page lists that
    season (see the module docstring). Two players who both fit settle nothing."""
    found: dict = defaultdict(set)
    for y, c in years.items():
        pages = _year_pages(y, c)
        rosters: dict = defaultdict(dict)
        for pid, person in (c.get("people") or {}).items():
            for t in _person_teams(person, c.get("matches") or {}):
                if t.startswith("CHAMP|"):
                    rosters[t][pid] = _nkey(person.get("name") or "")
        for t, players in rosters.items():
            fits, votes = {}, defaultdict(set)
            for pid, nk in players.items():
                for real in ([pid] if not str(pid).startswith("x:") else by_name.get(nk, ())):
                    ga, gb = gender.get(pid), gender.get(real)
                    if real not in pages or (ga and gb and ga != gb):
                        continue
                    fits[pid, real] = {q for q in pages[real] if _same_division(t, q)}
                    for q in fits[pid, real]:
                        votes[q].add(nk)
            age = _division(t)[2]
            aged = {q: v for q, v in votes.items() if age and _division(q)[2] == age}
            votes = aged or votes  # an 18+ playoff team came from an 18+ team, not the same friends' fall team
            top = sorted(votes, key=lambda q: (-len(votes[q]), q))[:2]
            club = top[0] if top and len(votes[top[0]]) >= 3 and (
                len(top) < 2 or 2 * len(votes[top[1]]) <= len(votes[top[0]])) else None
            for (pid, real), teams in fits.items():
                if str(pid).startswith("x:") and pid not in taken and (
                        club in teams or any(_captain(q) and _captain(q) == _captain(t) for q in teams)
                        or any(_team_name(q) == _team_name(t) for q in pages[real])):
                    found[pid].add(real)
    return {pid: next(iter(reals)) for pid, reals in found.items() if len(reals) == 1}


def _dq_aliases(years: dict, by_name: dict, gender: dict, taken: dict) -> dict:
    """{x: alias: real pid} by name and district, for a season's aliases a scorecard tags (DQ), and for untagged ones
    half a level or a level above a real player it tags. None or several stays."""
    from engine.crawl_events import dq_names, saved_dq_marks
    out: dict = {}
    for y, c in years.items():
        saved, people, ms = saved_dq_marks(y), c.get("people") or {}, c.get("matches") or {}

        def tagged(person: dict) -> bool:
            nk = _nkey(person.get("name") or "")
            return any(
                nk == _nkey(n) for mid, line, _ in person.get("matches") or []
                for ln in (ms.get(mid) or {}).get("lines") or [] if ln.get("line") == line
                for n in dq_names({**ln, "marks": {**(ln.get("marks") or {}), **{
                    n: k for n, k in saved.get(mid, {}).items()
                    if n in (ln.get("players_home") or []) + (ln.get("players_away") or [])}}}))

        for pid, person in people.items():
            nk = _nkey(person.get("name") or "")
            if not str(pid).startswith("x:") or pid in taken or nk not in by_name:
                continue
            ga = gender.get(pid)
            hits = [r for r in by_name[nk] if r in people and people[r].get("area") == person.get("area")
                    and not (ga and gender.get(r) and gender.get(r) != ga)]
            if len(hits) == 1 and (tagged(person) or (
                    _moved_up(people[hits[0]], person) and tagged(people[hits[0]]))):
                out[pid] = hits[0]
    return out


def _moved_up(before: dict, after: dict) -> bool:
    """The second record's roster level is half a level or a level above the first's."""
    try:
        return 0 < float(after.get("ntrp")) - float(before.get("ntrp")) <= 1
    except (TypeError, ValueError):
        return False


# common short forms that aren't a prefix of the full first name (a prefix like Dani/Danielle needs no entry)
NICKNAMES = {
    "elizabeth": {"liz", "beth", "betsy", "betty", "lisa", "eliza"}, "margaret": {"peggy", "maggie", "meg", "marge"},
    "katherine": {"kathy", "kate", "katie", "kat"}, "catherine": {"cathy", "kate", "katie", "cat"},
    "kathleen": {"kathy", "kate", "katie"}, "william": {"bill", "billy", "will", "liam"}, "robert": {"bob", "bobby", "rob"},
    "richard": {"rick", "rich", "dick"}, "james": {"jim", "jimmy", "jamie"}, "michael": {"mike"},
    "rebecca": {"becky", "becca"}, "patricia": {"patty", "trish", "tricia", "pat"}, "jennifer": {"jen", "jenny"},
    "susan": {"sue", "suzy"}, "deborah": {"debbie", "deb", "debi"}, "debra": {"debbie", "deb", "debi"},
    "theodore": {"ted", "teddy"}, "edward": {"ed", "eddie", "ted"}, "joseph": {"joe", "joey"}, "anthony": {"tony"},
    "charles": {"chuck", "charlie"}, "victoria": {"vicky", "tori"}, "alexandra": {"alex", "sasha"},
}


def _first_names_match(a: str, b: str) -> bool:
    """One first name is the other's short form: a prefix of 3+ letters (Dani / Danielle) or a known nickname."""
    a, b = (a, b) if len(a) <= len(b) else (b, a)
    if a == b:
        return False  # same full name is the exact-name rule's job
    if len(a) >= 3 and b.startswith(a):
        return True
    return a in NICKNAMES.get(b, ())


def _nickname_aliases(names: dict, sigs: dict, played: set, gender: dict, taken: dict) -> dict:
    """A roster-only ``x:`` person (on a TennisLink roster, never in a match, in no season) joins the one teammate
    with a TennisLink id, the same last name and a short or long form of the same first name (Shirin, 2026-12-21:
    DTC2's fall roster lists "Danielle Ambrosio", her scorecards and the NTRP list "Dani Ambrosio"). Same team
    evidence as the exact-name rule; none or several candidates stays as it is."""
    by_sig: dict = defaultdict(set)
    for pid in names:
        if not str(pid).startswith("x:"):
            for s in sigs[pid]:
                by_sig[s].add(pid)
    out = {}
    for pid, nk in names.items():
        if not str(pid).startswith("x:") or pid in taken or pid in played:
            continue
        parts = nk.split()
        if len(parts) < 2:
            continue
        ga = gender.get(pid)
        cands = set().union(*(by_sig.get(s, set()) for s in sigs[pid])) if sigs[pid] else set()
        hits = []
        for real in cands:
            rp = names.get(real, "").split()
            if len(rp) < 2 or rp[-1] != parts[-1] or (ga and gender.get(real) and gender.get(real) != ga):
                continue
            if _first_names_match(parts[0], rp[0]):
                hits.append(real)
        if len(hits) == 1:
            out[pid] = hits[0]
    return out


def real_records() -> dict:
    """{real pid: their newest crawl record}, for a season where only the alias played."""
    alias_map()
    return _REAL


def fold(crawl: dict, amap: dict, real_records: dict | None = None) -> int:
    """Move each alias's matches and teams onto its real player in this season's crawl. Returns aliases folded."""
    people = crawl.get("people") or {}
    ident = crawl.get("identity_person") or {}
    for k, pid in ident.items():
        if pid in amap:
            ident[k] = amap[pid]
    n = 0
    for alias in [p for p in people if p in amap]:
        real, rec = amap[alias], people.pop(alias)
        have = people.get(real)
        if have is None:
            base = dict((real_records or {}).get(real) or {})
            have = people[real] = {**rec, **{k: v for k, v in base.items()
                                             if k in ("name", "area", "city", "tl_pid", "history_url", "on_list",
                                                      "on_nv_list", "unresolved")},
                                   "matches": [], "teams": []}
        seen = {tuple(r) for r in have.get("matches", [])}
        have["matches"] = list(have.get("matches", [])) + [r for r in rec.get("matches", []) if tuple(r) not in seen]
        have["teams"] = list(have.get("teams", [])) + [t for t in rec.get("teams", [])
                                                       if t not in set(have.get("teams", []))]
        have.setdefault("folded", []).append(alias)
        n += 1
    return n
