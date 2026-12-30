"""Past directory years come from TennisLink rosters; a mid-year move up is a D."""
import json

from engine import build_directory as BD


def _crawl():
    url = "https://tennislink.usta.com/x?par1=AbC%2fd%3d%3d&e=1"
    return {
        "people": {"p": {"name": "Courtney Long", "area": "NV", "history_url": url,
                         "teams": ["NV|SPRING|2.5|RR", "NV|FALL|3.0|RR", "CHAMP|x"]}},
        "teams": {"NV|SPRING|2.5|RR": {"roster": [{"name": "Courtney Long", "ntrp": "2.5"}]},
                  "NV|FALL|3.0|RR": {"roster": [{"name": "Courtney Long", "ntrp": "3"}]}},
        "matches": {"a": {"date": "1/10/2024", "teams": ["NV|SPRING|2.5|RR"]},
                    "b": {"date": "9/21/2024", "teams": ["NV|FALL|3.0|RR"]}},
    }


def test_latest_roster_level_and_d(monkeypatch):
    import engine.crawl_events as C
    monkeypatch.setattr(C, "load_crawl", lambda year: _crawl())
    BD._TL_YEAR.clear()
    out = BD._tl_year_levels(2024)
    assert out["AbC/d=="] == {"level": 3.0, "rating_type": "D"}
    BD._TL_YEAR.clear()


def test_other_states_get_roster_levels(monkeypatch):
    """Utah (any region) rosters fill levels the same way as Nevada's (2026-12-09)."""
    import engine.crawl_events as C
    c = _crawl()
    c["people"]["p"]["area"] = "UT"
    c = json.loads(json.dumps(c).replace("NV|", "UT|"))
    monkeypatch.setattr(C, "load_crawl", lambda year: c)
    BD._TL_YEAR.clear()
    assert BD._tl_year_levels(2024)["AbC/d=="] == {"level": 3.0, "rating_type": "D"}
    BD._TL_YEAR.clear()


def test_a_rise_at_year_end_or_from_a_joined_record_is_no_d(monkeypatch):
    """Sheri Feast: 3.5 on a Reno roster in September 2024, 4.0 for 2025 (Shirin, 2026-12-29: John Shook's join)."""
    import engine.crawl_events as C
    c = _crawl()
    c["matches"]["a"]["date"] = "9/10/2023"
    monkeypatch.setattr(C, "load_crawl", lambda year: c)
    BD._TL_YEAR.clear()
    assert BD._tl_year_levels(2024)["AbC/d=="] == {"level": 3.0}
    c["matches"]["a"]["date"] = "1/10/2024"
    c["people"]["p"]["folded"] = ["x:a"]
    monkeypatch.setattr(BD, "_dq_marked", lambda year: frozenset())
    BD._TL_YEAR.clear()
    assert BD._tl_year_levels(2024)["AbC/d=="] == {"level": 3.0}
    BD._TL_YEAR.clear()


def test_home_rosters_beat_other_districts(monkeypatch):
    import engine.crawl_events as C
    c = _crawl()
    monkeypatch.setattr(C, "load_crawl", lambda year: c)
    c["people"]["p"]["area"] = "NV"
    c["teams"]["UT|FALL|3.5|X"] = {"roster": [{"name": "Courtney Long", "ntrp": "3.5"}]}
    c["matches"]["c"] = {"date": "10/1/2024", "teams": ["UT|FALL|3.5|X"]}
    c["people"]["p"]["teams"].append("UT|FALL|3.5|X")
    BD._TL_YEAR.clear()
    assert BD._tl_year_levels(2024)["AbC/d=="]["level"] == 3.0
    c["people"]["p"]["teams"] = ["UT|FALL|3.5|X"]
    BD._TL_YEAR.clear()
    assert BD._tl_year_levels(2024)["AbC/d=="] == {"level": 3.5, "away": True}
    BD._TL_YEAR.clear()
