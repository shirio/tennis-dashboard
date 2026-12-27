from engine import home_place as H


def _with(monkeypatch, homes):
    monkeypatch.setattr(H, "_homes", lambda: homes)


def test_home_state_comes_from_the_list_row(monkeypatch):
    _with(monkeypatch, {"a==": ("Alexandria", "VA")})
    p = {"history_url": "https://x/StatsAndStandings.aspx?t=T-0&par1=a%3d%3d&e=1"}
    assert H.city_state({"city": "Alexandria", "state": "Washington D.C."}, p) == "Alexandria, VA"
    # a page made from the crawl has no link of its own, only the player's TennisLink id
    assert H.city_state({"city": "Alexandria", "state": "Washington D.C.", "tl_pid": "a=="}, {}) == "Alexandria, VA"


def test_a_district_without_a_row_reads_as_its_state(monkeypatch):
    _with(monkeypatch, {})
    assert H.city_state({"city": "Pleasanton", "state": "SF"}, {}) == "Pleasanton, CA"
    assert H.city_state({"city": "Belmont", "state": "No. California"}, {}) == "Belmont, CA"
    assert H.city_state({"state": "Washington D.C."}, {}) == "DC"
    assert H.city_state({"city": "Las Vegas", "state": "NV"}, {}) == "Las Vegas, NV"
