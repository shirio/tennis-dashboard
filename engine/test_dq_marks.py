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
