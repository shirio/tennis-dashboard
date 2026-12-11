"""mxQ: our mixed doubles rating (Shirin, 2026-12-10).

mxQ = a player's shIQ (engine scale, as of the match) plus a mixed offset learned from their mixed lines only.
Mixed never feeds shIQ or Bump; shIQ keeps moving with regular results and mxQ follows it. A player with no
shIQ (mixed only) starts at their NTRP level - 0.25 and learns from mixed alone.

Tested forward on 2024-26 mixed lines (each line predicted only from what came before; 2025 picked the
settings, 2026 graded, 6,690 lines with every player identified): Brier 0.2112 (shIQ + man-above-woman
bonus 0.085) -> 0.1979 with the offset; a fully separate mixed rating started from shIQ scored 0.2012, from
the NTRP level 0.2086. The man-above-woman bonus on top: none 0.1984, 0.085 0.1979, 0.2 0.1977 (best both years).
"""
from __future__ import annotations

from bisect import bisect_right

from engine import ratings_v9 as V9

LR = 0.3            # offset step per unit of game share above/below expected
BOOST = 2.0         # ... doubled for a player's first BOOST_LINES mixed lines
BOOST_LINES = 5
MAN_ABOVE = 0.2     # pair sum bonus per NTRP level the man is above the woman

OFF: dict = {}      # crawl pid -> [(date key, offset after that line)], date order
BASE: dict = {}     # crawl pid -> starting rating for players with no shIQ (level - 0.25)
N: dict = {}        # crawl pid -> mixed lines rated
PCT: dict = {}      # "match id|line" -> home side's win chance (whole %), from mxQ before the match


def _dkey(d):
    try:
        mo, dd, yy = (int(x) for x in str(d or "").split("/"))
        return (yy, mo, dd)
    except ValueError:
        return None


def _level(person: dict):
    try:
        return float(str(person.get("ntrp") or "").split()[0])
    except (ValueError, IndexError):
        return None


def man_above(pair: list, lvl: dict, gender: dict) -> float:
    """NTRP levels the man is above the woman (negative when she's above him); 0 unless one man + one woman."""
    a, b = pair
    if gender.get(a) and gender.get(b) and gender[a] != gender[b] and lvl.get(a) and lvl.get(b):
        man, wom = (a, b) if gender[a] == "M" else (b, a)
        return lvl[man] - lvl[wom]
    return 0.0


def offset_asof(pid, when) -> float:
    """pid's mixed offset after their last mixed line on or before `when` (a date key); 0 before any."""
    pts = OFF.get(pid)
    if not pts or not when:
        return 0.0
    i = bisect_right(pts, (when, float("inf")))
    return pts[i - 1][1] if i else 0.0


def compute(year_crawls: dict, shiq_asof, gender: dict, alias: dict | None = None) -> int:
    """Walk every mixed line in date order and learn each player's offset. shiq_asof(pid, date key) gives the
    engine-scale shIQ going into that date (None for a player with none). Fills OFF, BASE, N and PCT; returns
    the number of lines rated."""
    from engine.crawl_events import is_mixed
    OFF.clear(); BASE.clear(); N.clear(); PCT.clear()
    alias = alias or {}
    lines, seen = [], set()
    for year, c in sorted(year_crawls.items()):
        if not c:
            continue
        matches = c.get("matches") or {}
        side_people: dict = {}
        lvl: dict = {}
        for pid, person in (c.get("people") or {}).items():
            real = alias.get(pid, pid)
            x = _level(person)
            if x is not None:
                lvl[real] = x
            for mid, line, side in person.get("matches") or []:
                m = matches.get(mid)
                if m and is_mixed(m):
                    side_people.setdefault((mid, line, side), []).append(real)
        for mid, m in matches.items():
            if not is_mixed(m):
                continue
            dk = _dkey(m.get("date"))
            for ln in m.get("lines") or []:
                ref = f"{mid}|{ln.get('line')}"
                if ref in seen or not dk:
                    continue
                h = side_people.get((mid, ln.get("line"), "home")) or []
                a = side_people.get((mid, ln.get("line"), "away")) or []
                w, l_ = V9.games_won(ln.get("score") or "") if ln.get("winner") in ("home", "away") else (0, 0)
                if len(h) != 2 or len(a) != 2 or w + l_ == 0:
                    continue
                seen.add(ref)
                share = w / (w + l_) if ln["winner"] == "home" else l_ / (w + l_)
                lines.append((dk, ref, h, a, share, {p: lvl.get(p) for p in h + a}))
    lines.sort(key=lambda t: t[0])
    cur: dict = {}
    for dk, ref, h, a, share, lvl in lines:
        before = (dk[0], dk[1], dk[2] - 1)

        def rating(p):
            s = shiq_asof(p, before)
            if s is None:
                if p not in BASE:
                    BASE[p] = (lvl[p] - 0.25) if lvl.get(p) else 3.0
                s = BASE[p]
            return s + cur.get(p, 0.0)
        gap = (sum(map(rating, h)) - sum(map(rating, a))) / 2 \
            + MAN_ABOVE * (man_above(h, lvl, gender) - man_above(a, lvl, gender)) / 2
        n = min(N.get(p, 0) for p in h + a)
        PCT[ref] = round(100 * V9.win_probability(gap, matches=n))
        delta = share - V9.expected_game_share(gap, V9.K_DOUBLES)
        for p, sg in [(p, 1.0) for p in h] + [(p, -1.0) for p in a]:
            k = N.get(p, 0)
            cur[p] = cur.get(p, 0.0) + LR * (BOOST if k < BOOST_LINES else 1.0) * sg * delta
            N[p] = k + 1
            OFF.setdefault(p, []).append((dk, cur[p]))
    return len(lines)
