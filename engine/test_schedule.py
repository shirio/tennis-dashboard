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


def test_events_take_genders_from_state_leagues():
    from engine.schedule import check_events, compact_events
    ev = {"year": 2027, "events": [
        {"kind": "nationals", "tag": "18+", "levels": ["3.0", "5.0"], "start": "2027-10-22", "end": "2027-10-24", "where": "Mobile, AL"},
        {"kind": "sectionals", "tag": "55+", "div": "X", "levels": ["6.0"], "start": "2027-01-07", "end": "2027-01-08",
         "deadline": "2026-12-18", "season": "fall"}]}
    assert check_events(ev) == []
    out = compact_events(ev, GOOD["leagues"])
    assert out[0]["flights"] == [{"div": "W", "level": "3.0"}, {"div": "W", "level": "5.0"}, {"div": "M", "level": "5.0"}] \
        and out[0]["season"] == "summer" and out[0]["where"] == "Mobile, AL"
    assert out[1]["flights"] == [{"div": "X", "level": "6.0"}] and out[1]["deadline"] == "12/18/2026"
    assert check_events({"events": [{"kind": "worlds", "tag": "18+", "levels": ["3.0"], "start": "x", "end": "2027-01-01"}]})


def test_section_events_only_reach_their_section():
    from engine.schedule import compact_events
    ev = {"events": [{"kind": "sectionals", "tag": "55+", "div": "X", "levels": ["6.0"], "start": "2027-01-07",
                      "end": "2027-01-08", "section": "Intermountain"}]}
    assert compact_events(ev, GOOD["leagues"]) and compact_events(ev, GOOD["leagues"], "NorCal") == []


def test_playoff_place_passes_through():
    doc = dict(GOOD, leagues=[dict(GOOD["leagues"][0], playoffs=[
        {"kind": "districts", "start": "2027-09-10", "end": "2027-09-12", "where": "Las Vegas"}])])
    assert compact(doc)["leagues"][0]["po"] == [{"kind": "districts", "start": "9/10/2027", "end": "9/12/2027", "where": "Las Vegas"}]


def test_last_years_sectionals_go_out_beside_this_year(tmp_path):
    import json
    from engine.schedule import write_all
    src = tmp_path / "src"
    src.mkdir()
    ev = [{"kind": "sectionals", "tag": "18+", "levels": ["3.0"], "start": "2026-08-07", "end": "2026-08-09",
           "where": "Salt Lake City, UT", "section": "Intermountain"},
          {"kind": "nationals", "tag": "18+", "levels": ["3.0"], "start": "2026-10-09", "end": "2026-10-11"}]
    (src / "events-2026.json").write_text(json.dumps({"year": 2026, "events": ev}))
    (src / "nv-2027.json").write_text(json.dumps(GOOD))
    (src / "sf-2027.json").write_text(json.dumps(dict(GOOD, state="SF")))
    write_all(src, tmp_path / "out")
    nv = (tmp_path / "out/nv/schedule.js").read_text()
    y = json.loads(nv[nv.index("(") + 1:nv.rindex(")")])["years"]["2027"]
    assert [(e["kind"], e["start"], e["where"]) for e in y["last"]] == [("sectionals", "8/7/2026", "Salt Lake City, UT")]
    assert "events" not in y and '"last"' not in (tmp_path / "out/sf/schedule.js").read_text()
