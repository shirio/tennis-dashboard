"""Unit tests for merging per-state crawl files (engine/crawl_events.merge_crawls).

Run:
    python3 -m unittest engine.test_crawl_merge -v
"""
import unittest

from engine.crawl_events import join_same_slots, merge_crawls


class TestMergeCrawls(unittest.TestCase):
    def test_shared_records_merge_by_id_and_people_union_refs(self):
        nv = {"code": "nv", "year": 2026,
              "matches": {"m1": {"date": "1/1/2026"}, "m2": {"date": "2/1/2026"}},
              "teams": {"t1": {"name": "A"}},
              "people": {"p1": {"name": "Pat", "matches": [["m1", "#1 Doubles", "home"]], "teams": ["t1"]}}}
        ut = {"code": "ut", "year": 2026,
              "matches": {"m2": {"date": "2/1/2026"}, "m3": {"date": "3/1/2026"}},
              "teams": {"t2": {"name": "B"}},
              "people": {"p1": {"name": "Pat", "matches": [["m2", "#2 Doubles", "away"]], "teams": ["t2"]},
                         "p2": {"name": "Lee", "matches": [["m3", "#1 Singles", "home"]], "teams": ["t2"]}}}
        m = merge_crawls([nv, ut])
        self.assertEqual(sorted(m["matches"]), ["m1", "m2", "m3"])
        self.assertEqual(sorted(m["teams"]), ["t1", "t2"])
        self.assertEqual([r[0] for r in m["people"]["p1"]["matches"]], ["m1", "m2"])
        self.assertEqual(m["people"]["p1"]["teams"], ["t1", "t2"])
        self.assertEqual(m["states"], ["nv", "ut"])
        # inputs are not modified
        self.assertEqual(len(nv["people"]["p1"]["matches"]), 1)

    def test_duplicate_ref_not_doubled(self):
        a = {"code": "nv", "people": {"p": {"matches": [["m1", "#1", "home"]], "teams": []}}}
        b = {"code": "ut", "people": {"p": {"matches": [["m1", "#1", "home"]], "teams": []}}}
        self.assertEqual(len(merge_crawls([a, b])["people"]["p"]["matches"]), 1)


class TestRematch(unittest.TestCase):
    def test_same_pairs_twice_in_a_month_are_two_lines(self):
        from engine.crawl_events import crawl_events
        line = lambda: {"line": "#1 Doubles", "score": "6-2 6-4", "winner": "home"}
        crawl = {"matches": {"C1": {"date": "9/11/2026", "lines": [line()]},
                             "C2": {"date": "9/12/2026", "lines": [line()]}},
                 "people": {pid: {"name": nm, "area": "NEVADA",
                                  "matches": [["C1", "#1 Doubles", side], ["C2", "#1 Doubles", side]]}
                            for pid, nm, side in (("a", "Ann A", "home"), ("b", "Bea B", "home"),
                                                  ("c", "Cat C", "away"), ("d", "Dee D", "away"))}}
        events, _ = crawl_events(crawl, {}, [])
        self.assertEqual(len(events), 2)

    def test_mixed_matches_never_become_events(self):
        from engine.crawl_events import crawl_events
        line = lambda: {"line": "#1 Doubles", "score": "6-2 6-4", "winner": "home"}
        crawl = {"matches": {"C1": {"date": "9/11/2026", "league": "2026 Mixed 18 & Over", "lines": [line()]},
                             "C2": {"date": "9/12/2026", "flight": "6.0 Mixed", "lines": [line()]},
                             "C3": {"date": "9/13/2026", "league": "7.0 FLIGHT PLAYOFF",
                                    "level": "NEVADA - 2026 USTA MIXED LEAGUE 40 & OVER", "lines": [line()]},
                             "C4": {"date": "9/14/2026", "league": "2026 Adult 18 & Over", "lines": [line()]}},
                 "people": {pid: {"name": nm, "area": "NEVADA",
                                  "matches": [[c, "#1 Doubles", side] for c in ("C1", "C2", "C3", "C4")]}
                            for pid, nm, side in (("a", "Ann A", "home"), ("b", "Bea B", "home"),
                                                  ("c", "Cat C", "away"), ("d", "Dee D", "away"))}}
        events, _ = crawl_events(crawl, {}, [])
        self.assertEqual([e.match_id for e in events], ["C4"])


class TestJoinSameSlots(unittest.TestCase):
    """The same scorecard line resolved to different ids in two regions' files."""

    @staticmethod
    def crawl(people):
        return {"matches": {"C1": {"teams": ["T1", "T2"]}, "C2": {"teams": ["T1", "T3"]}, "L9": {"teams": ["T8", "T9"]}},
                "people": people, "identity_person": {"ann lee#T1": "x:a", "ann lee#T8": "x:a"}}

    def test_moves_to_the_tennislink_id_for_that_team_only(self):
        c = self.crawl({"x:a": {"name": "Ann Lee", "teams": ["T1", "T8"],
                                "matches": [["C1", "#1 Singles", "home"], ["C2", "#1 Singles", "home"], ["L9", "#1 Singles", "home"]]},
                        "real": {"name": "Ann Lee", "teams": ["T1"], "matches": [["C1", "#1 Singles", "home"]]}})
        join_same_slots(c)
        self.assertEqual([r[0] for r in c["people"]["real"]["matches"]], ["C1", "C2"])
        self.assertEqual([r[0] for r in c["people"]["x:a"]["matches"]], ["L9"])  # maybe a namesake: stays
        self.assertEqual(c["identity_person"], {"ann lee#T1": "real", "ann lee#T8": "x:a"})

    def test_two_tennislink_ids_and_partners_are_never_joined(self):
        slot = [["C1", "#1 Doubles", "home"]]
        c = self.crawl({"r1": {"name": "Ann Lee", "matches": list(slot)}, "r2": {"name": "Ann Lee", "matches": list(slot)},
                        "x:b": {"name": "Bea Lee", "matches": list(slot)}})
        self.assertEqual(join_same_slots(c), 0)
        self.assertEqual(len(c["people"]), 3)

    def test_two_unresolved_ids_keep_the_first(self):
        c = self.crawl({"x:b": {"name": "Ann Lee", "matches": [["C1", "#1 Singles", "home"]]},
                        "x:a": {"name": "Ann Lee", "matches": [["C1", "#1 Singles", "home"], ["C2", "#2 Singles", "home"]]}})
        self.assertEqual(join_same_slots(c), 1)
        self.assertEqual(len(c["people"]["x:b"]["matches"]), 2)

if __name__ == "__main__":
    unittest.main()


def test_tri_level_lines_relabeled_when_players_are_above_the_printed_level():
    from engine.crawl_events import fix_tri_level_lines
    lines = [{"line": "#1 Doubles", "level": "4.5"}, {"line": "#2 Doubles", "level": "4.0"},
             {"line": "#3 Doubles", "level": "3.5"}]
    people = {}
    for i, (line, lv) in enumerate([("#1 Doubles", "3.5 C")] * 4 + [("#2 Doubles", "4.0 C")] * 4
                                   + [("#3 Doubles", "4.5 C")] * 3 + [("#3 Doubles", "4.0 C")]):
        people[str(i)] = {"name": f"p{i}", "level": lv, "matches": [["M", line, "home"]]}
    crawl = {"matches": {"M": {"lines": lines}}, "people": people}
    assert fix_tri_level_lines(crawl) == 2
    assert [l["level"] for l in lines] == ["3.5", "4.0", "4.5"]
    assert lines[0]["printed_level"] == "4.5"
    assert fix_tri_level_lines(crawl) == 0        # already consistent: left alone


def test_tri_level_lines_respect_one_level_up_at_most():
    from engine.crawl_events import fix_tri_level_lines
    # Printed order breaks no "play down" rule, but has two 3.5s on the 4.5 line.
    lines = [{"line": "#1 Doubles", "level": "4.5"}, {"line": "#2 Doubles", "level": "4.0"},
             {"line": "#3 Doubles", "level": "3.5"}]
    people = {}
    for i, (line, lv) in enumerate([("#1 Doubles", "3.5 C")] * 2 + [("#1 Doubles", "3.0 C")] * 2
                                   + [("#2 Doubles", "4.0 C")] * 4 + [("#3 Doubles", "4.0 C")] * 4):
        people[str(i)] = {"name": f"p{i}", "level": lv, "matches": [["M", line, "home"]]}
    crawl = {"matches": {"M": {"lines": lines}}, "people": people}
    fix_tri_level_lines(crawl)
    assert [l["level"] for l in lines] == ["3.5", "4.0", "4.5"]
