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

import math
from engine import ratings_v9 as V9

# 0.3 -> 0.4 (2026-12-16): with the slower shIQ, 2026 mixed Brier .19754 -> .19652 (0.5 ~same, 0.6 worse)
LR = 0.4            # offset step per unit of game share above/below expected
BOOST = 2.0         # ... doubled for a player's first BOOST_LINES mixed lines
BOOST_LINES = 5
MX_SLOPE, MX_FLOOR = 1.47, 0.073  # mixed win-chance curve: slope multiplier and upset floor (see PCT)
MAN_ABOVE = 0.2     # pair sum bonus per NTRP level the man is above the woman

OFF: dict = {}      # crawl pid -> [(date key, offset after that line)], date order
BASE: dict = {}     # crawl pid -> starting rating for players with no shIQ (their NTRP level - 0.25)
SEEDED: set = set() # ... of those, players with no NTRP level anywhere (started from the line's level)
N: dict = {}        # crawl pid -> mixed lines rated
PCT: dict = {}      # "match id|line" -> home side's win chance (whole %), from mxQ before the match
LINE_D: dict = {}   # crawl pid -> {"match id|line": [mxQ going in, after]} on the display scale
DISP: dict = {}     # crawl pid -> [(date key, display mxQ after that line)], date order
NOW: dict = {}      # crawl pid -> internal mxQ today (engine scale), for the Predictor's and Matchups' mixed chances


def display(eng_mx, anchor=None):
    """Display mxQ: internal mxQ on the shIQ display scale, under a ceiling from mixed evidence (Shirin,
    2026-12-13: Ryan Marchesi's mixed adjustment sat on a men's-3.0 display cap although in 7.0 mixed he
    plays 4.0 men). anchor: mixed_anchor()."""
    from engine.shiq_display import to_display
    return round(float(to_display(eng_mx, anchor)), 4)


def mixed_anchor(own, faced: list, day: int):
    """Display ceiling anchor from mixed play, like shIQ's (engine/shiq._level_played) but on mixed lines: the
    higher of the player's own level and the highest single level they've faced in mixed (the same-gender
    opponent's NTRP); when that level is one they've faced, their game share against it over the FORM_DAYS
    before `day` moves it. faced: [(day, level faced, game share)]."""
    from engine import shiq as S
    from engine.shiq_display import CEILING_UP
    top = max((lv for _, lv, _ in faced if lv), default=None)
    vals = [v for v in (top, own) if v]
    if not vals:
        return None
    lv = max(vals)
    if top != lv:
        return lv
    at = [sh for d, x, sh in faced if x == top and day - d <= S.FORM_DAYS]
    if not at:
        return lv
    n, share = len(at), sum(at) / len(at)
    s = 0.5 + (share - 0.5) * n / (n + S.FORM_PRIOR)
    cap = lv + max(-0.45, min(CEILING_UP, S.FORM_AT_50 + S.FORM_SLOPE * (s - 0.5)))
    return round(cap - CEILING_UP, 4)


def _faced(p, opp: list, lvl: dict, gender: dict, pre: dict | None = None):
    """The single level p faced on a mixed line: the same-gender opponent, judged by how strong they actually
    are going into the line (their rating on the display scale, as the NTRP band it falls in: 3.01-3.50 is a
    3.5), not by their NTRP (Shirin, 2026-12-15: a "3.5" woman rated about 2.6 lifted Nicole Palichat's mixed
    ceiling to 3.5; 2026 mixed lines, Brier .1959 by NTRP vs .1953 by actual strength). With no rating to go
    on, their NTRP; when the opponents' genders are unknown (out-of-state playoff teams), nothing."""
    same = [o for o in opp if gender.get(o) and gender.get(o) == gender.get(p)]
    if not same:
        return None
    o = same[0]
    if pre and pre.get(o) is not None:
        from engine.shiq_display import to_display
        return math.ceil(float(to_display(pre[o], lvl.get(o))) * 2 - 1e-9) / 2
    return lvl.get(o)


def disp_asof(pid, when):
    """pid's display mxQ after their last mixed line on or before `when`; None before any."""
    pts = DISP.get(pid)
    if not pts or not when:
        return None
    i = bisect_right(pts, (when, float("inf")))
    return pts[i - 1][1] if i else None


def _dkey(d):
    try:
        mo, dd, yy = (int(x) for x in str(d or "").split("/"))
        return (yy, mo, dd)
    except ValueError:
        return None


def _level(person: dict):
    """The person's NTRP level in that season's crawl (roster "ntrp", else their USTA "level")."""
    from engine.crawl_events import _person_level
    return _person_level(person)


def line_level(m: dict, ln: dict):
    """The line's level as a number (combined, e.g. 8.0 for an 8.0 mixed line), else None."""
    from engine.crawl_events import _level
    try:
        return float(_level(m, ln))
    except (TypeError, ValueError):
        return None


MAN_SPLIT = 0.07  # unknown pair's split of a mixed line's level: identified 2024-26 pairs have the man 0.14 above
                  # the woman on average (8.0: 55% two 4.0s, 25% man 4.5 + woman 3.5, 12% the other way)


def _seed(combo, gender: str = "") -> float:
    """Start for a player with no shIQ and no NTRP level (mostly out-of-state playoff opponents): half the
    line's combined level - 0.25, so an 8.0 Nationals opponent starts at 3.75, not 3.0 (Shirin, 2026-12-10:
    Kyle's 8.0 Nationals opponents showed 3.00). Forward test 2026: Brier 0.1977 -> 0.1964 (identified lines),
    0.2145 -> 0.2091 (all lines)."""
    if combo is None:
        return 3.0
    v = combo / 2 + (MAN_SPLIT if gender == "M" else -MAN_SPLIT if gender == "F" else 0.0) if combo > 5.5 else combo
    return max(2.0, min(5.5, v - 0.25))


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
    engine-scale shIQ going into that date (None for a player with none). Fills OFF, BASE, N, PCT, LINE_D and
    DISP; returns the number of lines rated."""
    from engine.crawl_events import is_mixed
    OFF.clear(); BASE.clear(); SEEDED.clear(); N.clear(); PCT.clear(); LINE_D.clear(); DISP.clear(); NOW.clear()
    alias = alias or {}
    lines, seen = [], set()
    any_lvl: dict = {}  # a level from any season, for a season whose crawl left it blank
    for year, c in sorted(year_crawls.items()):
        for pid, person in ((c or {}).get("people") or {}).items():
            x = _level(person)
            if x is not None:
                any_lvl[alias.get(pid, pid)] = x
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
                lines.append((dk, ref, h, a, share, {p: lvl.get(p) or any_lvl.get(p) for p in h + a}, line_level(m, ln)))
    lines.sort(key=lambda t: t[0])
    cur: dict = {}
    faced: dict = {}  # pid -> [(day, single level faced, game share)]
    own: dict = {}    # pid -> NTRP level on their latest mixed line
    for dk, ref, h, a, share, lvl, combo in lines:
        day = dk[0] * 372 + dk[1] * 31 + dk[2]
        before = (dk[0], dk[1], dk[2] - 1)

        sh = {p: shiq_asof(p, before) for p in h + a}
        for p in h + a:
            if sh[p] is None and p not in BASE:
                BASE[p] = (lvl[p] - 0.25) if lvl.get(p) else _seed(combo, gender.get(p, ''))
                if not lvl.get(p):
                    SEEDED.add(p)

        def rating(p):
            return (BASE[p] if sh[p] is None else sh[p]) + cur.get(p, 0.0)
        pre = {p: rating(p) for p in h + a}
        gap = (sum(map(rating, h)) - sum(map(rating, a))) / 2 \
            + MAN_ABOVE * (man_above(h, lvl, gender) - man_above(a, lvl, gender)) / 2
        n = min(N.get(p, 0) for p in h + a)
        # mixed's own curve, refit 2026-12-16 on a clean forward test (shIQ as known on each day; fit on half of
        # 2026's mixed lines, checked on the other half): Brier .2034 -> .2017 (it was too cautious)
        PCT[ref] = round(100 * V9.win_probability(gap, MX_SLOPE * (2.0 + 2.5 * (1 - math.exp(-n / 3.0))), floor=MX_FLOOR))
        delta = share - V9.expected_game_share(gap, V9.K_DOUBLES)
        for p, sg in [(p, 1.0) for p in h] + [(p, -1.0) for p in a]:
            k = N.get(p, 0)
            cur[p] = cur.get(p, 0.0) + LR * (BOOST if k < BOOST_LINES else 1.0) * sg * delta
            N[p] = k + 1
            OFF.setdefault(p, []).append((dk, cur[p]))
            own[p] = lvl.get(p)
            anc0 = mixed_anchor(lvl.get(p), faced.get(p, []), day)
            opp = a if sg > 0 else h
            faced.setdefault(p, []).append((day, _faced(p, opp, lvl, gender, pre), share if sg > 0 else 1 - share))
            d0 = display(pre[p], anc0)
            d1 = display(rating(p), mixed_anchor(lvl.get(p), faced[p], day))
            LINE_D.setdefault(p, {})[ref] = [d0, d1]
            DISP.setdefault(p, []).append((dk, d1))
    # today's mxQ: shIQ keeps moving with regular matches between mixed lines, so the latest display point
    # follows it, like the internal mxQ Sharks picks on (Shirin, 2026-12-14: Nicole Palichat's mxQ sat at her
    # Nov 12 number while her shIQ rose)
    from datetime import date
    t = date.today()
    tk, tday = (t.year, t.month, t.day), t.year * 372 + t.month * 31 + t.day
    for p, pts in DISP.items():
        s_now = shiq_asof(p, tk)
        base = s_now if s_now is not None else BASE.get(p)
        if base is None:
            continue
        NOW[p] = round(base + cur.get(p, 0.0), 3)
        if pts[-1][0] >= tk:
            continue
        v = display(base + cur.get(p, 0.0), mixed_anchor(own.get(p), faced.get(p, []), tday))
        if abs(v - pts[-1][1]) > 1e-4:
            pts.append((tk, v))
    return len(lines)
