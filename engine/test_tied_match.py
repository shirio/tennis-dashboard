"""Tied team matches (2-2): fewest sets lost, fewest games lost, then No. 1 doubles (Shirin 2026-12-21), and how
TennisLink's printed results and standings treat NorCal 40+, D.C. and awarded matches (2026-12-29).
Sources: USTA Intermountain 40 & Over FAQ 2026-27, USTA Nevada 2026 regulations, USTA Regs 2.01C(4) and 2.03N."""
from engine.build_site import match_result, order, points_ranked, tally, tie_totals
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


def test_no1_doubles_decides_in_every_local_league():
    """TennisLink's printed results, 2026: e.g. Montgomery 18+ L1012003592 and Utah L1012155867, level on sets and games."""
    assert match_result(_m(*DEAD, district="UTAH", league="2026 FALL OUTDOOR LEAGUE"))[2] == "h"
    assert match_result(_m(*DEAD, district="MARYLAND - MONTGOMERY", section="USTA/MID ATLANTIC"))[2] == "h"
    assert match_result(_m(*DEAD, kind="champ", district="", section="", level="USTA/INTERMOUNTAIN"))[2] == "h"
    assert match_result(_m(*DEAD, kind="champ", district="", section="", level="National"))[2] is None


NC = {"district": "NO. CALIFORNIA", "section": "USTA/NO. CALIFORNIA"}


def test_norcal_40_counts_no1_doubles_twice():
    assert match_result(_m(*DEAD, **NC, league="2026 ADULT 40&Over")) == (3, 2, "h")
    assert match_result(_m(*DEAD, **NC, league="2026 ADULT 40&Over - Reno")) == (3, 2, "h")
    assert match_result(_m(*DEAD[:3], **NC, league="2026 ADULT 40&Over - Daytime")) == (2, 1, "h")


def test_a_set_the_clock_stopped_level_is_nobodys():
    """L1011627179: TennisLink gave the 2-2 match to the visitors, on games."""
    m = _m(("away", "6-3 4-4"), ("home", "7-6 2-6 1-0"), ("away", "6-4 6-3"), ("home", "6-4 6-2"),
           district="MARYLAND - MONTGOMERY", section="USTA/MID ATLANTIC")
    m["lines"][0]["status"] = "Timed Match"
    assert tie_totals(m)[:2] == [4, 4] and match_result(m) == (2, 2, "a")


def test_awarded_match_counts_every_line_for_one_side():
    m = _m(*DEAD, awarded="away")
    assert match_result(m) == (0, 4, "a") and tie_totals(m) == [0, 8, 0, 48]


def test_points_flights_rank_by_points_then_sets_lost():
    """D.C. ranks by lines won, not team wins; NorCal never looks at head-to-head."""
    W, L = ("home", "6-0 6-0"), ("away", "6-0 6-0")
    def g(h, a, *lines, **kw):
        return {**_m(*lines, **kw), "teams": [h, a]}
    side = lambda m, i: m["teams"][i]  # noqa: E731
    for kw, first in (({"district": "WASHINGTON D.C.", "section": "USTA/MID ATLANTIC"}, "B"), ({"district": "UTAH"}, "A")):
        ms = [g("A", "B", W, W, W, L, L), g("A", "C", W, W, L), g("B", "C", W, W, W, W)]
        ms = [{**m, **kw} for m in ms]
        ms[0]["lines"] = [{"line": f"#{i} Doubles", "winner": w, "score": s} for i, (w, s) in enumerate((W, W, W, L, L), 1)]
        assert points_ranked(ms) == (first == "B")
        assert order(tally(ms, side), ["A", "B", "C"], ms, side)[0] == first
    # A beat B, level on wins and lines, but lost more sets: first by head-to-head, second in NorCal
    T = ("home", "6-4 4-6 1-0")
    for d, first in (("UTAH", "A"), ("NO. CALIFORNIA", "B")):
        ms = [{**g(*x), "district": d} for x in (("A", "B", T, T, T, L), ("A", "D", W, L, L), ("B", "D", W, W, L, W))]
        assert order(tally(ms, side), ["A", "B", "D"], ms, side)[0] == first


def test_line_defaulted_by_both_costs_both():
    m = {**_m(("home", "6-4 6-4"), ("", ""), ("away", "6-4 6-4")), "teams": ["A", "B"]}
    assert tally([m], lambda m, i: m["teams"][i])["A"] == [0, 0, 1, 2, 2, 4]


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
