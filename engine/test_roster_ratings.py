"""Roster singles ratings and past-year lines (Shirin's BC2, 2026-12-24)."""
from engine import build_site as bs


def _data(**team):
    t = {"lid": "l", "ro": [[0, "3.5", 3.2], [1, "3.5", 3.1], ["~X", "3.5", None]], **team}
    return {"P": [["a"], ["b"]], "leagues": {"l": {"div": "W", "status": "complete"}}, "teams": {"t": t}, "matches": {}}


def test_unplayed_team_gets_past_year(monkeypatch):
    monkeypatch.setattr(bs, "ASOF_S", {"a": [((2026, 1, 1), 3.33)]})
    t0 = bs._date.today()
    day = (t0.year, t0.month, t0.day)
    D = _data()
    bs.roster_ratings(D, {}, {"a": ([day] * 11, [day]), "b": ([day] * 2, [day] * 5)}, {"a": {"ssq": 3.4}})
    assert D["teams"]["t"]["yr"] == [[11, 1], [2, 5], [0, 0]]
    assert D["teams"]["t"]["sr"] == [[3.4, 3.4, 1], 0, 0]


def test_finished_team_uses_its_last_match(monkeypatch):
    monkeypatch.setattr(bs, "ASOF_S", {"a": [((2026, 4, 1), 3.1), ((2026, 9, 1), 3.5)]})
    D = _data()
    D["matches"] = {"m": {"h": "t", "a": "u", "r": [1, 0]}}
    lines = {"a": ([(2025, 1, 1), (2026, 2, 1), (2026, 3, 1), (2026, 4, 1), (2026, 9, 1)], [(2026, 3, 2)])}
    bs.roster_ratings(D, {"m": (2026, 6, 1)}, lines, {"a": {"ssq": 3.5}})
    assert "yr" not in D["teams"]["t"]
    assert D["teams"]["t"]["sr"] == [[3.1, 3.5, 0], 0, 0]


def test_mixed_team_is_left_alone():
    D = _data()
    D["leagues"]["l"]["div"] = "X"
    bs.roster_ratings(D, {}, {}, {})
    assert "yr" not in D["teams"]["t"] and "sr" not in D["teams"]["t"]
