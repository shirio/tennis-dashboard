"""A league whose flight letters TennisLink left out is split by who played whom (Shirin, 2026-12-22:
summer women's 3.0 had two flights shown as one)."""
from collections import defaultdict
from itertools import combinations

from engine.build_site import SeasonBuilder

KEY = ("2026 SUMMER", "3.0 WOMEN")


def _split(teams, games):
    sb = SeasonBuilder.__new__(SeasonBuilder)
    sb.matches = {f"m{i}": {"teams": list(g)} for i, g in enumerate(games)}
    sb.team_mids = lambda t: [k for k, m in sb.matches.items() if t in m["teams"]]
    g = {"flights": defaultdict(list, {KEY: list(teams)})}
    return g["flights"], sb.split_pools(g)


def test_two_full_round_robins_become_two_flights():
    fl, pools = _split("ahbgcfde", [*combinations("abcd", 2), *combinations("efgh", 2)])
    assert sorted(map(sorted, fl.values())) == [list("abcd"), list("efgh")]
    assert [(k, n) for k, n in pools.values()] == [(KEY, 1), (KEY, 2)]


def test_teams_that_have_not_all_met_yet_stay_together():
    fl, pools = _split("abcdefgh", [("a", "b"), ("c", "d"), ("e", "f"), ("g", "h"), ("a", "c"), ("e", "g")])
    assert list(fl) == [KEY] and not pools


def test_one_match_between_the_groups_keeps_one_flight():
    fl, pools = _split("abcdefgh", [*combinations("abcd", 2), *combinations("efgh", 2), ("a", "e")])
    assert list(fl) == [KEY] and not pools


def test_small_groups_are_not_flights():
    fl, pools = _split("abcdef", [*combinations("abcd", 2), ("e", "f")])
    assert list(fl) == [KEY] and not pools
