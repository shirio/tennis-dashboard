"""A mid-season disqualification on the ratings chart: 2.5s, 3.0d, 3.0c (Shirin, 2026-12-28)."""
from engine.build_directory import _dq_steps
from engine.player_page import _yr_row


def test_dq_steps():
    s = {"level": 2.5, "rating_type": "S"}
    by_year = {2024: {"level": 3.0, "rating_type": "D"},  # presumed, may be an appeal: no step
               2025: {"level": 3.0, "rating_type": "D", "from": s, "changed": "3/31/2025"},
               2026: {"level": 4.0, "rating_type": "D", "from": s, "changed": "7/2026"},
               2027: {"level": 4.0, "rating_type": "C"}}
    assert _dq_steps(by_year) == {2025: [2.5, "S", 0.25], 2026: [2.5, "S", 0.54]}
    assert _dq_steps({2026: {"level": 3.0, "rating_type": "D", "from": s}}) == {2026: [2.5, "S", 0.5]}


def test_yr_row():
    info = {"ap": {2025: "d"}, "dq": {2026: [2.5, "S", 0.25]}}
    assert _yr_row(info, (2024, 3.0, "C")) == [2024, 3.0, "C"]
    assert _yr_row(info, (2025, 3.0, "A")) == [2025, 3.0, "A", "d"]
    assert _yr_row(info, (2026, 3.0, "D")) == [2026, 3.0, "D", None, [2.5, "S", 0.25]]
