"""
engine/test_directory.py

Unit tests for the Nevada directory: USTA results parsing, name matching,
year-to-year linking and record splits.

Run:
    python3 -m unittest engine.test_directory -v
"""
from __future__ import annotations

import unittest

from engine.build_directory import (
    compute_records, first_last_key, link_usta_to_db, link_years, match_key, rec_years, record_by_year,
)
from engine.ntrp_defs import RATING_TYPES, format_ntrp, parse_ntrp
from scrapers.ntrp_list import display_name, parse_results_html

RESULTS_HTML = """
<table><tr><td>NTRP Information for:</td></tr></table>
<table>
<tr><th>Name</th><th>Gender</th><th>City</th><th>State</th>
    <th>Year End Rating Level</th><th>Year End Rating Date</th><th>Rating Type</th></tr>
<tr><td><a href="PlayerHistory.aspx?id=1">Abatangelo, Elizabeth</a></td><td>F</td>
    <td>Las Vegas</td><td>NV</td><td>3.0</td><td>12/31/2025</td><td>C</td></tr>
<tr><td><a href="PlayerHistory.aspx?id=2">AKERMAN, ELAN</a></td><td>M</td>
    <td>Henderson</td><td>NV</td><td>3.5</td><td>2/27/2026</td><td>S</td></tr>
<tr><td><a href="PlayerHistory.aspx?id=3">Afualo, Ui</a></td><td>F</td>
    <td>St George</td><td>UT</td><td>4.0</td><td>12/31/2025</td><td>C</td></tr>
</table>
"""


class ParseTest(unittest.TestCase):
    def test_parse_results(self):
        rows = parse_results_html(RESULTS_HTML)
        self.assertEqual(len(rows), 3)
        r = rows[0]
        self.assertEqual(r["name"], "Elizabeth Abatangelo")
        self.assertEqual((r["gender"], r["city"], r["state"]), ("F", "Las Vegas", "NV"))
        self.assertEqual((r["level"], r["rating_type"], r["rating_date"]), ("3.0", "C", "12/31/2025"))
        self.assertTrue(r["history_url"].endswith("/NTRP/PlayerHistory.aspx?id=1"))
        self.assertEqual(rows[1]["name"], "Elan Akerman")
        self.assertEqual(rows[2]["state"], "UT")   # out-of-state players are kept

    def test_display_name(self):
        self.assertEqual(display_name("Allen,  Maria"), "Maria Allen")
        self.assertEqual(display_name("Shi L Oskooi"), "Shi L Oskooi")


class DefsTest(unittest.TestCase):
    def test_rating_types(self):
        self.assertEqual(set(RATING_TYPES), set("SACDEMT"))

    def test_parse_format(self):
        self.assertEqual(parse_ntrp("3.0 C"), (3.0, "C"))
        self.assertEqual(parse_ntrp("2.5"), (2.5, None))
        self.assertEqual(parse_ntrp(None), (None, None))
        self.assertEqual(format_ntrp(3.5, "S"), "3.5 S")
        self.assertEqual(format_ntrp(None, "C"), "")


class MatchTest(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(match_key("Mary-Ann  O'Neil"), "mary ann oneil")
        self.assertEqual(first_last_key("Shi L Oskooi"), "shi oskooi")

    def test_link_unique_only(self):
        db = [{"id": "a", "name": "Shi L Oskooi"}, {"id": "b", "name": "Kim Lee"},
              {"id": "c", "name": "Kim Lee"}, {"id": "d", "name": "Pat Smith"}]
        usta = [{"name": "Shi Oskooi", "gender": "F"},     # middle initial missing -> fallback
                {"name": "Kim Lee", "gender": "F"},        # ambiguous in db -> unlinked
                {"name": "Pat Smith", "gender": "M"},      # db is women-only -> unlinked
                {"name": "Nobody Here", "gender": "F"}]
        links = link_usta_to_db(usta, db)
        self.assertEqual({i: p["id"] for i, p in links.items()}, {0: "a"})

    def test_link_years(self):
        a = [{"name": "Kim Lee", "city": "Reno", "gender": "F"},
             {"name": "Kim Lee", "city": "Las Vegas", "gender": "F"}]
        b = [{"name": "Kim Lee", "city": "Las Vegas", "gender": "F", "level": 3.5}]
        self.assertEqual(link_years(a, b), {1: b[0]})


class RecordsTest(unittest.TestCase):
    def test_splits(self):
        h = [
            {"date": "3/14/2026", "div": "3.0", "line": "1# Singles", "won": True},
            {"date": "3/21/2026", "div": "3.0", "line": "1# Doubles", "won": False},
            {"date": "4/11/2026", "div": "3.5", "line": "2# Doubles", "won": True},
            {"date": "5/9/2026", "div": "3.0", "line": "2# Singles", "won": True, "wko": True},
            {"date": "5/9/2025", "div": "3.5", "line": "1# Singles", "won": False},
        ]
        r = compute_records(h)
        self.assertEqual(r["overall"], [2, 2])                 # default excluded
        self.assertEqual(dict(r["by_year"]), {"2026": [2, 1], "2025": [0, 1]})
        self.assertEqual(r["by_div"]["3.0"], [1, 1])
        self.assertEqual(r["by_div_type"][("3.0", "singles")], [1, 0])
        self.assertEqual(r["singles"], [1, 1])
        self.assertEqual(r["doubles_by_div"]["3.5"], [1, 0])



class RecordColumnTest(unittest.TestCase):
    def test_seasons_per_state(self):
        self.assertEqual(rec_years("NV"), [2024, 2025, 2026])
        self.assertEqual(rec_years("CO"), [2026])

    def test_record_by_year(self):
        hist = [{"date": "3/1/2024", "won": True}, {"date": "4/1/2024", "won": False},
                {"date": "5/1/2026", "won": True}, {"date": "6/1/2026", "won": True, "wko": True},
                {"date": "7/1/2023", "won": True}]
        self.assertEqual(record_by_year(hist, [2024, 2025, 2026]), [[1, 1, 0, 0], None, [1, 0, 0, 0]])
        self.assertEqual(record_by_year(hist, [2026]), [[1, 0, 0, 0]])
        self.assertIsNone(record_by_year(hist[4:], [2026]))

    def test_record_counts_the_mixed_part(self):
        # [wins, losses, mixed wins, mixed losses]: the "Mixed only" / "No mixed" picks need the last two
        hist = [{"date": "5/1/2026", "won": True}, {"date": "5/8/2026", "won": True, "mixed": True},
                {"date": "5/9/2026", "won": False, "mixed": True}]
        self.assertEqual(record_by_year(hist, [2026]), [[2, 1, 1, 1]])

if __name__ == "__main__":
    unittest.main()


class CrawlPageYearsTest(unittest.TestCase):
    def test_list_rating_lands_on_the_season_it_rates(self):
        from engine import build_directory as B
        saved = dict(B._TL_YEAR)
        try:
            B._TL_YEAR.clear()
            B._TL_YEAR.update({2024: {"x": {"level": 2.5}}, 2025: {"x": {"level": 2.5}}, 2026: {}})
            for y in B.DIR_YEARS:
                B._TL_YEAR.setdefault(y, {})
            by = B._crawl_page_years("x", {"level": "2.5", "rating_type": "C", "rating_date": "12/31/2024"}, "Nobody Here")
            self.assertEqual(by[2024], {"level": 2.5})
            self.assertEqual((by[2025]["level"], by[2025]["rating_type"]), ("2.5", "C"))
            self.assertEqual(by[2026], {})
        finally:
            B._TL_YEAR.clear()
            B._TL_YEAR.update(saved)


def test_first_season_s_needs_covered_area():
    import engine.build_directory as B
    by = B._crawl_page_years(None, None, "Nobody Here", B.YEAR_FROM + 1)
    assert all(v.get("rating_type") != "S" for v in by.values())
    assert B._area_first_year("NEVADA") == B.CRAWL_FIRST_YEAR
    assert B._area_first_year("NOWHERE") == B.YEAR_FROM + 1


def test_list_only_player_row_reads_own_list_date(monkeypatch):
    """A list-only page's row dates its appeal from the player's own newest list entry (it crashed the build when it
    came first, and took the previous player's date otherwise)."""
    from engine import build_directory as BD
    from engine import crawl_events
    person = {"name": "Pat Example", "tl_pid": "pat=="}
    monkeypatch.setattr(BD, "_LIST_PEOPLE", {"pat": person})
    monkeypatch.setattr(BD, "_PAST_PEOPLE", {})
    monkeypatch.setattr(BD, "_newest_lists", lambda: {
        "pat==": {"level": "3.5", "rating_type": "A", "rating_date": "12/31/2025", "gender": "F"}})
    monkeypatch.setattr(BD, "_tl_year_levels", lambda y: {})
    monkeypatch.setattr(crawl_events, "load_crawl", lambda y: {})
    pages = {"md/pat-example": {"info": {"years": [(2026, 3.5, "A")]}}}
    rows = BD._unlisted_dir_rows("MD", set(), pages, {"pat": "md/pat-example"}, {}, {}, {})
    row = next(r for r in rows if r[0] == "Pat Example")
    assert row[4][BD.DIR_YEARS.index(2026)] == 3.5


def test_home_bumped_counts_match_players(monkeypatch):
    """Home's "Bumped" panel reads the Players rows: a D counts from the D, a self-rate isn't a bump, and an appeal is
    undone (Shirin, 2026-12-31: Sheel Galliara, 2.5 then 4.0 D, was a triple bump there)."""
    from engine import build_directory as BD
    n = len(BD.DIR_YEARS)

    def row(name, a, at, b, bt, ap=None):
        return [name, "F", None, None, [None] * (n - 2) + [a, b], [None] * (n - 2) + [at, bt], None, None, None, [None] * (n - 1) + [ap]]
    rows = [row("Dq Held", 4.0, "D", 4.0, "C"), row("Self Rated", 4.5, None, 5.5, "S"), row("One Up", 3.0, "C", 3.5, "C"),
            row("Two Up", 2.5, "", 3.5, "C"), row("Appealed Down", 3.0, "C", 3.0, "A", ["↓", 1, ""]),
            row("Appealed Up", 3.0, "C", 3.5, "A", ["↑", 1, ""]), row("One Down", 4.0, "C", 3.5, "C")]
    y, out = BD._bumped_rows(rows)
    assert y == BD.DIR_YEARS[-1]
    assert [(b[3], b[2]) for b in out] == [("Two Up", 2), ("One Up", 1), ("Appealed Down", 1), ("One Down", -1)]
