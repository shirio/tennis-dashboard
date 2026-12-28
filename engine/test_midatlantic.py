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


def test_combo_runs_are_one_league_and_playoffs_are_the_areas_own():
    from engine import midatlantic as MA
    from engine.build_site import _level, _stage
    assert MA.league_kind("2026 RICHMOND COMBO WEEKDAY WOMEN") == "Combo"
    assert MA.league_run("2026 RICHMOND ADULT 18 & OVER WEEKNIGHT MEN") == "Weeknight"
    cf = {"name": "3.5/3.0/2.5 Local Playoff", "level": "USTA/MID ATLANTIC - VIRGINIA - HAMPTON ROADS",
          "from_team": "VIRGINIA|2026 HAMPTON ROADS TRI-LEVEL|HAMPTON ROADS TRI-LEVEL 3.5, 3.0, 2.5 WOMEN|BLESSING"}
    assert _stage(cf) == "Playoffs" and MA.playoff_area(cf) == "Hampton Roads"
    assert _stage({"name": "National Championship Adult 40 & Over 3.0 - 3rd/4th Playoff", "level": "National"}) == "Nationals"
    assert _stage({"name": "Nevada Districts", "level": "USTA/INTERMOUNTAIN - NEVADA"}) == "Districts"
    assert _level("SHENANDOAH TRI-LEVEL SUMMER WEEKEND 3.5, 3,0, 2.5 WOMEN") == "2.5/3.0/3.5"
    assert _level("5.0,4.5,4.0") == "4.0/4.5/5.0"


def test_a_flight_named_by_level_alone_takes_its_championships_age():
    from engine.midatlantic import rename_champ_teams
    champ = "Mid-Atlantic Mixed 40 & Over Section Championship - Mixed 8.0"
    m = lambda name, title: {"kind": "champ", "level": "USTA/MID ATLANTIC", "league": title, "home": name, "away": name,  # noqa: E731
                             "teams": [f"CHAMP|{title}|9/25/2026|{name.upper()}"] * 2}
    crawl = {"matches": {"1": m("NOVA - Reynolds 8.0X", champ), "2": m("HOWARD - Turner 7.0X", "Mixed 7.0")}}
    rename_champ_teams(crawl)
    assert crawl["matches"]["2"]["home"] == "Howard/Turner/Mixed40&Over7.0"


def test_the_sectionals_winner_stays_one_team():
    from engine.midatlantic import _name_winners, _team_key
    assert _team_key("Mid-Atlantic/Berkowitz18&Over2.5W") == ("berkowitz", "18", "2.5", "W")
    assert _team_key("Richmond/Avery/TriLevel4.0/3.5/3.0W") == _team_key("Mid-Atlantic/Avery/TriLevel4.0W")
    m = lambda h, a, lv="USTA/MID ATLANTIC": {"kind": "champ", "level": lv, "home": h, "away": a}  # noqa: E731
    crawl = {"matches": {"1": m("NOVA/McKeel/Mixed40&Over7.0", "Howard/Turner/Mixed40&Over7.0"),
                         "2": m("Frederick/Thongphok/Mixed40&Over7.0", "Mid-Atlantic/McKeel/40&Over7.0XD"),
                         "3": m("Texas/Tran/40&Over7.0XD", "Mid-Atlantic/McKeel/40&Over7.0XD", "National")}}
    assert _name_winners(crawl) == 1
    assert crawl["matches"]["2"]["away"] == "NOVA/McKeel/Mixed40&Over7.0"
    assert crawl["matches"]["3"]["away"].startswith("Mid-Atlantic/")
