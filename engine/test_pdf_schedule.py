"""Matches from a flight's schedule PDF show until TennisLink posts them, and never twice (Shirin, 2026-12-22)."""
from engine import build_site as bs

LG, FL = "2027 USTA MIXED LEAGUE 40 & OVER", "MIXED 7.0- 40 & OVER / A"


def _setup():
    names = ("DTC #1", "DTC #3", "ALL IN", "SPANISH TRAIL", "DESERT PALM #1", "LIFE TIME FITNESS/GV")
    teams = {n: {"name": n} for n in names}
    return teams, {("NEVADA", LG, FL, bs.norm_name(n)): n for n in teams}


def _pdf(crawled):
    teams, alias = _setup()
    return bs.registration_schedule(crawled + bs.pdf_schedule(2027, crawled, alias), alias, teams, 2027)


def test_pdf_match_shows_with_home_and_time():
    m = [x for x in _pdf([]).values() if x["date"] == "1/3/2027"]
    assert len(m) == 3 and len(_pdf([])) == 30
    assert (m[0]["home"], m[0]["away"], m[0]["time"]) == ("DTC #1", "DTC #3", "12pm")


def test_crawled_copy_wins_even_on_a_new_date():
    row = {"date": "1/5/2027", "opponent": "DTC #3", "home": True, "time": "6:00 PM", "match_id": "1012436394"}
    ds = [x["date"] for x in _pdf([("NEVADA", LG, FL, "DTC #1", [row])]).values()
          if {x["home"], x["away"]} == {"DTC #1", "DTC #3"}]
    assert ds.count("1/5/2027") == 1 and "1/3/2027" not in ds


def test_a_level_with_one_real_time_keeps_it():
    fl = "MIXED 8.0- 40 & OVER"
    teams = {n: {"name": n} for n in ("TPC", "DTC #1")}
    row = {"date": "1/3/2027", "opponent": "DTC #1", "home": True, "time": "2:00 PM", "match_id": "9"}
    for league, want in ((LG, "3pm"), ("2027 USTA ADULT LEAGUE 40 & OVER", "TBD")):
        alias = {("NEVADA", league, fl, bs.norm_name(n)): n for n in teams}
        m = bs.registration_schedule([("NEVADA", league, fl, "TPC", [row])], alias, teams, 2027)
        assert [x["time"] for x in m.values()] == [want]


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
