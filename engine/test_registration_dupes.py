"""Registration teams (data/tl_rosters_<year>_<st>.json) list each team once, even when TennisLink split a flight
into subflights and the crawl file still holds the pre-split copy (2026-12-16: every NV team showed twice).

Run:
    python3 -m unittest engine.test_registration_dupes -v
"""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from engine import build_site


def team(flight, sub, name, url, roster):
    return {"league": "2027 L", "flight": flight, "subflight": sub, "name": name, "url": url,
            "captain": "Marilyn Fenn", "roster": [{"name": n, "ntrp": "3.5"} for n in roster]}


class TestRegistrationDupes(unittest.TestCase):
    def run_crawl(self, teams, cal=None, today=None):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "tl_rosters_2027_nv.json").write_text(json.dumps({"teams": teams}))
            if cal:
                Path(d, "schedule").mkdir()
                Path(d, "schedule", "nv-2027.json").write_text(json.dumps(cal))
            with mock.patch.object(build_site, "DATA_DIR", Path(d)):
                return build_site.registration_crawl(2027, {}, today=today)["teams"]

    def test_pre_split_copy_dropped(self):
        out = self.run_crawl({
            "a": team("3.5 W", "", "LTF #1", "", ["Ann A", "Bea B"]),
            "b": team("3.5 W", "A", "LTF #1", "http://x", ["Ann A", "Bea B", "Cy C"]),
            "c": team("3.5 W", "", "EMPTY", "", []),
            "d": team("3.5 W", "A", "EMPTY", "http://y", []),
        })
        self.assertEqual(sorted(t["name"] for t in out.values()), ["EMPTY", "LTF #1"])
        self.assertTrue(all(t["flight"] == "3.5 W / A" for t in out.values()))

    def test_empty_teams_go_after_deadline(self):
        teams = {
            "a": team("3.5 W", "A", "LTF #1", "http://x", ["Ann A"]),
            "b": team("3.5 W", "", "LVCC", "http://w", []),
            "c": team("3.0 M", "", "DTC", "http://v", []),
        }
        for t in teams.values():
            t["league_dates"] = "01/02/2027 - 03/10/2027"
        cal = {"leagues": [{"season": "winter", "tag": "40+", "deadline": "2026-12-15", "start": "2027-01-02"},
                           {"season": "winter", "tag": "40+", "deadline": "2026-12-18", "start": "2027-01-03"}]}
        for t in teams.values():
            t["league"] = "2027 USTA ADULT LEAGUE 40 & OVER"
        before = self.run_crawl(teams, cal, date(2026, 12, 15))
        after = self.run_crawl(teams, cal, date(2026, 12, 16))
        self.assertEqual(len(before), 3)
        self.assertEqual([t["name"] for t in after.values()], ["LTF #1"])

    def test_unsplit_flight_kept(self):
        out = self.run_crawl({"a": team("3.0 W", "", "DTC", "http://z", ["Ann A"])})
        self.assertEqual(len(out), 1)


if __name__ == "__main__":
    unittest.main()
