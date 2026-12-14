"""Retired lines: a partial score where the losing side stopped (Shirin, 2026-12-14).

TennisLink keeps the score winner first and only prints "Retired" beside the winner, so "2-3" with a home win
means the away side led 3-2 and retired. A line counts as retired when the winner was behind or level when play
stopped, or when the last set never finished, except in leagues that play timed matches (Winter leagues, socials),
where an unfinished set with the winner ahead is just the clock.
"""
import re
from collections import Counter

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
    n, cut = Counter(), Counter()
    for c in crawls:
        for m in ((c or {}).get("matches") or {}).values():
            k = _key(m.get("league"))
            for ln in m.get("lines") or []:
                s = _sets(ln.get("score"))
                if not s:
                    continue
                n[k] += 1
                a = sum(x > y for x, y in s)
                b = sum(y > x for x, y in s)
                if not _done(*s[-1]) and a > b:
                    cut[k] += 1
    TIMED.clear()
    TIMED.update(k for k in n if n[k] >= 20 and cut[k] / n[k] > 0.10)


def is_retired(score, league=""):
    s = _sets(score)
    if not s:
        return False
    a = sum(x > y for x, y in s)
    b = sum(y > x for x, y in s)
    if a <= b:  # the winner trailed or was level: only a retirement explains the result
        return True
    if not _done(*s[-1]):
        return _key(league) not in TIMED
    return False
