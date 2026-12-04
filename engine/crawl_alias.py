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
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from engine.normalize import _nkey

YEARS = (2024, 2025, 2026)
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
        from engine.crawl_events import load_raw_crawl
        years = {y: c for y in YEARS if (c := load_raw_crawl(y))}
    gender = _genders(years)
    sigs: dict = defaultdict(set)
    names: dict = {}
    for c in years.values():
        for pid, person in (c.get("people") or {}).items():
            sigs[pid].update(team_sig(t) for t in person.get("teams") or [])
            names.setdefault(pid, _nkey(person.get("name") or ""))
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
    if cache:
        _MAP = out
        reals = set(out.values())
        for y in sorted(years):  # newest season's record wins
            for pid, person in (years[y].get("people") or {}).items():
                if pid in reals:
                    _REAL[pid] = person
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
