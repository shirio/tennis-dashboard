"""Every player in the crawls has a season NTRP for profile match rows (Shirin, 2026-12-24)."""
from engine import build_site as bs


def test_fill_season_levels(monkeypatch):
    monkeypatch.setattr(bs, "SEASON_U", {("a", 2026): "3.5c"})
    monkeypatch.setattr(bs, "ALIAS", {"x:1": "b"})
    monkeypatch.setattr(bs, "year_end_levels", lambda: {})
    bs._fill_season_levels({2026: {"people": {
        "a": {"level": "4.0"}, "x:1": {"level": "3.0"}, "b": {"level": "4.5"}, "c": {"ntrp": "3.0"}, "d": {}}}, 2025: None})
    assert bs.SEASON_U == {("a", 2026): "3.5c", ("b", 2026): "4.5", ("c", 2026): "3.0"}
