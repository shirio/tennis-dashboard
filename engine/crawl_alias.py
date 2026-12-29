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

A disqualified player often splits in two: rosters from before the DQ show the
old level, the NTRP list the new one, and the two share no team. So an alias
TennisLink tags (DQ) also joins the one person with an id, the same name and
gender in the same district (_dq_aliases). The other way round too: when the tag is on the person with an id, an
untagged alias one or two levels up is their later roster (Parker Holland, 3.5 tagged (DQ), then 4.0 on a combo
team).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from engine.normalize import _nkey

_MAP: dict | None = None
_REAL: dict = {}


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
    out = {}
    for pid, nk in names.items():
        if not str(pid).startswith("x:"):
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
        for y in sorted(years):  # newest season's record wins
            for pid, person in (years[y].get("people") or {}).items():
                if pid in reals:
                    _REAL[pid] = person
    return out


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
