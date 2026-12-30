"""A scorecard read without its team names gets them from the two team pages that list it (crawl_events.fill_blank_teams)."""
from engine.crawl_events import fill_blank_teams

F = "NEVADA|2025 MIXED|6.0|"


def crawl(**kw):
    m = {"tl_id": "1", "kind": "league", "home": "", "away": "", "teams": [F, F],
         "lines": [{"line": "#1 Doubles", "players_home": ["Ann A", "Bob B"], "players_away": ["Cy C", "Di D"]}]}
    m.update(kw)
    team = lambda n, *ps: {"name": n, "match_ids": ["1"], "roster": [{"name": p} for p in ps]}  # noqa: E731
    return {"matches": {"L1": m}, "people": {"x:1": {"name": "Di D", "teams": [F], "matches": [["L1", "#1 Doubles", "away"]]}},
            "teams": {F + "TPC": team("TPC", "Cy C", "Di D", "Bob B"), F + "DTC #3": team("DTC #3", "Ann A", "Bob B")}}


def test_filled_from_team_pages_and_rosters():
    c = crawl()
    assert fill_blank_teams(c) == 1
    m = c["matches"]["L1"]
    assert (m["home"], m["away"], m["teams"]) == ("DTC #3", "TPC", [F + "DTC #3", F + "TPC"])
    assert c["people"]["x:1"]["teams"] == [F + "TPC"]


def test_left_alone_without_proof():
    c = crawl()
    c["teams"][F + "TPC"]["match_ids"] = []          # only one team lists it
    assert fill_blank_teams(c) == 0
    c = crawl()
    c["teams"][F + "TPC"]["roster"].pop(0)           # someone isn't on the roster
    assert fill_blank_teams(c) == 0 and c["matches"]["L1"]["home"] == ""
    c = crawl(home="DTC #3", away="TPC")             # already has names
    assert fill_blank_teams(c) == 0
