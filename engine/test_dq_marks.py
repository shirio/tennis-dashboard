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


def test_marker_makes_a_d_only_with_evidence():
    from engine.build_site import dq_level
    assert dq_level("2.5", "YAa7uMdVGv/EZ0iTMFu98Q==", 2026) == "4.0d"  # Sheel: the fix, not his sign-up level
    assert dq_level("4.5c", "1crn658/ooncvLBRTNflug==", 2026) == "4.5d"  # Mia: USTA's mid-year C
    assert dq_level("4.0", "FNWcAUU/D4ajgGZlHnpjzA==", 2024) == "4.0"  # Gelico: nothing says he was moved up
    assert dq_level("4.0s", None, 2024) == "4.0s"
