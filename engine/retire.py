"""Retired lines: a partial score where the losing side stopped (Shirin, 2026-12-14).

TennisLink keeps the score winner first and only prints "Retired" beside the winner, so "2-3" with a home win
means the away side led 3-2 and retired. A line counts as retired when the winner was behind or level when play
stopped, or when the last set never finished, except in leagues that play timed matches (Winter leagues, socials),
where an unfinished set with the winner ahead is just the clock.

Scorecards read since 2026-12-28 also carry the line's printed status. "Timed Match" and "Retired" settle it; any other
status ("Completed" is what captains leave it on) falls back to the score.
"""
import re
from collections import Counter

ONE_SET: set = set()  # leagues where a line is routinely a single set (pro sets, one-set formats)
TIMED: set = set()  # league names (TennisLink's full name, year dropped) where unfinished sets are routine


def _sets(score):
    return [tuple(map(int, x.split("-"))) for x in str(score or "").split() if re.fullmatch(r"\d+-\d+", x)]


def _done(a, b):
    hi, lo = max(a, b), min(a, b)
    return ((hi == 6 and lo <= 4) or (hi == 7 and lo in (5, 6)) or (hi == 1 and lo == 0)
            or (hi >= 10 and hi - lo >= 2) or (hi >= 7 and hi - lo == 2) or (hi == 8 and lo <= 6))


def _key(league):
    return re.sub(r"\b20\d\d\b", "", str(league or "")).strip().upper()


def learn(crawls):
    """Mark leagues as timed when over 10% of their scored lines stop mid-set with the winner ahead."""
    n, cut, one = Counter(), Counter(), Counter()
    for c in crawls:
        for m in ((c or {}).get("matches") or {}).values():
            k = _key(m.get("league"))
            for ln in m.get("lines") or []:
                s = _sets(ln.get("score"))
                if not s:
                    continue
                n[k] += 1
                one[k] += len(s) == 1
                a = sum(x > y for x, y in s)
                b = sum(y > x for x, y in s)
                if not _done(*s[-1]) and a > b:
                    cut[k] += 1
    TIMED.clear()
    TIMED.update(k for k in n if n[k] >= 20 and cut[k] / n[k] > 0.10)
    ONE_SET.clear()
    ONE_SET.update(k for k in n if one[k] / n[k] > 0.10)


def _timed_status(status):
    return str(status or "").strip().lower() == "timed match"


def _finished(s, league=""):
    """Did these sets decide the line? Two sets won, or one full set where a line is a single set."""
    if not s or not _done(*s[-1]):
        return False
    won = max(sum(x > y for x, y in s), sum(y > x for x, y in s))
    return won >= 2 or (len(s) == 1 and (max(s[0]) >= 8 or _key(league) in ONE_SET))


def is_timed(score, league="", status=""):
    """Which set the clock cut short, counted from the end (1 = the last), or 0 (Shirin, 2026-12-28). A timed match that
    was played out isn't marked. A set cut short can still be followed by a match tiebreak ("5-7 4-1 1-0" is 2)."""
    s = _sets(score)
    if not s or not _timed_status(status):
        return 0
    if len(s) == 1:
        return 0 if _finished(s, league) else 1
    for back, st in enumerate(reversed(s), 1):
        if not _done(*st):
            return back
    return 0 if _finished(s, league) else 1


def is_retired(score, league="", status=""):
    s = _sets(score)
    if not s or _timed_status(status):
        return False
    if str(status or "").strip().lower() == "retired":
        return not _finished(s, league)
    a = sum(x > y for x, y in s)
    b = sum(y > x for x, y in s)
    if a <= b:  # the winner trailed or was level: only a retirement explains the result
        return True
    if not _done(*s[-1]):
        return _key(league) not in TIMED
    return False


def completed(score, league="", status=""):
    """The sets as they count for standings and tied matches, winner first (USTA Reg. 2.03N): when the loser
    retired, the winner is credited with every game still to play, and a split goes to a match tiebreak.
    "6-3 3-0" -> 6-3 6-0; "2-6 1-3" -> 2-6 6-3 1-0. Stopping between sets counts too: a lone "6-2" -> 6-2 6-0, except in one-set
    leagues (TennisLink scores it so: Spanish Oaks at Spanish Trail, Weekday 4.5, fall 2026). A finished score comes back as it is."""
    s = _sets(score)
    if not s or _timed_status(status) or (_key(league) in TIMED and str(status or "").strip().lower() != "retired"):  # the clock ended it, not a retirement
        return s
    if not is_retired(score, league, status) and not (len(s) == 1 and max(s[0]) in (6, 7) and _key(league) not in ONE_SET):
        return s
    a, b = s[-1]
    if not _done(a, b):
        s[-1] = (6, b) if b <= 4 else (7, b)
    while len(s) < 3 and sum(x > y for x, y in s) < 2:
        split = len(s) == 2
        s.append((1, 0) if split else (6, 0))
    return s
