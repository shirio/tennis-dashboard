"""Crawl aliases fold into their real player only on team evidence (engine/crawl_alias.py)."""
from engine import crawl_alias as A

T1 = "CHAMP|League National Mixed 18 8.0|11/6/2026|INTERMOUNTAIN/KNECHT/MIXED18&OVER8.0"
T1_RENAMED = "NEVADA|2026 MIXED|8.0|NV/KNECHT/MIXED18&OVER/8.0"
T2 = "NEVADA|2026 ADULT|3.5 WOMEN|DTC #1"


def _years(people):
    return {2026: {"people": people, "identity_person": {}, "teams": {}}}


def _map(people, gender=None):
    real, A._genders = A._genders, (lambda years: gender or {})
    try:
        return A.alias_map(_years(people))
    finally:
        A._genders = real


def test_shared_team_folds():
    m = _map({"x:a": {"name": "Nicole Reyes", "teams": [T1]},
              "R1": {"name": "Nicole Reyes", "teams": [T1_RENAMED, T2]}})
    assert m == {"x:a": "R1"}


def test_name_only_never_folds():
    assert _map({"x:a": {"name": "Nicole Reyes", "teams": [T1]},
                 "R1": {"name": "Nicole Reyes", "teams": [T2]}}) == {}


def test_two_candidates_on_the_team_stay_unlinked():
    assert _map({"x:a": {"name": "Pat Lee", "teams": [T1]},
                 "R1": {"name": "Pat Lee", "teams": [T1]},
                 "R2": {"name": "Pat Lee", "teams": [T1]}}) == {}


def test_gender_mismatch_stays_unlinked():
    assert _map({"x:a": {"name": "Pat Lee", "teams": [T1]}, "R1": {"name": "Pat Lee", "teams": [T1]}},
                {"x:a": "F", "R1": "M"}) == {}


def test_fold_moves_matches_and_identity():
    crawl = {"people": {"x:a": {"name": "Nicole Reyes", "matches": [["m1", "#1 Doubles", "home"]], "teams": [T1]},
                        "R1": {"name": "Nicole Reyes", "matches": [["m2", "#2 Doubles", "away"]], "teams": [T2]}},
             "identity_person": {"nicole reyes#" + T1: "x:a"}}
    assert A.fold(crawl, {"x:a": "R1"}) == 1
    assert "x:a" not in crawl["people"]
    assert crawl["people"]["R1"]["matches"] == [["m2", "#2 Doubles", "away"], ["m1", "#1 Doubles", "home"]]
    assert crawl["people"]["R1"]["teams"] == [T2, T1]
    assert crawl["identity_person"]["nicole reyes#" + T1] == "R1"


def test_fold_into_a_season_the_real_player_missed():
    crawl = {"people": {"x:a": {"name": "N Reyes", "matches": [["m1", "#1 Doubles", "home"]], "teams": [T1]}},
             "identity_person": {}}
    A.fold(crawl, {"x:a": "R1"}, {"R1": {"name": "Nicole Reyes", "tl_pid": "R1", "area": "NEVADA"}})
    assert crawl["people"]["R1"]["name"] == "Nicole Reyes" and crawl["people"]["R1"]["matches"] == [["m1", "#1 Doubles", "home"]]


def test_roster_only_short_first_name_folds():
    m = _map({"x:a": {"name": "Danielle Ambrosio", "teams": [T2], "matches": []},
              "R1": {"name": "Dani Ambrosio", "teams": [T2], "matches": [["m1", "#1 Doubles", "home"]]}})
    assert m == {"x:a": "R1"}


def test_nickname_needs_the_same_team():
    assert _map({"x:a": {"name": "Danielle Ambrosio", "teams": [T2], "matches": []},
                 "R1": {"name": "Dani Ambrosio", "teams": [T1], "matches": []}}) == {}


def test_nickname_skips_someone_who_played():
    assert _map({"x:a": {"name": "Danielle Ambrosio", "teams": [T2], "matches": [["m9", "#1 Singles", "home"]]},
                 "R1": {"name": "Dani Ambrosio", "teams": [T2], "matches": []}}) == {}


def test_known_nickname_folds_and_two_candidates_do_not():
    assert _map({"x:a": {"name": "Elizabeth Moore", "teams": [T2]}, "R1": {"name": "Liz Moore", "teams": [T2]}}) == {"x:a": "R1"}
    assert _map({"x:a": {"name": "Kim Moore", "teams": [T2]}, "R1": {"name": "Kimberly Moore", "teams": [T2]},
                 "R2": {"name": "Kimber Moore", "teams": [T2]}}) == {}


URL = "https://tennislink.usta.com/leagues/Main/StatsAndStandings.aspx?t=T-0&par1=R1%3d&e=1"
OC = "SO.CALIFORNIA|2026 OC 55 & OVER MIXED DOUBLES|OC WE 7.0|OC NBTC - EDDIE"


def _own_page_map(people, by_url):
    years = _years(people)
    years[2026]["player_teams_by_url"] = by_url
    real, A._genders = A._genders, (lambda years: {})
    try:
        return A.alias_map(years)
    finally:
        A._genders = real


def test_own_page_lists_an_out_of_state_team():
    """John Shook of Las Vegas on three Orange County teams (Shirin, 2026-12-29)."""
    people = {"x:a": {"name": "John Shook", "teams": [OC]}, "R1=": {"name": "John Shook", "teams": [T2]}}
    assert _own_page_map(people, {URL: [T2, OC]}) == {"x:a": "R1="}
    assert _own_page_map(people, {URL: [T2]}) == {}


def test_team_on_two_namesakes_pages_stays_unlinked():
    people = {"x:a": {"name": "John Shook", "teams": [OC]}, "R1=": {"name": "John Shook", "teams": []},
              "R2=": {"name": "John Shook", "teams": []}}
    assert _own_page_map(people, {URL: [OC], URL.replace("R1", "R2"): [OC]}) == {}


def test_own_page_teams_carry_to_their_playoffs():
    club, playoff = "UTAH|2026 ADULT|3.5M|UT/LEE/18&OVER3.5M", "CHAMP|18 & Over|9/6/2026|UTAH/LEE/18&OVER3.5M"
    people = {"x:p": {"name": "Pat Lee", "teams": [playoff]}, "R1=": {"name": "Pat Lee", "teams": [T2]}}
    assert _own_page_map(people, {URL: [T2, club]}) == {"x:p": "R1="}
