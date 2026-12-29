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


def test_matches_show_the_d_all_year(monkeypatch):
    from engine import build_site as bs
    monkeypatch.setattr(bs, "_dq_fixes", lambda: {("a/b==", 2026): "4.0d"})
    p = {"level": "2.5", "ntrp": "2.5", "history_url": "https://x/y.aspx?t=T-0&par1=a%2fb%3d%3d&e=1"}
    assert bs.season_level(p, 2026) == "4.0d"
    assert bs.season_level({"level": "2.5", "ntrp": "2.5", "tl_pid": "a/b=="}, 2026) == "4.0d"
    assert bs.season_level(p, 2025) != "4.0d"
