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
