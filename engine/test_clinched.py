"""A league's winner before its last match, once first place can't change (Shirin, 2026-12-28)."""
from engine.build_site import clinched


def fl(*st):
    return [{"st": [[t, w, l, 0, 0, 0, 0] for t, w, l in st], "mids": ["m1", "m2"]}]


def test_clinched():
    ma = {"m1": {"h": "a", "a": "b", "r": [3, 0, "h"]}, "m2": {"h": "b", "a": "c"}}
    assert clinched(fl(("a", 9, 2), ("d", 8, 3), ("b", 6, 4), ("c", 6, 4)), ma) == "a"
    assert clinched(fl(("a", 9, 2), ("b", 8, 2), ("c", 6, 4)), ma) is None  # b can still tie
    assert clinched(fl(("a", 9, 2), ("d", 9, 2)), ma) is None  # level on wins
    assert clinched([], ma) is None
