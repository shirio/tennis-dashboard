"""NorCal crawl quirks (2026-12-09): mixed flights "40&Over MX6.0", COMBO leagues, area playoffs with level only
in the team codes and lines with a score but no winner."""
from engine.build_site import _division, _level
from engine.crawl_history import _league_kind, level_of


def test_norcal_mixed_flights():
    assert _division("40&Over MX6.0 / SF") == "X" and _division("2026 MIXED 18&Over") == "X"
    assert _level("18&Over MX10.0 / LP") == "10.0" and _level("40&Over MX6.0 / SF") == "6.0"
    assert _division("Men") == "M" and _level("3.0/3.5/4.0") == "3.0/3.5/4.0"


def test_league_words():
    assert _league_kind("2026 COMBO - DAYTIME") == "Combo"
    assert _league_kind("COMBO 40 & OVER - MEMPHIS") == "40+"
    assert _league_kind("2026 TRI LEVEL") == "Tri-Level"


def test_level_from_team_codes():
    m = {"league": "UP", "flight": "", "level": "USTA/NO. CALIFORNIA - NO. CALIFORNIA - 2026 ADULT 40&Over",
         "home": "SAN CARLOS TC/ARGUELLO PK 40AW3.0C", "away": "BAY CLUB REDWOOD SHORES 40AW3.0A"}
    assert level_of(m, {"line": "#1 Doubles"}) == "3.0"
    assert level_of(dict(m, home="CLUB CW6.5A-DT", away=""), {"line": "#1 Doubles"}) == "6.5"


def test_norcal_renamed_team_is_ours():
    """NORCAL/WANG/18&OVER4.5W is San Francisco's own team (Goldman TC), not another section's (Shirin, 2026-12-09)."""
    from engine.build_site import SeasonBuilder, renamed_parts
    sb = SeasonBuilder.__new__(SeasonBuilder)
    sb.state, sb.state_name, sb.section = "SF", "Northern California", "No. California"
    assert renamed_parts("NorCal/Wang/18&Over4.5W")[0] in sb.own_areas()
    assert "Intermountain" not in sb.own_areas() and "Texas" not in sb.own_areas()
    sb.state, sb.state_name, sb.section = "NV", "Nevada", "Intermountain"
    assert {"Nevada", "Intermountain"} <= sb.own_areas()


def test_area_playoff_code():
    """Each NorCal area playoff is its own Districts table, named by its area (Shirin, 2026-12-09)."""
    from engine.build_site import _area_code
    assert _area_code({"name": "2026 ADULT 18&Over Women's 4.5 Area Playoff - SF"}) == "SF"
    assert _area_code({"name": "2024 - Daytime W3.5 Playoff - SA - Daytime"}) == "SA - Daytime"
    assert _area_code({"name": "Women's 4.5"}) == ""
    # pool flights, rounds and the final of one area are one table
    assert _area_code({"name": "2026 ADULT 18&Over Men's 4.0 Area Playoff - SF - Finals"}) == "SF"
    assert _area_code({"name": "2026 MIXED 18&Over 7.0 Area Playoff - DN - Flight 2"}) == "DN"
    assert _area_code({"name": "2026 MIXED 40&Over Area Playoff - 7.0 - MA - MA-2"}) == "MA"
    assert _area_code({"name": "2026 ADULT 40&Over Men 3.5 Area Playoff - DN - DN - 2"}) == "DN"
    assert _area_code({"name": "2026 ADULT 70&Over Men's 7.0 Playoff - Men's 7.0 - DN"}) == "DN"
