"""A league's winner before its last match, once first place can't change (Shirin, 2026-12-28)."""
from engine.build_site import clinched


def fl(*st):
    return [{"st": [[t, w, l, 0, 0, 0, 0] for t, w, l in st], "mids": ["m1", "m2"]}]


def test_clinched():
    ma = {"m1": {"h": "a", "a": "b", "r": [3, 0, "h"]}, "m2": {"h": "b", "a": "c"}}
    assert clinched(fl(("a", 9, 2), ("d", 8, 3), ("b", 6, 4), ("c", 6, 4)), ma) == "a"
    assert clinched(fl(("a", 9, 2), ("b", 8, 2), ("c", 6, 4)), ma) is None  # b can still tie
    assert clinched(fl(("a", 9, 1), ("d", 9, 2), ("b", 6, 4)), ma) == "a"  # level on wins, fewer losses, both done
    assert clinched(fl(("d", 9, 2), ("e", 9, 2), ("b", 6, 4)), ma) == "d"  # level all through, both done: standings order
    assert clinched(fl(("c", 9, 2), ("d", 9, 3)), ma) is None  # c can still lose one and fall level
    assert clinched([], ma) is None


def test_an_area_opens_before_its_league():
    from engine.build_site import _area_summary
    ma = {"m1": {"h": "a", "a": "b", "r": [3, 0, "h"]}, "m2": {"h": "x", "a": "y"}}
    lg = {"status": "progress", "flights": [
        {"ar": "LY", "teams": ["a", "b"], "st": [["a", 1, 0], ["b", 0, 1]], "mids": ["m1"]},
        {"ar": "NO", "teams": ["x", "y"], "st": [["x", 0, 0], ["y", 0, 0]], "mids": ["m2"]}]}
    out = _area_summary(lg, {}, ma, {t: {"n": t} for t in "abxy"})
    assert out["LY"][1][0] == "a" and out["NO"][1] is None
