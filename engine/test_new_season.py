"""A new season's first results: read next to its registration, joined to last season for shIQ."""
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from engine import build_site, crawl_events, player_page

LG, LG2 = "2027 USTA ADULT LEAGUE 40 & OVER", "2027 USTA ADULT LEAGUE 65 & OVER"
F, F2 = "3.5 WOMEN- 40 & OVER", "7.0 WOMEN- 65 & OVER"


def tid(name, lg=LG, fl=F):
    return f"NEVADA|{lg}|{fl}|{name}"


def team(name, cap, lg=LG, fl=F, **kw):
    return {"kind": "league", "name": name, "captain": cap, "league": lg, "flight": fl, "roster": [], **kw}


def match(day, a, b, won=None, **kw):
    lines = [{"line": "#1 Doubles", "winner": won, "players_home": ["A"], "players_away": ["B"]}] if won else []
    return {"date": day, "teams": [a, b], "kind": "league", "lines": lines, **kw}


class MergeRegistration(unittest.TestCase):
    def setUp(self):
        a, b, c = tid("ACES"), tid("BATS"), tid("CATS")
        self.crawl = {
            "teams": {a: team("ACES", "Ann Ash"), b: team("BATS", "Bea Bow")},
            "matches": {"L1": match("1/2/2027", a, b, "home"), "L2": match("1/9/2027", b, a)},
            "people": {"p1": {"name": "Ann Ash", "level": "3.5"}}, "identity_person": {"ann ash#" + a: "p1"}}
        ra, rb, rc = (tid(n, fl=F + " / A") for n in ("ACES", "BEES", "CATS"))
        s, t = tid("SAGES", LG2, F2), tid("TITANS", LG2, F2)
        self.reg = {
            "teams": {ra: team("ACES", "Ann Ash", facility="Club"), rb: team("BEES", "Bea Bow"),
                      rc: team("CATS", "Cat Coe"), s: team("SAGES", "Sue Sun", LG2, F2),
                      t: team("TITANS", "Tia Tan", LG2, F2)},
            "matches": {"L1": match("1/2/2027", ra, rb, time="9:00 AM"), "L2": match("1/9/2027", ra, rb),
                        "L3": match("1/16/2027", ra, rc, time="9:00 AM"), "L9": match("1/6/2027", s, t)},
            "people": {"p1": {"name": "Ann Ash", "level": "3.0", "matches": [1]},
                       "p2": {"name": "Sue Sun", "level": "4.0", "matches": [1, 2], "teams": ["old"]}},
            "identity_person": {"ann ash#" + ra: "p1", "sue sun#" + s: "p2"}}
        self.c, self.s, self.t = c, s, t
        self.out = build_site.merge_registration(self.crawl, self.reg)

    def test_a_flight_with_results_keeps_one_copy_of_each_team(self):
        # BATS signed up as BEES: same captain, same flight, so the registration copy goes
        names = sorted(t["name"] for t in self.out["teams"].values())
        self.assertEqual(names, ["ACES", "BATS", "CATS", "SAGES", "TITANS"])
        self.assertEqual(self.out["teams"][tid("ACES")]["facility"], "Club")

    def test_only_flights_without_a_result_are_still_forming(self):
        self.assertEqual(self.out["forming"], {self.s, self.t})

    def test_schedules_keep_their_match_ids_and_times(self):
        ms = self.out["matches"]
        self.assertEqual(ms["L1"]["lines"][0]["winner"], "home")
        self.assertEqual(ms["L3"]["teams"], [tid("ACES"), self.c])
        self.assertEqual(ms["L3"]["time"], "9:00 AM")
        self.assertIn("L9", ms)

    def test_people(self):
        self.assertEqual(self.out["people"]["p1"]["level"], "3.5")
        self.assertEqual(self.out["people"]["p2"]["matches"], [])   # last season's matches aren't this season's
        self.assertEqual(self.out["forming_people"], {"p2"})
        self.assertEqual(self.out["identity_person"]["sue sun#" + self.s], "p2")

    def test_inputs_are_not_changed(self):
        self.assertEqual(len(self.crawl["teams"]), 2)
        self.assertEqual(self.reg["people"]["p2"]["matches"], [1, 2])
        self.assertNotIn("facility", self.crawl["teams"][tid("ACES")])


class RatedCrawl(unittest.TestCase):
    def crawls(self, lines27):
        c26 = {"year": 2026, "matches": {"L1": match("12/1/2026", "a", "b", "home")}, "teams": {},
               "people": {"p1": {"name": "Ann", "level": "3.0", "matches": [["L1", "#1 Doubles", "home"]]}}}
        c27 = {"year": 2027, "matches": {"L5": match("1/2/2027", "a", "b", lines27)}, "teams": {},
               "people": {"p1": {"name": "Ann", "level": "3.5", "matches": [["L5", "#1 Doubles", "home"]]}}}
        return {2026: c26, 2027: c27}

    def rated(self, lines27):
        cs = self.crawls(lines27)
        with mock.patch.object(crawl_events, "load_crawl", cs.get), \
                mock.patch.object(crawl_events, "crawl_years", lambda: [2024, 2025, 2026, 2027]):
            return cs, crawl_events.load_rated_crawl(2026)

    def test_schedules_alone_change_nothing(self):
        cs, out = self.rated(None)
        self.assertIs(out, cs[2026])

    def test_results_run_on_from_last_season(self):
        cs, out = self.rated("home")
        self.assertEqual(set(out["matches"]), {"L1", "L5"})
        self.assertEqual(out["people"]["p1"]["level"], "3.0")     # the level they started 2026 at
        self.assertEqual(set(cs[2026]["matches"]), {"L1"})        # shared crawls stay as they were


class PastYearMixed(unittest.TestCase):
    def test_counts_across_new_year(self):
        d = lambda n: (date.today() - timedelta(days=n)).strftime("%m/%d/%Y")
        rows = [{"date": d(n)} for n in (5, 200, 364, 400)]
        with mock.patch.object(player_page, "_row_mixed", lambda r: True):
            self.assertEqual(player_page._past_year_mixed(rows), 3)


class AddRegisteredTeams(unittest.TestCase):
    def test_teams_join_once_their_league_starts(self):
        try:
            from scrapers import tl_update
        except ImportError:
            self.skipTest("playwright isn't installed")

        def t(name, lg, fl, start, **kw):
            return {"name": name, "league": lg, "flight": fl, "url": "u", "league_dates": start, "captain": "C",
                    "roster": [{"name": "Ann Ash", "ntrp": "3.5S"}], **kw}
        reg = {"teams": {"1": t("ACES", LG, F, "", subflight="A"), "2": t("HOLDING", LG, F, ""),
                         "3": t("NOURL", LG, F, "", url=None), "4": t("SAGES", LG2, F2, "")}}
        d = {"teams": {}, "matches": {}, "_progress": {}}
        started = lambda reg, lg, today: lg == LG
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(tl_update, "league_started", started):
            (Path(tmp) / "tl_rosters_2027_nv.json").write_text(json.dumps(reg))
            args = (d, "NEVADA", 2027, date(2027, 1, 4), Path(tmp))
            self.assertEqual(tl_update.add_registered_teams(*args), [tid("ACES")])
            self.assertEqual(tl_update.add_registered_teams(*args), [])
        got = d["teams"][tid("ACES")]
        self.assertEqual((got["flight"], got["roster"]), (F + " / A", [{"name": "Ann Ash", "ntrp": "3.5S"}]))


if __name__ == "__main__":
    unittest.main()
