"""NorCal areas (Shirin, 2026-12-17): flights name their area; site.js's names match data/norcal_areas.json."""
import json
import re
from pathlib import Path

from engine.build_site import NC_AREAS, flight_area

ROOT = Path(__file__).resolve().parent.parent


def test_flight_area():
    assert flight_area("2026 ADULT 18&Over", "Women's 4.0 - SF - 1") == "SF"
    assert flight_area("2026 COMBO", "MP") == "MP"
    assert flight_area("2026 ADULT 18&Over", "Women's 3.0 - MA - 2") == "MA"
    assert flight_area("2026 COMBO", "Diablo North Flight 1") == "DN"
    assert flight_area("2026 ADULT 40&Over - Reno", "Women's 3.5") == "RT"
    assert flight_area("2026 Tri-Level 3.0/3.5/4.0", "Women") == ""
    assert flight_area("2026 MIXED 65&Over", "65&Over MX7.0") == ""


def test_site_js_names_match_data():
    js = (ROOT / "assets" / "site.js").read_text()
    m = re.search(r"var NC_AREAS = (\{.*?\});", js, re.S)
    names = dict(re.findall(r"(\w+): '([^']+)'", m.group(1)))
    assert names == NC_AREAS
    assert json.loads((ROOT / "data" / "norcal_areas.json").read_text())["names"] == NC_AREAS
