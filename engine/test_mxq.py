from engine import mxq


def _crawl(lines):
    """lines: [(mid, date, home pair, away pair, score, winner)]; man first in each pair."""
    matches, people = {}, {}
    for mid, date, h, a, score, win in lines:
        matches[mid] = {"date": date, "league": "MIXED 40 & OVER", "lines": [
            {"line": "#1 Doubles", "score": score, "winner": win}]}
        for side, pair in (("home", h), ("away", a)):
            for p in pair:
                people.setdefault(p, {"ntrp": "3.5", "matches": []})["matches"].append([mid, "#1 Doubles", side])
    return {"matches": matches, "people": people}


GENDER = {"m1": "M", "w1": "F", "m2": "M", "w2": "F"}


def test_winner_gains_offset_and_shiq_carries():
    c = _crawl([("A", "1/5/2026", ["m1", "w1"], ["m2", "w2"], "6-1 6-1", "home"),
                ("B", "2/5/2026", ["m1", "w1"], ["m2", "w2"], "6-2 6-2", "home")])
    n = mxq.compute({2026: c}, lambda p, d: 3.5, GENDER)
    assert n == 2
    assert mxq.offset_asof("m1", (2026, 3, 1)) > 0 > mxq.offset_asof("m2", (2026, 3, 1))
    assert mxq.offset_asof("m1", (2025, 12, 31)) == 0.0
    assert mxq.PCT["A|#1 Doubles"] == 50          # even before any mixed line
    assert mxq.PCT["B|#1 Doubles"] > 50           # first result already counts
    assert not mxq.BASE                           # everyone had a shIQ


def test_mixed_only_player_starts_at_level():
    c = _crawl([("A", "1/5/2026", ["m1", "w1"], ["m2", "w2"], "6-4 6-4", "away")])
    mxq.compute({2026: c}, lambda p, d: None if p == "w2" else 3.5, GENDER)
    assert mxq.BASE == {"w2": 3.25}


def test_man_above_bonus():
    assert mxq.man_above(["m1", "w1"], {"m1": 4.0, "w1": 3.5}, GENDER) == 0.5
    assert mxq.man_above(["w1", "m1"], {"m1": 3.0, "w1": 3.5}, GENDER) == -0.5
    assert mxq.man_above(["m1", "m2"], {"m1": 4.0, "m2": 3.5}, GENDER) == 0.0


def test_display_follows_shown_shiq():
    # same engine numbers -> mxQ shows the site's shIQ; a positive offset shows above it
    assert mxq.display(3.2, 3.2, 3.41) == 3.41
    assert mxq.display(3.4, 3.2, 3.41) > 3.41


def test_line_d_and_disp():
    c = _crawl([("A", "1/5/2026", ["m1", "w1"], ["m2", "w2"], "6-1 6-1", "home")])
    mxq.compute({2026: c}, lambda p, d: 3.5, GENDER, shown_asof=lambda p, d: 3.6)
    pre, post = mxq.LINE_D["m1"]["A|#1 Doubles"]
    assert pre == 3.6 and post > pre
    assert mxq.disp_asof("m1", (2026, 1, 5)) == post and mxq.disp_asof("m1", (2026, 1, 4)) is None


def test_unknown_player_seeded_from_line_level():
    assert mxq._seed(8.0) == 3.75 and abs(mxq._seed(8.0, 'M') - 3.82) < 1e-9 and mxq._seed(None) == 3.0 and mxq._seed(3.5) == 3.25
