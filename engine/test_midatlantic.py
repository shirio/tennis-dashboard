"""Mid-Atlantic league names, championship team names and regional championships (engine/midatlantic.py)."""
from engine import midatlantic as ma
from engine.build_site import _division, _league_tag, _level, _sig, _stage


def test_leagues_other_sections_do_not_have():
    assert _league_tag("2026 NOVA Adult 18 & Over") == "18+"
    assert _league_tag("2026 NOVA Mixed 40 & Over") == "40+"
    assert _league_tag("2026 Washington D.C. Singles") == "Singles"
    assert _league_tag("2026 Montgomery Doubles Winter Women") == "Doubles"
    assert _league_tag("2026 NOVA Doubles 40 & Over Winter") == "40+ Doubles"
    assert _league_tag("2026 NOVA Doubles Fall Weekday Women") == "Weekday Doubles"
    assert _league_tag("2026 NOVA Adult 18 & Over Weekday") == "Weekday"
    assert _league_tag("2026 Prince Georges Adult 18-39") == "18-39"
    assert _league_tag("2026 Loudoun Combo Mixed") == "Combo"


def test_other_sections_keep_their_names():
    assert _league_tag("2026 CTA ADULT 18-39 - DEN") == "18+"
    assert _league_tag("2026 FLEX FALL SINGLES LEAGUE") == "Flex"
    assert ma.league_kind("2026 SoCal Doubles 18 & Over - Ventura") == ""


def test_tri_level_commas_read_lowest_first():
    assert _level("Montgomery Tri-Level 5.0, 4.5, 4.0 Women") == "4.0/4.5/5.0"


def _crawl(champ, home, away):
    tid = f"CHAMP|{champ}|7/17/2026|"
    return {"matches": {"C1": {"kind": "champ", "level": "USTA/MID ATLANTIC", "league": "3.5 Women", "home": home,
                               "away": away, "teams": [tid + home.upper(), tid + away.upper()]}},
            "teams": {tid + home.upper(): {"kind": "champ", "name": home}}}


def test_championship_teams_read_like_other_sections():
    c = _crawl("Mid-Atlantic VA/WV Adult 40 & Over Regional Championship - 3.5 Women", "NOVA - Frazier 3.5W",
               "Mid-Atlantic/Wolf/40&Over3.5W")
    assert ma.rename_champ_teams(c) == 2
    m = c["matches"]["C1"]
    assert (m["home"], m["away"]) == ("NOVA/Frazier/40&Over3.5W", "Mid-Atlantic/Wolf/40&Over3.5W")
    assert next(iter(c["teams"].values()))["name"] == "NOVA/Frazier/40&Over3.5W"
    c = _crawl("Mid-Atlantic Adult 65/ Mixed 55 Section Championship - Mixed 8.0", "PRINCE GEORGES - Lee 8.0X", "x")
    ma.rename_champ_teams(c)
    assert c["matches"]["C1"]["home"] == "Prince George's/Lee/Mixed55&Over8.0"
    assert _sig(c["matches"]["C1"]["home"])[3] == "X"


def test_regionals_are_a_stage_of_their_own():
    reg = "Mid-Atlantic MD/DC Adult 18 & Over (.5) Regional Championship - 3.5 Women"
    assert _stage({"name": reg, "level": "USTA/MID ATLANTIC"}) == "Regionals"
    assert _stage({"name": "Mid-Atlantic Adult 18 & Over Section Championship - 3.5 Women", "level": "USTA/MID ATLANTIC"}) == "Sectionals"
