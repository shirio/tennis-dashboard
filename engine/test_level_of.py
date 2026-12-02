from engine.crawl_history import level_of


def test_mens_flight_level():
    assert level_of({"flight": "4.0M", "league": "2026 USTA Adult 18 & Over"}, {}) == "4.0"
    assert level_of({"flight": "4.5M Saturday", "league": "2026 Winter League-Saturday"}, {}) == "4.5"


def test_local_playoff_level_from_flight_path():
    m = {"kind": "champ", "league": "Flight D", "flight": "",
         "level": "USTA/INTERMOUNTAIN - UTAH - UT-SALT LAKE CITY - 2026 USTA Adult 18 & Over - 2.5W AM"}
    assert level_of(m, {}) == "2.5"


def test_no_level():
    assert level_of({"league": "Summer Coed Social League", "flight": "Discovery"}, {}) == ""
