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


def test_player_area_names(monkeypatch):
    from engine import build_directory as bd
    t = lambda lg, d="VIRGINIA", fl="A": {"league": lg, "district": d, "flight": fl}
    teams = {"1": t("2026 NOVA Adult 18 & Over"), "2": t("2026 NOVA Singles"), "3": t("2026 Fredericksburg Adult 40 & Over"),
             "4": t("2026 Washington D.C. Singles", "WASHINGTON D.C."), "5": t("2026 Mid-Atlantic Tri-Level"),
             "6": t("2026 ADULT 18&Over", "NO. CALIFORNIA", "Women's 4.0 - SF - 1")}
    people = {"a": {"teams": ["1", "2"]}, "b": {"teams": ["3", "1", "2"]}, "c": {"teams": ["4"]}, "d": {"teams": ["5"]}, "e": {"teams": ["6"]}}
    monkeypatch.setattr(bd, "_CRAWL", {"teams": teams, "people": people})
    monkeypatch.setattr(bd, "_AREA_NAMES_MEMO", {})
    f = bd._player_area_names
    assert f("a", "players/va/x.html") == (["NOVA"], "NO")
    assert f("b", "players/va/x.html") == (["NOVA", "Fredericksburg"], "")
    assert f("a", "players/md/x.html") == (["NOVA"], "")  # the pill stays Maryland
    assert f("c", "players/dc/x.html") == ([], "")
    assert f("a", "players/dc/x.html") == (["NOVA"], "")
    assert f("d", "players/va/x.html") == ([], "")
    assert f("e", "players/norcal/x.html") == (["San Francisco"], "SF")
    assert f("a", "players/nv/x.html") == ([], "")
    assert f(None, "players/va/x.html") == ([], "")
