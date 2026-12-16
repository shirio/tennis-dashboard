"""Registration teams (data/tl_rosters_<year>_<st>.json) list each team once, even when TennisLink split a flight
into subflights and the crawl file still holds the pre-split copy (2026-12-16: every NV team showed twice).

Run:
    python3 -m unittest engine.test_registration_dupes -v
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from engine import build_site


def team(flight, sub, name, url, roster):
    return {"league": "2027 L", "flight": flight, "subflight": sub, "name": name, "url": url,
            "captain": "Marilyn Fenn", "roster": [{"name": n, "ntrp": "3.5"} for n in roster]}


class TestRegistrationDupes(unittest.TestCase):
    def run_crawl(self, teams):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "tl_rosters_2027_nv.json").write_text(json.dumps({"teams": teams}))
            with mock.patch.object(build_site, "DATA_DIR", Path(d)):
                return build_site.registration_crawl(2027, {})["teams"]

    def test_pre_split_copy_dropped(self):
        out = self.run_crawl({
            "a": team("3.5 W", "", "LTF #1", "", ["Ann A", "Bea B"]),
            "b": team("3.5 W", "A", "LTF #1", "http://x", ["Ann A", "Bea B", "Cy C"]),
            "c": team("3.5 W", "", "EMPTY", "", []),
            "d": team("3.5 W", "A", "EMPTY", "http://y", []),
        })
        self.assertEqual(sorted(t["name"] for t in out.values()), ["EMPTY", "LTF #1"])
        self.assertTrue(all(t["flight"] == "3.5 W / A" for t in out.values()))

    def test_teams_dropped_at_split_go(self):
        out = self.run_crawl({
            "a": team("3.5 W", "A", "LTF #1", "http://x", ["Ann A"]),
            "b": team("3.5 W", "", "LVCC", "http://w", []),
            "c": team("3.5 W", "", "RED ROCK #1", "http://v", ["Bea B"]),
            "d": team("3.5 W", "A", "RED ROCK", "http://u", ["Bea B"]),
        })
        self.assertEqual(sorted(t["name"] for t in out.values()), ["LTF #1", "RED ROCK"])

    def test_unsplit_flight_kept(self):
        out = self.run_crawl({"a": team("3.0 W", "", "DTC", "http://z", ["Ann A"])})
        self.assertEqual(len(out), 1)


if __name__ == "__main__":
    unittest.main()
