"""
scrapers/test_gender_lines_scorecard.py

18-39 leagues (e.g. Colorado 18-39, Prince George's 18-39) label lines by gender,
type first: "Female Singles #1", "Male Doubles #1", "Mixed Doubles #1". The parser
used to look only for "#1 Singles" / "1# Singles" and read no lines at all.
Each such line now gets the label "1# Singles (Female)" (still S1 / a singles line).

Run:
    python3 -m unittest scrapers.test_gender_lines_scorecard -v
"""
from __future__ import annotations

import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

# Shaped like TennisLink's 18-39 card (match 1011987597): three lines, winner by checkmark.
SCORECARD = """
<html><body>
<div>GPTC GREEN (Home Team)</div>
<div>DTC GREEN (Visiting Team)</div>
<table>
<tr><td>Female Singles #1<br>6:00 pm</td>
    <td>Aly Pacetti<br>Completed</td>
    <td>Vs.</td>
    <td>Rebecca Shay<img id="ctl00_mainContent_rptScoreCard_ctl00_imgVisitorPlayer" src="/images/mark.gif" width="16" height="16"></td>
    <td>6-4<br>6-1</td></tr>
<tr><td>Male Singles #1<br>6:00 pm</td>
    <td>Sam Home<img id="ctl00_mainContent_rptScoreCard_ctl01_imgHomePlayer" src="/images/mark.gif" width="16" height="16"><br>Completed</td>
    <td>Vs.</td>
    <td>Max Away</td>
    <td>7-5<br>6-1</td></tr>
<tr><td>Mixed Doubles #1<br>6:00 pm</td>
    <td>Clair Kettler<br>Chelsea White<br>Completed</td>
    <td>Vs.</td>
    <td>Inqu Neuenschwander<br>Erica Achatz<img id="ctl00_mainContent_rptScoreCard_ctl02_imgVisitorPlayer" src="/images/mark.gif" width="16" height="16"></td>
    <td>6-1<br>3-6<br>1-0</td></tr>
</table>
<div>TOTAL TEAM SCORE</div>
</body></html>
"""


@unittest.skipIf(sync_playwright is None, "playwright not installed")
class GenderLinesScorecardTest(unittest.TestCase):
    def test_gender_labelled_lines_are_read(self):
        from scrapers.scrape_tennislink import _parse_match_detail_page
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.set_content(SCORECARD)
            lines = _parse_match_detail_page(page)
            browser.close()
        self.assertEqual([ln["line"] for ln in lines],
                         ["1# Singles (Female)", "1# Singles (Male)", "1# Doubles (Mixed)"])
        self.assertEqual([ln["result"] for ln in lines], ["away", "home", "away"])
        self.assertEqual(lines[0]["players_home"], "Aly Pacetti")
        self.assertEqual(lines[0]["players_away"], "Rebecca Shay")
        self.assertEqual(lines[2]["players_away"], "Inqu Neuenschwander / Erica Achatz")
        self.assertEqual(lines[2]["score"], "6-1 3-6 1-0")


if __name__ == "__main__":
    unittest.main()
