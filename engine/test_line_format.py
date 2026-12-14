from engine import build_site as B


def _m(labels):
    return {"lines": [{"l": x} for x in labels]}


def test_line_format_from_league_history():
    B.LINE_FMT.clear()
    w40 = {"season": "winter", "tag": "40+", "div": "W", "level": "4.0"}
    w25 = {"season": "winter", "tag": "40+", "div": "W", "level": "2.5"}
    for _ in range(3):
        B.note_line_format(w40, _m(["S1", "D1", "D2", "D3"]))
    B.note_line_format(w40, _m(["S1", "D1", "D2"]))  # a short match doesn't set the format
    assert B.line_format(w40) == (1, 3)
    # a level with no matches yet takes the league's format at other levels
    assert B.line_format(w25) == (1, 3)
    # nothing played anywhere: the old default
    assert B.line_format({"season": "spring", "tag": "18+", "div": "M", "level": "3.5"}) == (2, 3)
    B.LINE_FMT.clear()
