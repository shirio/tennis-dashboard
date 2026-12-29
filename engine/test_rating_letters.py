"""A rating letter shows only for the seasons its date covers, on match rows and the ratings chart alike
(Shirin, 2026-12-28: Amy Pan's 2024 rows said 4.0c, but the C is dated 12/31/2025)."""
from engine import build_directory as bd, build_site as bs


def _rated(monkeypatch, *rows):
    monkeypatch.setattr(bs, "year_end_levels", lambda: {})
    monkeypatch.setattr(bs, "PAGE_YEARS", {})
    monkeypatch.setattr(bs, "_RATED", {"p": {(bs._rated_season(dt), dt, t) for dt, t in rows}})
    monkeypatch.setattr(bs, "_LEVEL_DATE", {("p", t): dt for dt, t in rows})


def test_letter_starts_with_its_date(monkeypatch):
    _rated(monkeypatch, ((2025, 12, 31), "4.0c"))
    p = {"tl_pid": "p", "level": "4.0 C", "ntrp": "4"}
    assert [bs.season_level(p, y) for y in (2024, 2025, 2026)] == ["4.0", "4.0", "4.0c"]


def test_older_rating_covers_later_seasons(monkeypatch):
    _rated(monkeypatch, ((2023, 12, 31), "3.5c"), ((2025, 12, 31), "4.0c"))
    p = {"tl_pid": "p", "level": "4.0 C", "ntrp": "3.5"}
    assert bs.season_level(p, 2024) == "3.5c"
    assert bs.season_level(dict(p, ntrp="4"), 2025) == "4.0"


def test_rows_follow_the_chart(monkeypatch):
    _rated(monkeypatch, ((2025, 12, 31), "4.0c"))
    bs.PAGE_YEARS["p"] = {2025: "4.0s"}
    assert bs.season_level({"tl_pid": "p", "level": "4.0 C", "ntrp": "4"}, 2025) == "4.0s"


def test_chart_takes_a_dated_letter(monkeypatch):
    _rated(monkeypatch, ((2025, 12, 31), "4.0c"), ((2026, 12, 31), "4.0a"))
    by_year = {2025: {"level": 4.0}, 2026: {"level": 4.0}, 2027: {"level": 4.0, "rating_type": "S"}, 2024: {}}
    bd._fill_letters(by_year, "p")
    assert [by_year[y].get("rating_type") for y in (2024, 2025, 2026, 2027)] == [None, None, "C", "S"]
