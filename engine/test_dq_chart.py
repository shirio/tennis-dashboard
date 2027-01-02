"""A mid-season disqualification on the ratings chart: 2.5s, 3.0d, 3.0c (Shirin, 2026-12-28)."""
from engine.build_directory import _dq_steps
from engine.player_page import _yr_row


def test_dq_steps():
    s = {"level": 2.5, "rating_type": "S"}
    by_year = {2024: {"level": 3.0, "rating_type": "D"},  # presumed, may be an appeal: no step
               2025: {"level": 3.0, "rating_type": "D", "from": s, "changed": "3/31/2025"},
               2026: {"level": 4.0, "rating_type": "D", "from": s, "changed": "7/2026"},
               2027: {"level": 4.0, "rating_type": "C"}}
    assert _dq_steps(by_year) == {2025: [2.5, "S", 0.25], 2026: [2.5, "S", 0.54]}
    assert _dq_steps({2026: {"level": 3.0, "rating_type": "D", "from": s}}) == {2026: [2.5, "S", 0.5]}


def test_yr_row():
    info = {"ap": {2025: "d"}, "dq": {2026: [2.5, "S", 0.25]}}
    assert _yr_row(info, (2024, 3.0, "C")) == [2024, 3.0, "C"]
    assert _yr_row(info, (2025, 3.0, "A")) == [2025, 3.0, "A", "d"]
    assert _yr_row(info, (2026, 3.0, "D")) == [2026, 3.0, "D", None, [2.5, "S", 0.25]]


def test_matches_show_the_d_all_year(monkeypatch):
    from engine import build_site as bs
    monkeypatch.setattr(bs, "_dq_fixes", lambda: {("a/b==", 2026): "4.0d"})
    p = {"level": "2.5", "ntrp": "2.5", "history_url": "https://x/y.aspx?t=T-0&par1=a%2fb%3d%3d&e=1"}
    assert bs.season_level(p, 2026) == "4.0d"
    assert bs.season_level({"level": "2.5", "ntrp": "2.5", "tl_pid": "a/b=="}, 2026) == "4.0d"
    assert bs.season_level(p, 2025) != "4.0d"


def test_mid_year_appeals_and_self_rates_step(monkeypatch):
    """Shirin, 2026-12-30: an A or S that came after matches at another level that year shows both on the chart."""
    from engine import build_directory as BD, crawl_events as C
    y = BD.YEAR_FROM

    def steps(letter, date, rows, tagged=False):
        crawl = {"people": {"p": {"name": "A B", "tl_pid": "x", "matches": [[str(i), "#1 Doubles", "home"] for i in range(len(rows))]}},
                 "teams": {f"t{i}": {"name": f"T{i}", "roster": [{"name": "A B", "ntrp": lv}]} for i, (_, lv) in enumerate(rows)},
                 "matches": {str(i): {"date": f"{d}/{y}", "home": f"T{i}", "teams": [f"t{i}"]} for i, (d, _) in enumerate(rows)}}
        monkeypatch.setattr(C, "load_crawl", lambda year: crawl)
        monkeypatch.setattr(BD, "_load", lambda f, d: [{"rating_type": letter, "level": "3.0", "rating_date": date,
                                                        "history_url": "z?par1=x"}] if "ntrp_nv" in str(f) else d)
        monkeypatch.setattr(BD, "_dq_marked", lambda year: frozenset({"x"}) if tagged else frozenset())
        BD._as_rated.cache_clear()
        BD._as_changes.cache_clear()
        BD._as_steps.cache_clear()
        return BD._as_steps(y).get("x")
    prior = f"12/31/{y - 1}"
    assert steps("A", prior, [("4/10", "2.5"), ("7/1", "3")]) == [2.5, "", 0.5, 3.0, "A"]   # first match at 3.0
    assert steps("S", f"6/16/{y}", [("4/10", "2.5")]) == [2.5, "S", 0.46, 3.0, "S"]          # the rating's own date
    assert steps("A", prior, [("4/10", "2.5")]) == [2.5, "", 0.28, 3.0, "A"]                 # appealed after the last match
    assert steps("S", f"2/22/{y}", [("4/10", "2.5")]) is None                                # re-rated before playing
    assert steps("S", f"2/22/{y}", [("4/10", "3.5")]) == [3.5, "S", 0.28, 3.0, "S"]          # lowered after joining
    assert steps("S", prior, [("4/10", "3"), ("5/1", "2.5")]) is None                        # already at 3.0
    assert steps("A", prior, [("4/10", "3")]) is None
    # Adam Walter: re-rated, then marked (DQ) on a team he had joined at the old level
    assert steps("S", f"2/22/{y}", [("4/10", "2.5")], tagged=True) == [2.5, "S", 0.14, 3.0, "S"] and BD._dq_rated(y) == set()
    BD._as_rated.cache_clear()
    BD._as_changes.cache_clear()
    BD._as_steps.cache_clear()
    monkeypatch.setattr(BD, "_overrides_by_id", lambda: {})
    monkeypatch.setattr(BD, "_as_steps", lambda year: {"x": [2.5, "", 0.5, 3.0, "A"]})
    assert BD._mid_steps({y: {"level": 2.5}}, "x") == {y: [2.5, "", 0.5, 3.0, "A"]}
    assert BD._mid_steps({y: {"level": 3.0, "rating_type": "D"}}, "x") == {}
    assert _yr_row({"ap": {y: "u"}, "dq": {y: [2.5, "", 0.5, 3.0, "A"]}}, (y, 2.5, None)) == [y, 3.0, "A", None, [2.5, "", 0.5]]


def test_every_d_has_a_starting_point(monkeypatch):
    """Shirin, 2026-12-30: Juan Pablo Gonzalez's chart opened at 5.0d; it starts at the level before the D."""
    from engine import build_directory as BD, crawl_events as C
    y = BD.YEAR_FROM

    def step(rosters, level=5.0, tagged=True, dated=None):
        ln = [{"line": "#1 Doubles", "players_home": ["A B", "C D"], "players_away": [], "marks": {"A B": "DQ*"} if tagged and i == 0 else {}}
              for i in range(len(rosters))]
        crawl = {"people": {"p": {"name": "A B", "tl_pid": "x", "matches": [[str(i), "#1 Doubles", "home"] for i in range(len(rosters))]}},
                 "teams": {f"t{i}": {"name": f"T{i}", "roster": [{"name": "A B", "ntrp": lv}]} for i, (_, _, lv) in enumerate(rosters)},
                 "matches": {str(i): {"date": f"{d}/{y}", "home": f"T{i}", "flight": fl, "teams": [f"t{i}"], "lines": [ln[i]]}
                             for i, (d, fl, _) in enumerate(rosters)}}
        monkeypatch.setattr(C, "load_crawl", lambda year: crawl)
        monkeypatch.setattr(BD, "_dq_marked", lambda year: frozenset({"x"}) if tagged else frozenset())
        monkeypatch.setattr(BD, "_mid_season_rows", lambda year: {"x": {"level": level, "rating_date": dated}} if dated else {})
        monkeypatch.setattr(BD, "_as_rated", lambda year: {})
        BD._mid_season_c.cache_clear()
        BD._dq_before.cache_clear()
        return BD._d_start(y, {"level": level, "rating_type": "D"}, "x")
    try:
        assert step([("2/28", "Men's 4.5", "4.5"), ("9/7", "Combo 9.5", "5.0")]) == [4.5, "", 0.16]
        assert step([("6/14", "Men's 4.5", "5.0")]) == [4.5, "", 0.45]                       # roster read after the DQ: the team's level
        assert step([("6/14", "Men's 4.5", "4.0")]) == [4.0, "", 0.45]                       # was playing up
        assert step([("4/10", "Men's 4.5", "4.5")], tagged=False, dated=f"5/15/{y}") == [4.5, "", 0.37]
        assert step([("4/10", "Men's 4.5", "4.5")], tagged=False) is None                    # presumed: no step
        assert BD._d_start(y, {"level": 5.0, "rating_type": "C"}, "x") is None
    finally:
        BD._mid_season_c.cache_clear()
        BD._dq_before.cache_clear()


def test_a_first_season_d_started_as_a_self_rate(monkeypatch):
    """Shirin, 2026-12-30: with no rating before it, the level before a D was an S, where we'd have seen an earlier one."""
    from engine import build_directory as BD
    y = BD.YEAR_FROM
    monkeypatch.setattr(BD, "_as_steps", lambda year: {})
    monkeypatch.setattr(BD, "_overrides_by_id", lambda: {})
    monkeypatch.setattr(BD, "_dq_before", lambda year: {"x": ([4.0], 4.0, 0.38)})
    now, before = {"level": 4.5, "rating_type": "D"}, {"level": 4.0}
    assert BD._mid_steps({y - 1: {}, y: now}, "x", y - 1)[y] == [4.0, "S", 0.38]
    assert BD._mid_steps({y - 1: before, y: now}, "x", y - 1)[y] == [4.0, "", 0.38]
    assert BD._mid_steps({y - 1: {}, y: now}, "x", y)[y] == [4.0, "", 0.38]    # our data starts this season


def test_unmarked_matches_prove_a_lower_self_rate(monkeypatch):
    """Freddie Provenzano, 3.0 S on USTA's list and every roster, played 6.0 mixed with a 3.5 C, unmarked: a 2.5 then
    (Shirin, 2027-01-01: "someone HAS to have been a certain level or else those matches would've been dqed")."""
    from engine import build_directory as BD
    from engine import crawl_events
    url = "x?par1={}&e=1"
    lvl = {"Free": "3.0", "Mate": "3.5", "Once": "3.0", "Mark": "3.0", "Open": "3.0"}
    team = {"name": "T", "roster": [{"name": n, "ntrp": v} for n, v in lvl.items()]}
    ms, mine = {}, {n: [] for n in lvl}

    def play(mid, date, flight, names, marks=None):
        ms[mid] = {"date": date, "league": "", "flight": flight, "home": "T", "away": "U", "teams": ["t"],
                   "lines": [{"line": "1", "marks": marks}]}
        for n in names:
            mine[n].append([mid, "1", "home"])

    play("a", "4/5/2026", "MIXED 6.0 - 18 & OVER", ["Free", "Mate"])
    play("b", "8/19/2026", "MIXED 6.0 - 18 & OVER", ["Free", "Mate"])
    play("c", "9/1/2026", "MEN 3.0", ["Free", "Once"])
    play("d", "4/5/2026", "MIXED 6.0 - 40 & OVER", ["Once", "Mate"])   # one miss, and the roster says 3.0
    play("e", "4/5/2026", "MIXED 6.0 - 55 & OVER", ["Mark", "Mate"], {"Mark": "*"})
    play("f", "4/6/2026", "MIXED 6.0 - 55 & OVER", ["Mark", "Mate"], {"Mark": "*"})
    play("g", "4/5/2026", "Women 2.5+", ["Open"])
    play("h", "4/6/2026", "Women 2.5+", ["Open"])
    crawl = {"matches": ms, "teams": {"t": team},
             "people": {n: {"name": n, "tl_pid": n, "matches": mine[n]} for n in lvl}}
    rated = {n: {"name": n, "level": "3.0", "rating_type": "S", "rating_date": "2/9/2026", "history_url": url.format(n)}
             for n in lvl if n != "Mate"}
    monkeypatch.setattr(crawl_events, "load_crawl", lambda y: crawl)
    monkeypatch.setattr(BD, "_as_rated", lambda y: rated)
    monkeypatch.setattr(BD, "_dq_marked", lambda y: frozenset())
    monkeypatch.setattr(BD, "_mid_season_rows", lambda y: {})
    BD._limit_proofs.cache_clear()
    BD._proven_lower.cache_clear()
    BD._as_changes.cache_clear()
    BD._as_steps.cache_clear()
    try:
        assert BD._proven_lower(2026) == {"Free": (2.5, (2026, 8, 19))}
        assert BD._as_steps(2026) == {"Free": [2.5, "S", 0.63, 3.0, "S"]}
    finally:
        BD._limit_proofs.cache_clear()
        BD._proven_lower.cache_clear()
        BD._as_changes.cache_clear()
        BD._as_steps.cache_clear()


def test_flight_limits():
    from engine.build_directory import _flight_limit as lim
    assert lim({"flight": "MIXED 5.5 - ITA - SOCO"}) == ("pair", 5.5)
    assert lim({"flight": "MEN 3.0 - TWILIGHT - SOCO"}) == ("player", 3.0)
    assert lim({"league": "2026 COMBO", "flight": "Women 6.5"}) == ("pair", 6.5)
    for open_ in ("Women 2.5+", "Women's 2.5+", "4.5 MEN+", "WOMEN 5.0 & ABOVE - 18 & OVER", "7.0/7.5 Mixed Doubles"):
        assert lim({"flight": open_}) is None, open_


def test_match_rows_show_the_rating_held_that_day(monkeypatch):
    """Shirin, 2027-01-01: Leigh Capshaw was a 2.5 in the matches we showed as 3.0."""
    from engine import build_directory as BD
    y = BD.YEAR_FROM
    monkeypatch.setattr(BD, "_as_changes", lambda year: {
        "leigh": (2.5, "S", (y, 8, 30), True, 3.0, "S"), "joe": (3.5, "S", (y, 7, 7), False, 3.0, "S"),
        "fixed": (2.5, "S", (y, 3, 1), True, 3.0, "S")})
    monkeypatch.setattr(BD, "_overrides_by_id", lambda: {
        "fixed": {str(y): {"level": 4.5, "rating_type": "S", "from": {"level": 4.0, "rating_type": "S"}, "changed": f"8/12/{y}"}},
        "joe2": {str(y): {"level": 4.0, "rating_type": "D", "from": {"level": 3.5, "rating_type": "S"}, "changed": f"8/12/{y}"}}})
    BD._held_changes.cache_clear()
    try:
        held = [BD.rating_held("leigh", f"{d}/{y}", y) for d in ("8/16", "8/30", "9/1")]
        assert held == ["2.5s", "2.5s", "3.0s"]
        assert [BD.rating_held("joe", f"{d}/{y}", y) for d in ("7/6", "7/7", "8/4")] == ["3.5s", "3.0s", "3.0s"]
        assert [BD.rating_held("fixed", f"{d}/{y}", y) for d in ("8/12", "8/13")] == ["4.0s", "4.5s"]
        assert BD.rating_held("joe2", f"5/1/{y}", y) == BD.rating_held(None, f"5/1/{y}", y) == ""   # a D counts all year
    finally:
        BD._held_changes.cache_clear()
