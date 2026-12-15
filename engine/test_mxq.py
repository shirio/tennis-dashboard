import math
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


def test_display_capped_by_mixed_evidence():
    from engine.shiq_display import to_display
    assert mxq.display(3.9) == to_display(3.9)
    assert mxq.display(3.9, 3.0) < mxq.display(3.9, 4.0)
    # facing 4.0 men in mixed lifts a 3.0 man's ceiling to 4.0 territory; own level when he's faced lower
    day = 2026 * 372 + 6 * 31
    assert mxq.mixed_anchor(3.0, [], day) == 3.0
    assert mxq.mixed_anchor(3.5, [(day, 3.0, 0.9)], day) == 3.5
    even = mxq.mixed_anchor(3.0, [(day, 4.0, 0.5)] * 6, day)
    strong = mxq.mixed_anchor(3.0, [(day, 4.0, 0.7)] * 6, day)
    assert 3.5 < even < strong < 4.15
    old = mxq.mixed_anchor(3.0, [(day - 1000, 4.0, 0.2)] * 6, day)  # results there too old to move it
    assert old == 4.0


def test_faced_is_same_gender_opponent():
    assert mxq._faced("m1", ["m2", "w2"], {"m2": 4.0, "w2": 3.0}, GENDER) == 4.0
    assert mxq._faced("w1", ["m2", "w2"], {"m2": 4.0, "w2": 3.0}, GENDER) == 3.0
    # out-of-state opponents with no gender: nothing to judge by
    assert mxq._faced("w1", ["x1", "x2"], {"x1": 4.5, "x2": 3.5}, GENDER) is None


def test_faced_by_actual_strength():
    # a "3.5" woman who rates like a 3.0 counts as a 3.0 faced (Nicole Palichat, 2024)
    from engine.shiq_display import to_display
    pre = {"w2": 2.7, "m2": 3.9}
    got = mxq._faced("w1", ["m2", "w2"], {"m2": 4.0, "w2": 3.5}, GENDER, pre)
    assert got == math.ceil(float(to_display(2.7, 3.5)) * 2 - 1e-9) / 2
    assert got <= 3.0



def test_line_d_and_disp():
    c = _crawl([("A", "1/5/2026", ["m1", "w1"], ["m2", "w2"], "6-1 6-1", "home")])
    mxq.compute({2026: c}, lambda p, d: 3.5, GENDER)
    pre, post = mxq.LINE_D["m1"]["A|#1 Doubles"]
    assert post > pre
    assert mxq.disp_asof("m1", (2026, 1, 5)) == post and mxq.disp_asof("m1", (2026, 1, 4)) is None


def test_unknown_player_seeded_from_line_level():
    assert mxq._seed(8.0) == 3.75 and abs(mxq._seed(8.0, 'M') - 3.82) < 1e-9 and mxq._seed(None) == 3.0 and mxq._seed(3.5) == 3.25


def test_today_follows_shiq_between_mixed_lines():
    from datetime import date
    c = _crawl([("A", "1/5/2026", ["m1", "w1"], ["m2", "w2"], "6-4 6-4", "home")])
    # m1's shIQ climbs after his last mixed line; today's mxQ follows it, the line itself keeps its number
    mxq.compute({2026: c}, lambda p, d: 3.8 if (p == "m1" and d > (2026, 6, 1)) else 3.5, GENDER)
    t = date.today()
    line_post = mxq.LINE_D["m1"]["A|#1 Doubles"][1]
    assert mxq.disp_asof("m1", (2026, 1, 5)) == line_post
    assert mxq.disp_asof("m1", (t.year, t.month, t.day)) > line_post
    assert mxq.disp_asof("w1", (t.year, t.month, t.day)) == mxq.disp_asof("w1", (2026, 1, 5))
