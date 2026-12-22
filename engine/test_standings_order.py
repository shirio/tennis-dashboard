"""Standings order: team wins, then USTA Reg. 2.03H(2): lines, head-to-head, sets lost, games lost, game %
(Shirin 2026-12-21). TennisLink prints the same order in all 21 fall 2026 Nevada flights it was pulled for."""
import json
from pathlib import Path

from engine import retire
from engine.build_site import order, played, tally

DATA = Path(__file__).resolve().parent.parent / "data"


def _key(m, i):
    return m["home" if i == 0 else "away"]


def _m(home, away, *lines):
    return {"home": home, "away": away, "league": "", "lines": [
        {"line": f"#{i + 1} Doubles", "winner": w, "score": s} for i, (w, s) in enumerate(lines)]}


def _order(ms):
    st = tally(ms, _key)
    return order(st, sorted(st), ms, _key)


H, A = ("home", "6-0 6-0"), ("away", "6-0 6-0")
H3 = ("home", "6-4 4-6 1-0")


def test_lines_won_come_before_head_to_head():
    # B beat A, but A won more lines
    ms = [_m("B", "A", H, H, A), _m("A", "C", H, H, H), _m("C", "B", H, H, A)]
    st = tally(ms, _key)
    assert (st["A"][0], st["B"][0], st["C"][0]) == (1, 1, 1)
    assert _order(ms) == ["A", "B", "C"]


def test_head_to_head_comes_before_sets():
    # A and B level on wins and lines: A beat B, though A lost more sets
    ms = [_m("A", "B", H3, H3, A), _m("C", "A", H, H, A), _m("B", "C", H, H, A), _m("C", "D", H, H, H)]
    st = tally(ms, _key)
    assert st["A"][:3] == st["B"][:3] and st["A"][5] > st["B"][5]
    assert _order(ms) == ["C", "A", "B", "D"]


def test_three_level_teams_with_no_one_beating_all_go_to_sets_lost():
    # A beat B, B beat C, C beat A, all on 3 lines: A lost most sets; B and C lost the same, and B beat C
    ms = [_m("A", "B", H3, H3, A), _m("B", "C", H, H, A), _m("C", "A", H, H, A)]
    st = tally(ms, _key)
    assert [st[t][5] for t in "ABC"] == [8, 6, 6]
    assert _order(ms) == ["B", "C", "A"]


def test_matches_tennislink_fall_2026():
    crawl = json.loads((DATA / "crawl/2026/nv.json").read_text())
    retire.learn([crawl])
    printed = json.loads((DATA / "tl_official_results_2026_nv_fall.json").read_text())["standings"]
    name = lambda m, i: m["teams"][i].split("|")[3]  # noqa: E731
    seen = 0
    for k, table in printed.items():
        league, flight = k.split("|")[:2]
        flight = flight.split(" / ")[0].upper()
        tl = [r[0].upper() for r in table["table"]["rows"] if len(r) >= 14 and r[2].isdigit()]
        ms = [m for m in crawl["matches"].values() if m.get("district") == "NEVADA" and m["league"] == league
              and m["flight"] == flight and played(m)]
        assert order(tally(ms, name), sorted(tl), ms, name) == tl, k
        seen += 1
    assert seen == 23  # 21 flights; two were saved under two names
