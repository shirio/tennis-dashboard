"""Tied team matches (2-2): fewest sets lost, fewest games lost, then No. 1 doubles in Nevada (Shirin 2026-12-21).
Sources: USTA Intermountain 40 & Over FAQ 2026-27, USTA Nevada 2026 regulations, USTA Regs 2.01C(4) and 2.03N."""
from engine.build_site import match_result, tie_totals
from engine.retire import completed


def _m(*lines, **kw):
    names = ["#1 Singles", "#1 Doubles", "#2 Doubles", "#3 Doubles"]
    return {"district": "NEVADA", "section": "USTA/INTERMOUNTAIN", "league": "2026 NTA ADULT FALL LEAGUE", **kw,
            "lines": [{"line": n, "winner": w, "score": s} for n, (w, s) in zip(names, lines)]}


# Southern Highlands v DTC #1, 10/10/2026: level on sets and games, Southern Highlands won No. 1 doubles
DEAD = [("away", "1-6 6-1 1-0"), ("home", "6-4 4-6 1-0"), ("home", "6-3 6-4"), ("away", "6-3 6-4")]


def test_no1_doubles_decides_in_nevada():
    assert tie_totals(_m(*DEAD)) == [5, 5, 37, 37]
    assert match_result(_m(*DEAD)) == (2, 2, "h")


def test_no1_doubles_only_where_the_rules_say_so():
    assert match_result(_m(*DEAD, district="UTAH", league="2026 FALL OUTDOOR LEAGUE"))[2] is None
    assert match_result(_m(*DEAD, district="UTAH", league="2026 USTA ADULT 40 & OVER"))[2] == "h"
    assert match_result(_m(*DEAD, district="NO. CALIFORNIA", section="USTA/NO. CALIFORNIA",
                           league="2026 ADULT 40 & OVER"))[2] is None
    assert match_result(_m(*DEAD, kind="champ", district="", section="", level="USTA/INTERMOUNTAIN"))[2] == "h"
    assert match_result(_m(*DEAD, kind="champ", district="", section="", level="National"))[2] is None


def test_sets_come_before_games():
    m = _m(("home", "6-4 6-4"), ("home", "7-6 7-6"), ("away", "6-0 6-0"), ("away", "3-6 6-0 1-0"))
    assert match_result(m)[2] == "h"
    assert tie_totals(m)[2] < tie_totals(m)[3]


def test_match_tiebreak_counts_as_one_game():
    m = _m(("home", "6-4 6-4"), ("home", "6-4 4-6 1-0"), ("away", "6-4 6-4"), ("away", "6-4 4-6 1-0"))
    assert tie_totals(m) == [5, 5, 41, 41]


def test_retired_line_is_completed_for_the_winner():
    assert completed("6-3 3-0") == [(6, 3), (6, 0)]
    assert completed("2-6 1-3") == [(2, 6), (6, 3), (1, 0)]
    assert completed("2-3") == [(6, 3), (6, 0)]
    assert completed("4-5") == [(7, 5), (6, 0)]
    assert completed("7-6 6-7") == [(7, 6), (6, 7), (1, 0)]
    assert completed("6-2") == [(6, 2), (6, 0)]  # stopped after one set
    assert completed("6-4 7-5") == [(6, 4), (7, 5)]
