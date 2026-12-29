"""scrapers/tl_dq_sweep.py: reading the Player Roster page and a scorecard's own totals."""
import scrapers.tl_dq_sweep as S


def test_roster_marker():
    names, dq = S.roster_names(["Erik Stang", "Sheel Galliara(DQ)", "Ann Lee - (DQ)*"])
    assert names == ["Erik Stang", "Sheel Galliara", "Ann Lee"]
    assert dq == ["Sheel Galliara", "Ann Lee"]


def test_covered_teams():
    teams = {"A": ["Ann Lee", "Bo Ray"], "B": ["Cy Fox", "Di Orr"], "C": []}
    assert S.covered(teams, ["ann lee", "Bo Ray", "Cy Fox"]) == ["A"]


def test_totals_ignore_the_star():
    t = "TOTAL TEAM SCORE:\nOAKS (Home Team) 2 WINS\nDTC #2 (Visiting Team) 1 WIN\n*GAME WINNING %:\n" \
        "OAKS (Home Team) 68.52%\nDTC #2 (Visiting Team) 31.48%"
    assert S.totals(t) == ([2, 1], [68.52, 31.48])
    assert S.totals("nothing") == ([], [])


HEAD = ["Team Name", "Wins*", "Matches Played", "Games Won", "Points*", "Losses", "Indiv. Wins", "Indiv. Losses"]


def _crawl(marks=None):
    ln = lambda n, h, a, w: {"line": f"#{n} Doubles", "players_home": h, "players_away": a, "score": "6-0 6-0",  # noqa: E731
                             "winner": w, "marks": {}}
    lines = [ln(1, ["Ann Lee"], ["Cy Fox"], "home"), ln(2, ["Bo Ray"], ["Di Orr"], "home"), ln(3, ["Ed Lum"], ["Fay Yu"], "away")]
    lines[0]["marks"] = marks or {}
    a, b = "UTAH|18+|3.0 WOMEN|OAKS", "UTAH|18+|3.0 WOMEN|DTC"
    return {"teams": {a: {"name": "Oaks", "kind": "league", "roster": [{"name": n} for n in ("Ann Lee", "Bo Ray", "Ed Lum")],
                          "match_ids": ["7"], "league_dates": "09/01/2026 - 11/01/2026"},
                      b: {"name": "DTC", "kind": "league", "roster": [{"name": "Cy Fox"}], "match_ids": ["7"]}},
            "matches": {"L7": {"date": "10/20/2026", "teams": [a, b], "lines": lines}}}, a, b


def test_flights_still_playing_or_just_finished():
    c, a, b = _crawl()
    day = S.dt.date
    assert list(S.flights(c, "UTAH")["18+|3.0 WOMEN"]) == [a, b]
    assert S.flights(c, "UTAH", day(2026, 10, 1), day(2026, 11, 12))
    assert not S.flights(c, "UTAH", day(2026, 11, 17), day(2026, 12, 29))
    assert not S.flights(c, "IDAHO")


def test_printed_standings_and_a_late_star():
    rows = [["* Calculation"], HEAD, ["Oaks", "0", "1", "9", "0.00", "1", "1", "2"], ["DTC", "1", "1", "9", "0.00", "0", "2", "1"]]
    recs = S.printed_records(rows)
    assert recs == {"OAKS": [0, 1, 1], "DTC": [1, 0, 2]}
    c, a, b = _crawl()
    fl = S.flights(c, "UTAH")["18+|3.0 WOMEN"]
    assert S.our_record(c, a, fl[a]) == [1, 0, 2]
    printed = [{"match_id": "7", "result": "Lost 1-2 Confirmed"}, {"match_id": "8", "result": "Not Played"}]
    assert S.differing(c, a, fl[a], printed) == [("L7", "Lost 1-2", "Won 2-1")]
    c, a, b = _crawl({"Ann Lee": "*"})   # once the star is known, both agree
    assert S.our_record(c, a, fl[a]) == recs["OAKS"] and S.our_record(c, b, fl[b]) == recs["DTC"]
    assert S.differing(c, a, fl[a], printed) == []


def test_side_from_the_roster_when_the_header_gave_no_teams():
    c, a, b = _crawl()
    m = {**c["matches"]["L7"], "teams": ["|||", "|||"]}
    assert (S.side_of(m, a, ["Ann Lee", "Bo Ray"]), S.side_of(m, b, ["Cy Fox"]), S.side_of(m, b, ["No One"])) == (0, 1, None)


def test_merging_a_sweep_and_listing_new_dqs():
    from scripts.merge_dq_sweep import add_marks, tagged
    marks = {"2026": {"L7": {"Ann Lee": "*"}}}
    sweep = {"cards": {"2026": {"L7": {"marks": {"Ann Lee": "DQ*", "Sy Po": "SP"}}, "L8": {"marks": {}}}}}
    assert add_marks(marks, sweep) == 1 and marks == {"2026": {"L7": {"Ann Lee": "DQ*"}}}
    assert add_marks(marks, sweep) == 0
    c, a, _ = _crawl({"Ann Lee": "DQ*", "Cy Fox": "*"})
    assert tagged(c, 2026) == {"2026|Ann Lee|UTAH": {"teams": [a], "lines": 1, "awarded": 1}}   # a bare * is no DQ


def test_an_open_tie_is_not_a_difference():
    c, a, b = _crawl()
    m = c["matches"]["L7"]
    m["lines"] = m["lines"][1:]   # 1-1, level on sets and games: our rules name no winner in Utah
    v = S.flights(c, "UTAH")["18+|3.0 WOMEN"][a]
    assert S.differing(c, a, v, [{"match_id": "7", "result": "Won 1-1 Confirmed"}]) == []


def test_a_points_league_is_compared_on_lines_only():
    head = [h.replace("Wins*", "Wins") for h in HEAD]   # Mid-Atlantic: no star, 0 wins, every match a loss
    recs = S.printed_records([head, ["Oaks", "0", "1", "9", "2", "1", "2", "1"], ["DTC", "0", "1", "9", "1", "1", "1", "2"]])
    assert recs == {"OAKS": [None, None, 2], "DTC": [None, None, 1]}
    c, a, b = _crawl()
    v = S.flights(c, "UTAH")["18+|3.0 WOMEN"][a]
    assert S.same_record(recs["OAKS"], S.our_record(c, a, v))
    assert S.differing(c, a, v, [{"match_id": "7", "result": "2-1 Confirmed"}]) == []
    assert S.differing(c, a, v, [{"match_id": "7", "result": "1-2 Confirmed"}]) == [("L7", "1-2", "Won 2-1")]
    assert S.printed_records([["Team Name", "Something else"], ["Oaks", "1"]]) == {}


def test_a_match_awarded_whole_is_recorded_and_the_rest_listed():
    """HRCA-S Navy's four Daytime matches: TennisLink prints 0-3 while their scorecards still check lines they won."""
    from scripts.merge_dq_sweep import add_awarded
    m = {"teams": ["X|L|F|NAVY", "X|L|F|TEAL"], "district": "COLORADO", "league": "2026 X",
         "lines": [{"line": f"#{i} Doubles", "winner": w, "score": "6-0 6-0"} for i, w in ((1, "away"), (2, "away"), (3, "home"))]}
    u = lambda mk, t, p: {"year": 2026, "match": mk, "team": f"X|L|F|{t}", "printed": p, "ours": "?"}  # noqa: E731
    awards = {}
    left = add_awarded(awards, {"unexplained": [u("L1", "NAVY", "Lost 0-3"), u("L1", "TEAL", "Won 3-0"),
                                                u("L2", "NAVY", "Lost 1-2"), u("L3", "NAVY", "Won 2-1")]},
                       {2026: {"matches": {"L1": m, "L2": m, "L3": m}, "teams": {}}})
    assert awards == {"2026": {"L1": "away"}} and len(left) == 1 and left[0].startswith("L3")
