"""TennisLink's scorecard markers after a name are kept, and kept apart (Shirin, 2026-12-28)."""
import json
from pathlib import Path

from engine import build_directory as BD
from scrapers import scrape_tl_teams as T


def test_three_markers_kept_apart():
    assert T._marks("Oleksandr Shashkov / Sheel Galliara - (DQ)", "Ann Lee - (DQ)* / Bea Fox - *") == {
        "Sheel Galliara": "DQ", "Ann Lee": "DQ*", "Bea Fox": "*"}
    assert T._names("Sheel Galliara - (DQ) / Bea Fox - *") == ["Sheel Galliara", "Bea Fox"]


def test_footnotes_and_plain_names_are_not_marks():
    assert T._marks("(DQ) - This player has been disqualified on this team / * - Match awarded to opposing team",
                    "Mary-Ann Lee / Yufuri (Amy) Naruse") == {}


def test_clean_store_keeps_saved_marks():
    ln = {"line": "#1 Doubles", "players_home": ["A B", "C D"], "players_away": ["E F - *", "G H"],
          "winner": "home", "score": "", "marks": {"A B": "DQ"}}
    d = {"teams": {}, "matches": {"L1": {"kind": "league", "date": "6/14/2026", "home": "X", "away": "Y",
                                         "teams": ["X", "Y"], "lines": [ln]}}}
    T.clean_store(d)
    T.clean_store(d)
    assert ln["marks"] == {"A B": "DQ", "E F": "*"} and ln["players_away"] == ["E F", "G H"]
    assert "dq" not in ln


def test_id_fix_reaches_directory_cells():
    lv, lt = [None] * len(BD.DIR_YEARS), [None] * len(BD.DIR_YEARS)
    j = BD.DIR_YEARS.index(2026)
    lv[j] = "2.5"
    BD._override_cells(lv, lt, "YAa7uMdVGv/EZ0iTMFu98Q==")
    assert (lv[j], lt[j]) == (4.0, "D")
    json.loads(Path("data/rating_overrides.json").read_text())


def test_check_dq_reads_one_players_marker():
    from scrapers.tl_check_dq import find_player
    lines = [{"players_home": "Alexandra Matthews / Kimberly  Lippisch - (DQ)", "players_away": "Ann Lee / Bea Fox"}]
    assert find_player(lines, "Kimberly Lippisch") == ("DQ", "Kimberly  Lippisch - (DQ)")
    assert find_player(lines, "Ann Lee") == ("", "Ann Lee")
    assert find_player(lines, "Nobody Here") is None


def test_plain_dq_counts_and_star_does_not():
    from engine.crawl_events import dq_names, line_void
    assert (dq_names({"marks": {"A B": "DQ"}}), line_void({"marks": {"A B": "DQ"}})) == (["A B"], False)
    assert (dq_names({"marks": {"A B": "DQ*"}}), line_void({"marks": {"A B": "DQ*"}})) == (["A B"], True)
    assert (dq_names({"marks": {"A B": "*"}}), line_void({"marks": {"A B": "*"}})) == ([], True)
    assert line_void({"dq": ["A B"]}) and not line_void({"dq": ["A B"], "marks": {"A B": "DQ"}})
    assert not line_void({})
    rec = BD.compute_records([{"date": "6/14/2026", "div": "3.0", "line": "2# Doubles", "won": True, "void": v,
                               "dq": ["A B"]} for v in (False, True)])
    assert rec["overall"] == [1, 0]


def test_later_read_markers_land_on_the_players_line():
    from engine.crawl_events import add_dq_marks
    c = {"matches": {"L1011847623": {"lines": [{"players_home": ["Matthew Adedeji"], "players_away": ["Shane Haley"]},
                                               {"players_home": ["Oleksandr Shashkov", "Sheel Galliara"], "players_away": []}]}}}
    add_dq_marks(c, 2026)
    assert "marks" not in c["matches"]["L1011847623"]["lines"][0]
    assert c["matches"]["L1011847623"]["lines"][1]["marks"] == {"Sheel Galliara": "DQ"}


def _card(*lines, **kw):
    return {"lines": [dict(line=l, players_home=h, players_away=a, score=s, winner=w, **({"marks": k} if k else {}))
                      for l, h, a, s, w, k in lines], **kw}


GELICO = _card(("#1 Doubles", ["DK", "AK"], ["AC", "GA"], "7-5 6-3", "away", {"GA": "DQ*"}),
               ("#2 Doubles", ["DI", "MM"], ["LB", "ML"], "5-7 7-6 1-0", "away", None),
               ("#3 Doubles", ["ZM", "MK"], ["JH", "YU"], "6-4 6-0", "home", None))
MIA = _card(("#1 Singles", ["SS"], ["MH"], "6-1 6-4", "away", {"MH": "DQ*"}),
            ("#2 Singles", ["CV"], ["ST"], "1-6 6-4 1-0", "home", None),
            ("#1 Doubles", ["LR", "MP"], ["AZ", "BP"], "6-1 6-2", "away", None),
            ("#2 Doubles", ["AM", "AR"], ["AP", "EA"], "6-1 7-6", "away", None),
            ("#3 Doubles", ["NM", "CE"], ["TS", "HN"], "6-1 6-2", "away", None))


def test_awarded_line_matches_the_scorecards_own_totals():
    """1010602529 prints 2-1 and 68.52%; DTC #3 v DTC #1 (spring 2026) prints 2-3 and 41.25%."""
    from engine.build_site import match_result, tie_totals
    for m, res, pct in ((GELICO, (2, 1, "h"), 68.52), (MIA, (2, 3, "a"), 41.25)):
        assert match_result(m) == res
        _, _, h, a = tie_totals(m)
        assert round(100 * h / (h + a), 2) == pct


def test_plain_dq_and_unknown_marker_keep_the_played_result():
    from engine.build_site import match_result
    from engine.crawl_events import awarded
    m = _card(("#1 Singles", ["A"], ["B"], "6-1 6-4", "away", {"B": "DQ"}))
    assert match_result(m) == (0, 1, "a") and awarded(m["lines"][0]) is None
    assert awarded({"players_home": ["A"], "players_away": ["B"], "dq": ["B"]}) is None
    assert awarded({"players_home": ["A"], "players_away": ["B"], "marks": {"A": "*", "B": "DQ*"}}) == ""


def test_star_left_on_a_stored_name():
    from engine.crawl_events import add_dq_marks, awarded, star_names
    c = {"matches": {"C1": _card(("#1 Singles", ["Eve Helmer - *"], ["B"], "6-1 6-4", "home", None))}}
    add_dq_marks(c, 1999)
    ln = c["matches"]["C1"]["lines"][0]
    assert awarded(ln) == "away" and star_names(ln) == ["Eve Helmer"] and ln["players_home"] == ["Eve Helmer"]


def test_marker_makes_the_season_a_d():
    from engine.build_site import dq_level
    assert dq_level("2.5", "YAa7uMdVGv/EZ0iTMFu98Q==", 2026) == "4.0d"  # Sheel: the fix, not his sign-up level
    assert dq_level("4.5c", "1crn658/ooncvLBRTNflug==", 2026) == "4.5d"  # Mia: USTA's mid-year C
    assert dq_level("4.0", "FNWcAUU/D4ajgGZlHnpjzA==", 2024) == "4.5d"  # Gelico: 4.5 on USTA's year-end list
    assert dq_level("4.0s", None, 2024) == "4.0d"


def test_dq_tag_is_a_d_on_the_chart_and_directory(monkeypatch):
    monkeypatch.setattr(BD, "_dq_marked", lambda y: frozenset({"x"}) if y == 2024 else frozenset())
    by_year = {y: {} for y in BD.DIR_YEARS}
    by_year.update({2024: {"level": 3.0, "rating_type": "S"}, 2025: {"level": 3.5, "rating_type": "C"}})
    lv, lt = [by_year[y].get("level") for y in BD.DIR_YEARS], [by_year[y].get("rating_type") for y in BD.DIR_YEARS]
    BD._apply_id_overrides(by_year, "x")
    BD._override_cells(lv, lt, "x")
    j = BD.DIR_YEARS.index(2024)
    assert (by_year[2024]["level"], by_year[2024]["rating_type"]) == (lv[j], lt[j]) == (3.5, "D")
    assert by_year[2025] == {"level": 3.5, "rating_type": "C"}


def test_a_level_already_above_the_tagged_team_is_the_ds(monkeypatch):
    monkeypatch.setattr(BD, "_dq_marked", lambda y: frozenset({"x"}) if y == 2026 else frozenset())
    lv = {2026: 3.5, 2027: 4.0}
    monkeypatch.setattr(BD, "_dq_team_level", lambda y: {"x": (3.0, 3.5)})   # a 3.5 tagged on a 3.0 team, 4.0 at year end
    assert BD._dq_seasons("x", lv.get) == {2026: 3.5}
    monkeypatch.setattr(BD, "_dq_team_level", lambda y: {"x": (3.5, 3.5)})   # the roster level never caught up
    assert BD._dq_seasons("x", lv.get) == {2026: 4.0}
    low = {2026: 2.5, 2027: 3.5}
    monkeypatch.setattr(BD, "_dq_team_level", lambda y: {"x": (2.5, 3.0)})   # a later roster shows the 3.0
    assert BD._dq_seasons("x", low.get) == {2026: 3.0}


def test_only_the_dq_tag_marks_a_player():
    known = {k.split("|")[1] for k in json.loads((Path(__file__).resolve().parent.parent / "data" / "dq_known.json").read_text())}
    names = {(p.get("name")) for y in (2024, 2025, 2026) for p in (BD_people(y)) if (p.get("tl_pid") in BD._dq_marked(y))}
    assert {"Gelico Agcaoili", "Alexi Bennink", "Maxwell Miner", "Kimberly Lippisch", "Jirapa Jittprasert",
            "Mia Hatfield", "Beckham Butler", "Sheel Galliara", "Tim Trued"} <= names <= known
    assert "Amy Pan" not in names   # a bare *


def BD_people(y):
    from engine.crawl_events import load_crawl
    return ((load_crawl(y) or {}).get("people") or {}).values()


def test_unconfirmed_ds_show_no_letter():
    """The 29 Nevada seasons presumed a D from a roster rise alone (Shirin, 2026-12-28)."""
    fixes = BD._overrides_by_id()
    presumed = [(y, k) for y in (2022, 2023, 2024, 2025) for k, v in BD._tl_year_levels(y).items() if v.get("rating_type") == "D"]
    left = [k for y, k in presumed if str(y) not in fixes.get(k, {})]
    assert len(left) == 1  # Rachel Glaze: her fix, an appeal, is keyed by name
    assert sum(f.get("rating_type") is None and int(y) < 2026 for v in fixes.values() for y, f in v.items()) == 29


def test_a_dqd_players_two_records_join_by_name_and_district():
    from engine.crawl_alias import alias_map
    ln = lambda n, mark: {"line": "#1 Doubles", "players_home": [n], "players_away": ["Q"], "marks": {n: mark}}  # noqa: E731
    who = lambda n, area, ms=(): {"name": n, "area": area, "teams": [f"{area}|{ms}"], "matches": [[m, "#1 Doubles", "home"] for m in ms]}  # noqa: E731
    c = {"matches": {"L1": {"lines": [ln("Ann Lee", "DQ*")]}, "L2": {"lines": [ln("Bo Ray", "*")]}, "L3": {"lines": [ln("Cy Fox", "DQ")]}},
         "people": {"x:1": who("Ann Lee", "UTAH", ["L1"]), "A": who("Ann Lee", "UTAH"), "A2": who("Ann Lee", "IDAHO"),
                    "x:2": who("Bo Ray", "UTAH", ["L2"]), "B": who("Bo Ray", "UTAH"),   # a bare * is no DQ
                    "x:3": who("Cy Fox", "UTAH", ["L3"]), "C": who("Cy Fox", "UTAH"), "C2": who("Cy Fox", "UTAH")}}   # two of them
    assert alias_map({1999: c}) == {"x:1": "A"}


def test_a_later_roster_joins_the_player_tagged_below_it():
    """Parker Holland (NorCal): (DQ)* at 3.5, then 4.0 on a combo roster under a record with no TennisLink id."""
    from engine.crawl_alias import alias_map
    ln = {"line": "#1 Doubles", "players_home": ["Ann Lee"], "players_away": ["Q"], "marks": {"Ann Lee": "DQ*"}}
    who = lambda n, lv, ms=(): {"name": n, "area": "UTAH", "ntrp": lv, "teams": [f"{n}|{lv}|{ms}"], "matches": [[m, "#1 Doubles", "home"] for m in ms]}  # noqa: E731
    join = lambda up, name="Ann Lee": alias_map({1999: {"matches": {"L1": {"lines": [ln]}}, "people": {  # noqa: E731
        "A": who("Ann Lee", "3.5", ["L1"]), "B": who("Bo Ray", "3.5"), "x:1": who(name, up)}}})
    assert join("4.0") == join("4.5") == {"x:1": "A"}
    assert join("3.5") == join("3.0") == join("5.0") == join(None) == {}
    assert join("4.0", "Bo Ray") == {}   # never tagged


def test_reviewed_ds():
    """Shirin, 2026-12-29: Parker 3.5, 4.0 D, 4.5 C; Amy 2.5 S, 3.5 D, 3.5 C; Kelly's (DQ) wasn't about a rating."""
    from engine.build_site import dq_level
    for k, start, d, end in (("98sqmK9OWIYf5TwADf4WrA==", 3.5, 4.0, 4.5), ("ofBec7JWvJSYw+Ebg7AbVA==", 2.5, 3.5, 3.5)):
        by_year = {2026: {"level": start}, 2027: {"level": end, "rating_type": "C"}}
        BD._apply_id_overrides(by_year, k)
        assert (by_year[2026]["level"], by_year[2026]["rating_type"], by_year[2027]["level"]) == (d, "D", end)
        assert BD._dq_steps(by_year)[2026][:2] == [start, "S"]
    kelly = "s0ycixPJPJw8r829Saib3A=="
    assert kelly in BD._dq_marked(2026)   # the marker stays on the matches
    assert BD._dq_seasons(kelly, {2026: 3.5, 2027: 3.5}.get) == {}
    assert dq_level("3.5c", kelly, 2026) == "3.5c"
    assert len(BD._dq_not_rating(2026)) == 14 and BD._dq_not_rating(2026) <= BD._dq_marked(2026)
    assert dq_level("2.5", "oE7m47KgdiwmyiLc8pM72Q==", 2026) == "3.0d"   # Meredith: no 2.5 matches after her last (DQ)*
    nicole = {2026: {"level": 3.0, "rating_type": "C"}, 2027: {"level": 3.0, "rating_type": "C"}}   # no (DQ) marker
    BD._apply_id_overrides(nicole, "cdGHqe8Q62Mh+oBGlnKvAQ==")
    assert nicole[2026]["rating_type"] == "D" and BD._dq_steps(nicole)[2026][0] == 2.5
    man, eli, matt = "bAenzioehgDDoaykYj2G3Q==", "N4OyxyTTrJPIlwrnzUc2DA==", "DoprJbCcIPfD/FO3ezX+3w=="
    page = lambda k: BD._crawl_page_years(k, None, "", 9999)[2026]
    assert (page(man)["level"], page(man)["rating_type"]) == (4.5, None)
    assert page(eli)["rating_type"] == page(matt)["rating_type"] == "D"
    devon = "wZMhzKP0TIHnPsUfjmAxkQ=="   # re-rated to 3.0 S, then marked on a 2.5 team
    assert (page(devon)["level"], page(devon)["rating_type"]) == (3.0, "S") and BD._as_steps(2026)[devon][0] == 2.5
    assert BD._overrides_by_id()[matt]["2026"]["from"]["level"] == 2.5
    juan = {2026: {"level": 4.5}, 2027: {"level": 5.0, "rating_type": "C"}}   # from 5/4, two days after his last 4.5 match
    BD._apply_id_overrides(juan, "vMCKx6bXOAOfargf1byWKw==")
    assert BD._mid_steps(juan, "vMCKx6bXOAOfargf1byWKw==")[2026] == [4.5, "S", 0.34] and juan[2026]["rating_type"] == "D"
    liz = "JnoSUkGgaHdbG853MFOVcg=="   # tagged on a 3.0 team, still a 3.5 S on USTA
    assert (page(liz)["level"], page(liz)["rating_type"]) == (3.5, "S") and BD._mid_steps({2026: page(liz)}, liz) == {}
    for k, was, now, at in (("Ri4RR6gR/IiWY9fpcZC0/A==", 4.5, 5.0, 0.49), ("XoJNU4zXil/awCFrQVlDow==", 4.0, 4.5, 0.33)):
        assert k in BD._dq_marked(2026) and k not in BD._dq_rated(2026)   # Adam Walter, Jeremy Novick: S on USTA's list
        assert BD._as_steps(2026)[k] == [was, "S", at, now, "S"]
    sanj = BD._crawl_page_years("vRgrlCrtwDAZ6bV01uRXrA==", None, "", 9999)   # self-rated up, not disqualified
    assert [(sanj[y]["level"], sanj[y]["rating_type"]) for y in (2025, 2026)] == [(3.0, "S"), (3.5, "S")]
    assert BD._mid_steps(sanj, "vRgrlCrtwDAZ6bV01uRXrA==")[2026] == [3.0, "S", 0.14]
    otta = {2026: page("5qQ+EGnJoJm34CKs5YckGg==")}   # the same
    assert (otta[2026]["level"], otta[2026]["rating_type"]) == (3.0, "S") and BD._dq_steps(otta)[2026] == [2.5, "S", 0.45]
    drew = {2026: page("W0YLhuYUy5pDqD9D2smxyg==")}   # Andrew Erickson: the same
    assert (drew[2026]["level"], drew[2026]["rating_type"]) == (4.5, "S") and BD._dq_steps(drew)[2026] == [4.0, "S", 0.62]
    mou = {2026: page("sf9ryCMyfIx8rhEHHtuqHQ==")}    # one tag: she only played 3.0 teams after it
    assert mou[2026]["rating_type"] == "D" and BD._dq_steps(mou)[2026] == [2.5, "S", 0.4]
    dan = {2026: {"level": 4.0, "rating_type": "D"}, 2027: {"level": 3.5, "rating_type": "C"}}   # one roster at 4.0
    BD._apply_id_overrides(dan, "BWtdQlPXrqgfbaWf6X9cJw==")
    assert (dan[2026]["level"], dan[2026]["rating_type"]) == (3.0, "C")
