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
