"""A team TennisLink left without a flight joins the flight it played most (Shirin, 2026-12-02)."""
from collections import defaultdict

from engine.build_site import SeasonBuilder


def _sb(matches):
    sb = object.__new__(SeasonBuilder)
    sb.matches = {m: {"teams": t} for m, t in matches.items()}
    by = defaultdict(list)
    for m, t in matches.items():
        for x in t:
            by[x].append(m)
    sb.team_mids = lambda tid: by.get(tid, [])
    return sb


def _g(flights, nosub):
    return {"flights": defaultdict(list, flights), "nosub": set(nosub)}


def test_stray_joins_flight_it_played():
    lg = "LEAGUE W 3.0"
    a, b, x = (lg, "A"), (lg, "B"), (lg, lg)
    g = _g({a: ["a1", "a2"], b: ["b1", "b2"], x: ["s"]}, [x])
    sb = _sb({"m1": ["s", "a1"], "m2": ["a2", "s"], "m3": ["s", "b1"], "m4": ["a1", "a2"]})
    sb.fold_strays(g)
    assert x not in g["flights"]
    assert "s" in g["flights"][a]


def test_stray_with_no_flight_opponents_goes_to_main_flight():
    lg = "LEAGUE W 3.0"
    a, b, x = (lg, "A"), (lg, "B"), (lg, lg)
    g = _g({a: ["a1", "a2", "a3"], b: ["b1"], x: ["s"]}, [x])
    sb = _sb({"m1": ["a1", "a2"]})
    sb.fold_strays(g)
    assert x not in g["flights"]
    assert "s" in g["flights"][a]


def test_league_without_subflights_is_untouched():
    lg = "LEAGUE W 3.0"
    x = (lg, lg)
    g = _g({x: ["t1", "t2"]}, [x])
    sb = _sb({"m1": ["t1", "t2"]})
    sb.fold_strays(g)
    assert g["flights"][x] == ["t1", "t2"]


def test_unflighted_teams_that_play_each_other_stay():
    lg, other = "LEAGUE W 3.0", "OTHER LEAGUE"
    a, x = (lg, "A"), (other, other)
    g = _g({a: ["a1", "a2"], x: ["o1", "o2"]}, [x])
    sb = _sb({"m1": ["o1", "o2"], "m2": ["o2", "o1"], "m3": ["a1", "a2"]})
    sb.fold_strays(g)
    assert g["flights"][x] == ["o1", "o2"]
