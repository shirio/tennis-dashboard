import unittest

from engine.appeals import appeal_call


class AppealCallTest(unittest.TestCase):
    def test_level_change_is_certain(self):
        a = appeal_call("3.0", "3.5", None)
        self.assertEqual((a["dir"], a["close"]), ("down", False))
        a = appeal_call("3.5", "3.0", None)
        self.assertEqual((a["dir"], a["close"]), ("up", False))

    def test_same_level_uses_last_dynamic(self):
        rec = {"last": {"dyn": 3.21, "date": "12/09/2025"}}
        self.assertEqual(appeal_call("3.0", "3.0", rec)["dir"], "down")
        rec = {"last": {"dyn": 2.30, "date": "12/09/2025"}}
        a = appeal_call("3.0", "3.0", rec)
        self.assertEqual((a["dir"], a["close"]), ("up", False))

    def test_edge_is_close(self):
        # mid-band with no level change behind it: a toss-up
        a = appeal_call("3.0", "3.0", {"last": {"dyn": 2.95, "date": "11/04/2025"}}, earlier="3.0")
        self.assertEqual((a["dir"], a["close"]), ("down", True))
        # just over the line is still a clear appeal down (Treasure Nyame 4.09 at 4.0)
        a = appeal_call("4.0", "4.0", {"last": {"dyn": 4.09, "date": "09/29/2024"}}, earlier="4.0")
        self.assertEqual((a["dir"], a["close"]), ("down", False))

    def test_inside_band_is_up(self):
        # Maryam Kaveh: 2.57 (or even 2.80) at 3.0 can't be an appeal down from 3.5
        for x in (2.57, 2.80):
            a = appeal_call("3.0", "3.0", {"last": {"dyn": x, "date": "11/04/2025"}}, earlier="2.5")
            self.assertEqual((a["dir"], a["close"]), ("up", False))

    def test_inside_band_follows_earlier_level(self):
        # Nicole Reyes: 4.0 -> 3.5 -> 3.5 A with TR 3.46 = appeal down
        a = appeal_call("3.5", "3.5", {"last": {"dyn": 3.46, "date": "11/01/2025"}}, earlier="4.0")
        self.assertEqual((a["dir"], a["close"]), ("down", False))

    def test_25_is_always_down(self):
        a = appeal_call("2.5", "2.5", {"last": {"dyn": 2.30, "date": "11/04/2025"}})
        self.assertEqual((a["dir"], a["close"]), ("down", False))

    def test_no_data(self):
        self.assertIsNone(appeal_call(None, None, None))
        self.assertIsNone(appeal_call("3.0", None, {})["dir"])


def test_guess_matches_nevadas_known_appeals():
    """USTA's Nevada list from before the appeals says which way each really went; our estimates must agree."""
    import json
    from engine.appeals import ROOT, appeal_guess, load_estimates
    from engine.build_directory import _par1
    comp = {_par1(r["history_url"]): r["level"] for r in json.loads((ROOT / "data/ntrp_nv_2027_computer.json").read_text())}
    n = 0
    for r in json.loads((ROOT / "data/ntrp_nv_2027.json").read_text()):
        k = _par1(r["history_url"])
        if r.get("rating_type") != "A" or not comp.get(k) or float(comp[k]) == float(r["level"]) or k not in load_estimates(2026):
            continue
        want = "down" if float(comp[k]) > float(r["level"]) else "up"
        assert appeal_guess(r["level"], None, 2026, k)["dir"] == want, r["name"]
        n += 1
    assert n >= 40


def test_guess_outside_nevada(monkeypatch):
    from engine import appeals as A
    from engine import build_directory as BD
    monkeypatch.setattr(A, "load_estimates", lambda y: {2026: {"x": 3.05, "z": 3.60}}.get(y, {}))
    call = lambda *a: (g := A.appeal_guess(*a)) and (g["dir"], g["close"])
    assert call(3.5, 3.5, 2026, "x") == ("up", False) and call(3.5, 3.5, 2026, "z") == ("down", False)
    assert call(3.5, 3.0, 2026, "z") == ("down", True)      # moved up in the season, then rated above that
    assert call(3.5, 4.0, 2026, "x") == ("down", False)     # played a level higher
    assert call(3.5, None, 2025, "x") == ("up", True)       # a year older than our estimates
    assert call(3.5, 3.5, 2026, "nobody") is None and call(2.5, 2.5, 2026, "nobody") == ("down", False)
    andrew = "W0YLhuYUy5pDqD9D2smxyg=="                     # Shirin: 4.0 S, 4.5 S, then down from 5.0
    lv, lt = [None] * len(BD.DIR_YEARS), [None] * len(BD.DIR_YEARS)
    BD._override_cells(lv, lt, andrew)
    row = BD._appeal_row(lv, lt, {}, andrew)
    assert (lt[-2], lt[-1], row[-1][0], row[-2]) == ("S", "A", "↓", None)


if __name__ == "__main__":
    unittest.main()


def test_computer_list_sets_direction():
    # 3.0 C, announcement 2.5, now 3.0 A -> appealed up, certain
    a = appeal_call(3.0, 3.0, None, 2026, computer_level=2.5)
    assert a["dir"] == "up" and not a["close"]
    a = appeal_call(4.0, 4.0, None, 2026, computer_level=4.5)
    assert a["dir"] == "down" and not a["close"]


def test_estimate_fallback_when_no_tennisrecord():
    # Same level everywhere, no TR record: our estimate near the band bottom -> probably up, flagged
    a = appeal_call(3.5, 3.5, None, 2026, computer_level=3.5, estimate=3.05)
    assert a["dir"] == "up" and a["close"]
    assert appeal_call(3.5, 3.5, None, 2026)["dir"] is None
