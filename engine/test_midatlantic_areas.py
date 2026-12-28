"""Virginia's and Maryland's area pickers (Shirin, 2026-12-28): flights and area playoffs name their area, and
site.js, the map data and the map's names match engine/midatlantic.py AREA_CODES."""
import json
import re
from pathlib import Path

from engine.build_site import STATE_AREAS, champ_area_code, state_flight_area
from engine.midatlantic import AREA_CODES, AREAS, area_code

ROOT = Path(__file__).resolve().parent.parent


def test_area_code():
    assert area_code("2026 RICHMOND Singles") == "RI"
    assert area_code("2026 NOVA Adult 18 & Over") == "NO"
    assert area_code("2026 Prince Georges Adult 40 & Over") == "PG"
    assert area_code("2026 Washington D.C. Adult 18 & Over") == ""  # DC is one area
    assert area_code("2026 Mid-Atlantic Tri-Level") == ""


def test_flight_and_playoff_areas():
    assert state_flight_area("VA", "2026 Richmond Combo Weekend", "A") == "RI"
    assert state_flight_area("MD", "2026 Howard Adult 18 & Over", "") == "HO"
    assert state_flight_area("DC", "2026 Washington D.C. Singles", "") == ""
    assert state_flight_area("SF", "2026 ADULT 18&Over", "Women's 4.0 - SF - 1") == "SF"
    assert champ_area_code("VA", {"area": "Richmond"}) == "RI"
    assert champ_area_code("SF", {"area": "SF - Finals"}) == "SF"
    assert champ_area_code("SF", {"area": ""}) == ""


def test_codes_cover_area_names():
    for st, codes in AREA_CODES.items():
        assert STATE_AREAS[st] == codes
        district = {"VA": "VIRGINIA", "MD": "MARYLAND"}[st]
        assert set(codes.values()) <= {v[1] for v in AREAS.values() if v[0] == district}


def test_site_js_and_map_match():
    js = (ROOT / "assets" / "site.js").read_text()
    m = re.search(r"var MA_AREAS = \{(.*?)\};", js, re.S)
    for st, codes in AREA_CODES.items():
        block = re.search(st.lower() + r": \{(.*?)\}", m.group(1), re.S).group(1)
        pairs = re.findall(r"(\w+): (?:'([^']+)'|\"([^\"]+)\")", block)
        assert {k: a or b for k, a, b in pairs} == codes
    data = json.loads((ROOT / "data" / "midatlantic_areas.json").read_text())
    mp = json.loads(re.search(r"window.TM_MAMAP=(\{.*\});", (ROOT / "assets" / "mamap.js").read_text()).group(1))
    for st, codes in AREA_CODES.items():
        assert set(data[st]["counties"]) == set(codes)
        assert mp[st.lower()]["names"] == codes
        assert set(mp[st.lower()]["main"]["a"]) == set(codes)
