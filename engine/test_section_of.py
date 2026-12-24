from engine.build_directory import _section_of


def _person(area, *sides):
    return {"area": area, "matches": [[f"C{i}", "#1 Doubles", s] for i, s in enumerate(sides)]}


def test_nationals_team_names_give_the_section():
    m = {"C0": {"home": "MidAtlantic/Mitrovic/18&Over3.5W", "away": "MoValley/Madden/18&Over3.5W"},
         "C1": {"home": "Texas/Silver/18&Over3.5W", "away": "MidAtlantic/Mitrovic/18&Over3.5W"}}
    assert _section_of(_person("NATIONAL", "home", "away"), m) == "midatlantic"


def test_a_section_championship_is_that_section():
    m = {"C0": {"home": "SD LLW 4.0 CORONADO TC/ WEBSTER", "away": "IE-LL2-Smyth"}}
    assert _section_of(_person("SO. CALIFORNIA", "home"), m) == "socal"


def test_unknown_teams_stay_unplaced():
    m = {"C0": {"home": "Intermountain/Fowkes/18&Over4.0M", "away": "Kuhlmann/Miller The Volley Llamas"}}
    assert _section_of(_person("INTERMOUNTAIN", "home"), m) is None
    assert _section_of(_person("NATIONAL", "away"), m) is None
