"""Sectionals ranking: the renamed winner is 1st and the final's loser 2nd, even when pooled records say
otherwise (Shirin 2026-12-11: NorCal/Wang beat Walnut Creek 4-1 in the final but was listed 2nd)."""
from engine.build_site import sectional_order, tally


def _m(date, home, away, hw, aw):
    lines = [{"winner": "home", "score": "6-1 6-1"}] * hw + [{"winner": "away", "score": "1-6 1-6"}] * aw
    return {"date": date, "home": home, "away": away, "lines": lines}


KEY = lambda m, i: m["home" if i == 0 else "away"]  # noqa: E731


def test_final_winner_first():
    wc, wang, bro, mv = "WALNUT CREEK 18AW4.5B", "NorCal/Wang/18&Over4.5W", "BROADSTONE 18AW4.5A", "MOUNTAIN VIEW 18AW4.5A"
    ms = [_m("8/14/2026", wc, "X1", 5, 0), _m("8/14/2026", wc, "X2", 5, 0), _m("8/15/2026", wc, "X3", 5, 0),
          _m("8/14/2026", wang, "X4", 3, 2), _m("8/15/2026", wang, mv, 3, 2), _m("8/14/2026", mv, "X5", 5, 0),
          _m("8/16/2026", wc, bro, 4, 1), _m("8/16/2026", wc, wang, 1, 4)]
    st = tally(ms, KEY)
    assert sectional_order(ms, st, KEY)[:2] == [wang, wc]


def test_no_renamed_team_keeps_pooled_order():
    ms = [_m("8/14/2026", "A", "B", 5, 0), _m("8/15/2026", "B", "C", 5, 0)]
    st = tally(ms, KEY)
    assert sectional_order(ms, st, KEY)[0] == "A"


def test_round_robin_champion_only_moves_itself():
    # Intermountain: renamed winner first; no final, so the rest keep their pooled order
    ms = [_m("8/14/2026", "Idaho/M", "Utah/P", 4, 1), _m("8/15/2026", "Intermountain/G", "Utah/P", 3, 2),
          _m("8/15/2026", "Idaho/M", "Intermountain/G", 3, 2)]
    st = tally(ms, KEY)
    assert sectional_order(ms, st, KEY) == ["Intermountain/G", "Idaho/M", "Utah/P"]
