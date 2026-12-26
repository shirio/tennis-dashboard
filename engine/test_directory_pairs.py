"""Directory columns under one shIQ title: D and S (Shirin, 2026-12-25)."""
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from engine import build_directory as B


def _page(links):
    n = len(B.DIR_YEARS)
    rows = [[name, "F", shiq, link, [3.0] * n, ["C"] * n, None, None, None, [None] * n, None] for name, shiq, link in links]
    here = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            return B._directory_html(rows, False, len(rows), states=[("NV", "Nevada")])
        finally:
            os.chdir(here)


class DirectoryPairs(unittest.TestCase):
    def setUp(self):
        sg = {"a": (3.1, 20), "b": (3.4, 1)}
        with mock.patch.object(B, "_SGL_LINK", sg), mock.patch.object(B, "_mxq_now", lambda link: None), \
                mock.patch("engine.site_pages.asset_v", lambda f: ""):
            self.html = _page([("Ann", 3.2, "a"), ("Bea", 3.3, "b"), ("Cat", 2.9, "c")])
        s = self.html
        self.rows = {r[0]: r for r in json.JSONDecoder().raw_decode(s[s.index("var ROWS = ") + 11:])[0]}

    def test_singles_rating_beside_doubles(self):
        self.assertEqual((self.rows["Ann"][2], self.rows["Ann"][12]), (3.2, 3.1))
        self.assertEqual((self.rows["Cat"][2], self.rows["Cat"][12]), (2.9, None))

    def test_singles_only_player_shows_no_doubles(self):
        self.assertEqual((self.rows["Bea"][2], self.rows["Bea"][12]), (None, 3.4))

    def test_menu_picks_d_and_s_as_one(self):
        picks = re.findall(r'data-c="([^"]+)"', self.html)
        self.assertIn("q,qs", picks)
        self.assertIn("wd,ws", picks)
        self.assertNotIn("qd", picks)
        s = self.html
        default = json.JSONDecoder().raw_decode(s[s.index("var DEF = ") + 10:])[0]
        self.assertTrue(default["q"] and default["qs"] and default["mx"])
        self.assertFalse(default.get("wd") or default.get("ws"))


if __name__ == "__main__":
    unittest.main()
