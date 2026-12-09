"""engine/schedule.py: source checks and the browser shape."""
from engine.schedule import check, compact

GOOD = {"state": "NV", "year": 2027, "leagues": [
    {"season": "summer", "tag": "18+", "numbers": "2027-06-04", "deadline": "2027-06-18", "start": "2027-07-05", "start_week": True,
     "end": "2027-08-27", "flights": [{"div": "W", "level": "3.0", "day": "Mon", "time": "6 PM"}]},
    {"season": "fall", "tag": "Tri-Level", "div": "X", "deadline": "2027-09-23", "start": "2027-10-03",
     "flights": [{"level": "6.0/7.0/8.0", "day": "Sun"}]}]}


def test_good_file_passes():
    assert check(GOOD) == []


def test_compact_dates_and_league_div():
    c = compact(GOOD)["leagues"]
    assert c[0]["deadline"] == "6/18/2027" and c[0]["wk"] == 1 and c[0]["flights"][0]["time"] == "6 PM"
    assert c[1]["flights"][0]["div"] == "X" and "end" not in c[1]


def test_bad_rows_are_caught():
    bad = {"leagues": [{"season": "autumn", "tag": "NTA Adult", "deadline": "2027-08-01", "start": "2027-07-01",
                        "flights": [{"level": "3.0", "day": "Monday"}]}]}
    errs = " | ".join(check(bad))
    for frag in ("season", "NTA", "deadline after start", "needs div", "day"):
        assert frag in errs, frag


def test_estimated_flag():
    assert compact(dict(GOOD, estimated=True)).get("est") == 1 and "est" not in compact(GOOD)


def test_area_passes_through():
    doc = dict(GOOD, leagues=[dict(GOOD["leagues"][0], area="Mountains")])
    assert compact(doc)["leagues"][0]["area"] == "Mountains"
