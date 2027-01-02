"""
engine/build_site.py
Site data for the redesigned league, team, match and playoff pages (2026-11-30).

The pages themselves are small static shells (league.html, team.html,
match.html, playoff.html, index.html, leagues.html) that render from one data
file per state and season, written here as JavaScript:

    sitedata/<state>/<year>-<season>.js   TM.season({...})   leagues, flights,
                                           standings, teams, matches, playoffs
    sitedata/<state>/index.js             TM.index({...})    every season's
                                           leagues (home + Leagues page, filter
                                           menus, search) and the EoY Bump watch
    sitedata/<state>/people.js            TM.people([...])   player search
    sitedata/<state>/rosters.js           TM.rosters({...})  each team's roster names (Team matchups' search)

One file per season instead of a page per team and match keeps the site small
(GitHub Pages has a 1 GB cap) and keeps the staging artifact under its file
limit. Everything is built from the TennisLink team crawl
(data/crawl/<year>/<state>.json, see notes/tl-team-crawl.md), state-agnostic:
any state with a crawl file gets the same pages.

Naming rules (Shirin): leagues are 18+, 40+, 55+, 65+, Weekday, Tri-Level,
Senior; never "NTA" or a full TennisLink league name. The season's main league
is 18+. Team names are "clean" (DTC3, Red Rock 1, Spanish Trail) on pages and
"short" (S. Trail) where space is tight. Renamed district/section winners show
the club name + captain locally and "State Captain" against other states.
"""
from __future__ import annotations

from engine import mxq as _mxq
from datetime import date as _date, timedelta as _timedelta
from engine import parallel
from engine import retire as _retire
import functools
import json
import math
import os
import pickle
import re
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

from engine.crawl_events import standing_lines
from engine.crawl_history import _league_kind, norm_name
from engine.midatlantic import AREA_CODES as MA_AREA_CODES, AREA_NAMES as MA_AREA_NAMES, AREAS as MA_AREAS, area_code as ma_area_code, is_local_playoff, is_regional, league_area, league_run, playoff_area

OUT = Path("sitedata")
# {crawl team id: [state, year, season, site team id, league id]}, filled by build_site
TEAM_LINKS: dict[str, list] = {}
REG_TEAMS: dict[str, list] = {}  # person -> teams forming in registration: [st, year, season, team id, league id, name, level, tag, div]
MATCH_LINKS: dict[str, list] = {}  # match key -> [st, year, season]: every match with a match page, playoffs too
TEAM_STATES: dict[str, dict] = {}  # playoff team key -> {st: [st, year, season, roster-only team, league]}: its pages per state file
MATCH_STATES: dict[str, dict] = {}  # match key -> {st: [st, year, season]}: every state file that has the match

SEASONS = ["winter", "spring", "summer", "fall"]
SEASON_LABEL = {s: s.title() for s in SEASONS}

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas",
    "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
    # site areas outside Intermountain (Shirin, 2026-12-08: NorCal on the site). "SF" started as USTA NorCal's
    # San Francisco list; since the Dec 17 crawl (all 3,801 NorCal league teams) it is the whole section.
    "SF": "Northern California",
    "DC": "Washington DC",
}
# an area's crawled teams are keyed by their TennisLink district (NEVADA|..., NO. CALIFORNIA|...): areas that
# aren't a state name theirs here, with the USTA section they sit in
AREA_DISTRICT = {"SF": "NO. CALIFORNIA", "DC": "WASHINGTON D.C."}
SECTION_SHORT = {"NO. CALIFORNIA": "NorCal", "SO. CALIFORNIA": "SoCal", "INTERMOUNTAIN": "Intermountain",
                 "MID ATLANTIC": "Mid-Atlantic"}
# areas outside Intermountain: the section the site shows for each, and that section as TennisLink writes it
AREA_SECTION = {"SF": "NorCal", "DC": "Mid-Atlantic", "MD": "Mid-Atlantic", "VA": "Mid-Atlantic"}
AREA_SECTION_TL = {"SF": "NO. CALIFORNIA", "DC": "MID ATLANTIC", "MD": "MID ATLANTIC", "VA": "MID ATLANTIC"}
# areas that hold their own playoffs under club names (NorCal's area playoffs), instead of one Districts
AREA_PLAYOFFS = {"SF"}
# NorCal's USTA areas (Shirin, 2026-12-17: split NorCal into its areas, like Intermountain's states). A flight names
# its area ("Women's 4.0 - SF - 1", "Men 8.5 / MA"); Tri-Level, Mixed 65+ and a few 70+ flights are section-wide.
NC_AREAS = json.loads((Path(__file__).resolve().parent.parent / "data" / "norcal_areas.json").read_text())["names"]


def flight_area(league: str, sub: str) -> str:
    """A NorCal flight's area code, or "" for a section-wide flight."""
    for tok in re.split(r"[^A-Za-z]+", sub or ""):
        if tok in NC_AREAS:
            return tok
    if re.search(r"DIABLO NORTH", sub or "", re.I):
        return "DN"
    if re.search(r"\bRENO\b", league or "", re.I):  # "2026 ADULT 40&Over - Reno"
        return "RT"
    return ""


# states split into areas for the State pill's area picker: NorCal's (2026-12-17), then Virginia's and Maryland's,
# whose leagues are each run by one area (Shirin, 2026-12-28). {state: {code: name}}; assets/site.js mirrors it.
STATE_AREAS = {"SF": NC_AREAS, **MA_AREA_CODES}
_MA_CODE_OF_NAME = {n: c for codes in MA_AREA_CODES.values() for c, n in codes.items()}


def state_flight_area(state: str, league: str, sub: str) -> str:
    """A flight's area code in a state with areas ("" for a section-wide or state-wide flight, and in other states)."""
    if state == "SF":
        return flight_area(league, sub)
    if state in MA_AREA_CODES:
        return ma_area_code(league)
    return ""


def champ_area_code(state: str, C: dict) -> str:
    """The area code of an area playoff (NorCal's "SF - Finals" -> "SF"; Mid-Atlantic's "Richmond" -> "RI"), or ""."""
    a = str(C.get("area") or "")
    if state in MA_AREA_CODES:
        return _MA_CODE_OF_NAME.get(a, "")
    a = re.split(r"\s*-\s*", a)[0].strip()
    return a if a in STATE_AREAS.get(state, {}) else ""
# Section spellings in renamed team names (NorCal/Chen/..., PacificNorthwest/Tong/...)
SECTION_ALIASES = {
    "PACIFICNORTHWEST": "Pacific NW", "PACIFICNW": "Pacific NW", "MOVALLEY": "Missouri Valley",
    "MISSOURIVALLEY": "Missouri Valley", "MIDDLESTATES": "Middle States", "NEWENGLAND": "New England",
    "NORCAL": "NorCal", "SOCAL": "SoCal", "INTERMOUNTAIN": "Intermountain", "MIDWEST": "Midwest",
    "EASTERN": "Eastern", "SOUTHERN": "Southern", "SOUTHWEST": "Southwest", "TEXAS": "Texas",
    "FLORIDA": "Florida", "CARIBBEAN": "Caribbean", "HAWAII": "Hawaii", "HAWAIIPACIFIC": "Hawaii Pacific",
    "MIDATLANTIC": "Mid-Atlantic", "NORTHERN": "Northern",
}

# Short names for tight spots (from engine.build_html._TEAM_ABBREV, "#" dropped)
from engine.build_html import _TEAM_ABBREV  # noqa: E402

_DROP_SUFFIX = re.compile(r"\s+(CC|C\.C\.|COUNTRY CLUB|SPORTS CLUB|PARK|FITNESS/GV|FITNESS)$", re.I)
_VOWEL = re.compile(r"[AEIOUY]")


def _dk(d: str):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d or "")
    return (int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else (0, 0, 0)


def _days(d: str) -> int:
    import datetime
    y, m, dd = _dk(d)
    return datetime.date(y, m, dd).toordinal() if y else 0


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "-", s.lower()).strip("-")


def _word_case(w: str, keep_first: bool) -> str:
    if "/" in w:  # "TC/RENGSTORFF" -> "TC/Rengstorff"
        return "/".join(_word_case(p, keep_first) for p in w.split("/"))
    letters = re.sub(r"[^A-Z]", "", w)
    if letters and (not _VOWEL.search(letters) or keep_first):
        return w
    return "-".join(p[:1].upper() + p[1:].lower() for p in w.split("-"))


_CLUB_TWICE = re.compile(r"^([^/]+?) [^\s/]+/(\1\b[^/]*)$", re.I)


def club_once(name: str) -> str:
    """NorCal prints "club/courts": when both halves start with the same name, only the second is shown,
    'SUNNYVALE TC/SUNNYVALE MTC 18MX6.0B' -> 'SUNNYVALE MTC 18MX6.0B' (Shirin, 2026-12-30)."""
    m = _CLUB_TWICE.match(name)
    return m.group(2) if m else name


# NorCal club names said shorter so match rows stay on one line (Shirin, 2026-12-30)
_CLUB_SHORT = ((re.compile(r"^BAY CLUB SF TENNIS\b", re.I), "BAY CLUB SF"), (re.compile(r"^SANTA CLARA TENNIS C(LUB)?\b", re.I), "SANTA CLARA TC"))


def clean_team(raw: str, state: str = "", once: bool = True) -> str:
    """'DTC #3' -> 'DTC3', 'RED ROCK CC #1' -> 'Red Rock 1', 'SPANISH TRAIL' -> 'Spanish Trail'."""
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if once:
        s = club_once(s)
        for pat, short in _CLUB_SHORT:
            s = pat.sub(short, s)
    m = re.match(r"^(.*?)\s*#\s*(\d+)$", s)
    base, num = (m.group(1), m.group(2)) if m else (s, None)
    base = _DROP_SUFFIX.sub("", base) or base
    if base.isupper() or base == base.upper():
        words = base.split(" ")
        base = " ".join(_word_case(w, keep_first=(state == "CO" and i == 0 and len(words) > 1 and len(w) <= 4))
                        for i, w in enumerate(words))
    if num:
        one = " " not in base and base.isupper()
        return f"{base}{num}" if one else f"{base} {num}"
    return base


def short_team(raw: str, state: str = "") -> str:
    key = re.sub(r"\s+", " ", (raw or "").lower().strip())
    m = re.match(r"^(.*?)\s*#\s*(\d+)$", key)
    if key in _TEAM_ABBREV:
        v = _TEAM_ABBREV[key]
    elif m and m.group(1) in _TEAM_ABBREV:
        v = f"{_TEAM_ABBREV[m.group(1)]} #{m.group(2)}"
    else:
        return clean_team(raw, state)
    return clean_team(v.upper() if v.isupper() else v, state) if "#" in v else v


def club_from_facility(fac: str) -> str:
    """'Spanish Oaks Tennis Club' -> 'Spanish Oaks'."""
    if re.match(r"\s*darling\b", fac or "", re.I):  # Darling (Memorial) Tennis Center is always DTC (Shirin, 2026-12-03)
        return "DTC"
    x = re.sub(r"\s+(Tennis|Racquet|Country|Athletic|Swim|Sports)(\s*(&|and)\s*\w+)?\s+(Club|Center|Centre|Complex)$", "", fac.strip(), flags=re.I)
    return re.sub(r"\s+(Club|Center|Centre)$", "", x, flags=re.I)


from engine.normalize import name_case  # noqa: E402


_SUFFIX = re.compile(r"^(jr|sr|ii|iii|iv|v|vi)\.?$", re.I)


def captain_short(name: str) -> str:
    """'Thomas Cunningham' -> 'T. Cunningham' (local levels)."""
    w = [x for x in re.split(r"\s+", (name or "").strip()) if x]
    while len(w) > 2 and _SUFFIX.match(w[-1]):  # "Renteria IV" -> Renteria (Shirin, 2026-12-04)
        w.pop()
    if len(w) < 2:
        return name or ""
    fix = lambda s: s if not s.isupper() else s.title()  # noqa: E731
    return f"{w[0][0].upper()}. {fix(w[-1])}"


def is_renamed(name: str) -> bool:
    return (name or "").count("/") >= 2


def _area_label(prefix: str) -> str:
    if prefix in MA_AREA_NAMES:
        return prefix
    p = re.sub(r"[^A-Za-z]", "", prefix or "")
    up = p.upper()
    if up in STATE_NAMES:
        return STATE_NAMES[up]
    if up in SECTION_ALIASES:
        return SECTION_ALIASES[up]
    for n in STATE_NAMES.values():
        if n.replace(" ", "").upper() == up:
            return n
    return p if not p.isupper() else p.title()


def renamed_parts(name: str):
    parts = [x.strip() for x in (name or "").split("/")]
    cap = parts[1] if len(parts) > 1 else ""
    cap = cap.title() if cap.isupper() else cap
    from engine.crawl_history import cap_initial
    return _area_label(parts[0]), cap_initial(cap)


# ---------------------------------------------------------------------------
# League groups: season / league / division / level
# ---------------------------------------------------------------------------

def _division(text: str) -> str | None:
    u = (text or "").upper()
    if "MIXED" in u or re.search(r"MX(?=\d)", u):  # NorCal mixed flights and teams: "40&Over MX6.0", "40MX6.0A"
        return "X"
    # Utah writes the division before the levels ("W3.5/4.0/4.5", "M3.0"): its Tri-Level teams were left off
    # the site (Shirin, 2026-12-08: Utah Leikin had no team page to link)
    if re.search(r"WOMEN|LADIES|\bW\b|\d\.\dW\b|\bF\b|\bW(?=\d\.\d)", u):
        return "W"
    if re.search(r"\bMEN|\bM\b|\d\.\dM\b|\bM(?=\d\.\d)", u):
        return "M"
    return None


def _level(text: str) -> str | None:
    # Tri-Level flights spell the range "3.0/3.5/4.0", "3.0-3.5-4.0" or "3.0 - 3.5 - 4.0" (Wyoming's Jackson flight)
    # and Mid-Atlantic's "5.0, 4.5, 4.0", highest first
    text = re.sub(r"(?<![\d.])(\d),([05])(?!\.?\d)", r"\1.\2", text or "")  # Shenandoah's typo "3.5, 3,0, 2.5"
    t = re.search(r"(\d\.\d)\s*[,/-]\s*(\d\.\d)\s*[,/-]\s*(\d\.\d)", text or "")
    if t:
        return "/".join(sorted(t.groups()) if "," in t.group(0) else t.groups())
    lv = re.search(r"(?<![\d.])(\d{1,2}\.\d)", text or "")  # NorCal mixed runs up to "MX10.0"
    return lv.group(1) if lv else None


def _league_tag(league: str) -> str | None:
    u = (league or "").upper()
    if "HOLDING" in u:
        return None
    if "FLEX" in u:
        return "Flex"   # USTA Flex leagues get pages and their own league row (Shirin, 2026-12-02)
    k = _league_kind(u)
    if k in ("", "Fall", "Spring", "Summer", "Mixed", "Winter"):
        return "18+"   # the season's main league (Shirin: NTA Adult Fall = 18+)
    return k


def _season(league: str, dates: list[str], league_dates: str = "") -> str:
    u = (league or "").upper()
    for s in SEASONS:
        if s.upper() in u:
            return s
    m = re.match(r"\s*(\d{1,2})/", league_dates or "")
    month = int(m.group(1)) if m else None
    if month is None and dates:
        month = min(_dk(d) for d in dates)[1]
    if month is None:
        return "spring"
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(month, "fall")


def _subflight(flight: str) -> str:
    if " / " in (flight or ""):
        a, b = flight.rsplit(" / ", 1)
        if b.strip() and b.strip() != a.strip():
            return b.strip()
    return ""


def _sig(text: str):
    """(age, tri, levels, division) of a championship / league name."""
    u = (text or "").upper().replace(" ", "")
    age = re.search(r"(18|40|55|65|70)(&OVER|\+|&O)", u) or re.search(r"ADULT(18|40|55|65|70)", u)
    tri = "TRI" in u
    lv = tuple(sorted(set(re.findall(r"\d\.\d", u))))
    d = None
    if re.search(r"MIXED", u):
        d = "X"
    elif re.search(r"WOMEN|LADIES|\d\.\d(W|F)\b|-W\d|\d\.\d(W|F)$|\d(W|F)$|(W|F)\d\.\d", u):
        d = "W"
    elif re.search(r"MEN|\d\.\dM\b|-M\d|\dM$|M\d\.\d", u):
        d = "M"
    return (age.group(1) if age else ("18" if tri else None), tri, lv, d)


def _area_code(cf: dict) -> str:
    """NorCal area playoff's area ("2026 ADULT 18&Over Women's 4.5 Area Playoff - SF" -> "SF"). An area's pool
    flights, rounds and final are one Districts table: "SF - Flight 1", "SF - Finals", "7.0 - MA - MA-2",
    "DN - DN - 2" -> the area; other words stay ("SA - Daytime")."""
    m = re.search(r"Playoff\s*-\s*(.+)$", cf.get("name") or "")
    if not m:
        return ""
    parts = [p.strip() for p in m.group(1).split(" - ") if p.strip()]
    while len(parts) > 1 and re.fullmatch(r"\d+\.\d|(Men|Women)'?s?( \d+\.\d)?|Mixed( \d+\.\d)?", parts[0], re.I):
        parts.pop(0)
    area, rest = parts[0], parts[1:]
    junk = re.compile(r"(%s(-?\s*\d+)?|\d+|Flight\s*\d+|Round\s*\d+|Finals?)$" % re.escape(area), re.I)
    return " - ".join([area] + [p for p in rest if not junk.fullmatch(p)])


def _stage(cf: dict) -> str:
    lv = (cf.get("level") or "").upper()
    nm = (cf.get("name") or "").upper()
    if "NATIONAL" in lv or "NATIONAL" in nm:
        return "Nationals"
    if is_regional(nm):
        return "Regionals"  # Mid-Atlantic's MD/DC and VA/WV championships, between the local leagues and Sectionals
    if is_local_playoff(cf):
        return "Playoffs"  # one Mid-Atlantic area's flight winners
    if " - " in lv:
        return "Districts"
    return "Sectionals"


# ---------------------------------------------------------------------------
# Standings
# ---------------------------------------------------------------------------

def _sets(line: dict, league=""):
    s = _retire.completed(line.get("score"), league, line.get("status"))
    return sum(a > b for a, b in s), sum(b > a for a, b in s)  # a set the clock stopped level is nobody's


def _games(line: dict, league=""):
    """A match tiebreak ("1-0" third set) counts as one game (USTA Reg. 2.01C(4))."""
    s = _retire.completed(line.get("score"), league, line.get("status"))
    return sum(a for a, _ in s), sum(b for _, b in s)


def _no1_doubles_breaks(m: dict) -> bool:
    """Does the winner of No. 1 doubles take a match still level on sets and games? Every local league of ours: Nevada's
    rules say so, USTA Intermountain's for 40 & Over, and TennisLink scored 13 of the 14 others level in 2026 that way
    (Utah, Idaho, Colorado, Maryland, Virginia). At playoffs only Intermountain's rules are known to."""
    if m.get("kind") == "champ":
        return (m.get("level") or "").upper().startswith("USTA/INTERMOUNTAIN")
    return ((m.get("district") or "").upper() == "NEVADA"
            or (m.get("section") or "").upper() in ("USTA/INTERMOUNTAIN", "USTA/MID ATLANTIC"))


def line_points(m: dict, ln: dict) -> int:
    """What a line is worth in the team score. NorCal's four-line 40+ counts No. 1 doubles twice, so its matches end 3-2
    and never level (TennisLink's printed results, all 1,870 of 2026; earlier years weren't checked)."""
    return 2 if (_norcal_40(m) and len(m.get("lines") or []) == 4 and (ln.get("line") or "").startswith("#1 Doubles")) else 1


def _norcal_40(m: dict) -> bool:
    return ((m.get("district") or "").upper() == "NO. CALIFORNIA" and m.get("kind") != "champ"
            and bool(re.match(r"20(2[6-9]|[3-9]\d) ADULT 40\s*&\s*OVER", (m.get("league") or "").upper())))


def points_ranked(matches) -> bool:
    """Is this flight ranked by points (what each line is worth, added up) and not by team wins? All of Washington D.C.,
    Harford County 18+, and NorCal's four-line 40+, read off TennisLink's printed standings (2026-12-29)."""
    ms = [m for m in matches if played(m) and m.get("kind") != "champ"]
    return bool(ms) and all(
        (m.get("district") or "").upper().startswith("WASHINGTON D.C.")
        or "HARFORD ADULT 18 & OVER" in (m.get("league") or "").upper()
        or (_norcal_40(m) and len(m["lines"]) == 4) for m in ms)


def tie_totals(m: dict) -> list:
    """[home sets, away sets, home games, away games] won, over every line."""
    t = [0, 0, 0, 0]
    for ln in standing_lines(m):
        if ln.get("winner") not in ("home", "away"):
            continue
        i = 0 if ln["winner"] == "home" else 1
        for k, (w, l_) in ((0, _sets(ln, m.get("league"))), (2, _games(ln, m.get("league")))):
            t[k + i] += w
            t[k + 1 - i] += l_
    return t


def played(m: dict) -> bool:
    return any(ln.get("winner") for ln in m.get("lines") or [])


def match_result(m: dict):
    """(home score, away score, winner 'h'/'a'/None): lines won, with NorCal 40+'s No. 1 doubles counted twice. A tied match goes to the team that lost fewer sets, then
    fewer games, then the winner of No. 1 doubles where the league uses it. (The rules put game winning % before
    No. 1 doubles, but in one match it is always level when games are.)"""
    lines = standing_lines(m)
    h = sum(line_points(m, ln) for ln in lines if ln.get("winner") == "home")
    a = sum(line_points(m, ln) for ln in lines if ln.get("winner") == "away")
    if h != a:
        return h, a, ("h" if h > a else "a")
    hs, as_, hg, ag = tie_totals(m)
    if hs != as_:
        return h, a, ("h" if hs > as_ else "a")
    if hg != ag:
        return h, a, ("h" if hg > ag else "a")
    if _no1_doubles_breaks(m):
        d1 = next((ln.get("winner") for ln in lines if (ln.get("line") or "").startswith("#1 Doubles")), "")
        return h, a, {"home": "h", "away": "a"}.get(d1)
    return h, a, None


def tally(matches: list[dict], side_key) -> dict:
    """{team key: [mw, ml, lw, ll, sw, sl]}; side_key(m, 0|1) -> team key."""
    st = defaultdict(lambda: [0] * 6)
    for m in matches:
        if not played(m):
            continue
        H, A = st[side_key(m, 0)], st[side_key(m, 1)]
        w = match_result(m)[2]
        if w == "h":
            H[0] += 1; A[1] += 1
        elif w == "a":
            A[0] += 1; H[1] += 1
        for ln in standing_lines(m):
            sw, sl = _sets(ln, m.get("league"))
            if ln.get("winner") == "home":
                H[2] += 1; A[3] += 1
                H[4] += sw; H[5] += sl; A[4] += sl; A[5] += sw
            elif ln.get("winner") == "away":
                A[2] += 1; H[3] += 1
                A[4] += sw; A[5] += sl; H[4] += sl; H[5] += sw
            else:  # defaulted by both: a line and two sets lost each, as TennisLink counts it
                H[3] += 1; A[3] += 1
                H[5] += 2; A[5] += 2
    return st


def points(matches: list[dict], side_key) -> dict:
    """{team key: points}: the team scores of its matches added up."""
    out = defaultdict(int)
    for m in matches:
        if played(m):
            h, a, _ = match_result(m)
            out[side_key(m, 0)] += h
            out[side_key(m, 1)] += a
    return out


def order(st: dict, keys=None, matches=(), side_key=None) -> list:
    """Standings order: most team wins, then USTA Reg. 2.03H(2): most individual matches (lines) won,
    head-to-head, fewest sets lost, fewest games lost, best game winning %. The first step that separates level
    teams does so, and any still level start again from the top. Head-to-head counts only when all the level teams
    have played each other and one beat all the others. Flights ranked by points start from those instead.

    Nevada's rulebook sets an order only for a 2-2 team match (7.04B), so its standings fall back to the national
    order; TennisLink's printed standings follow it in all 21 fall 2026 Nevada flights it was pulled for."""
    keys = list(keys if keys is not None else st)
    z = [0] * 6
    pts = points(matches, side_key) if points_ranked(matches) else None
    # TennisLink's NorCal tables skip head-to-head; every other section's use it (1,850 printed tables, 2026-12-29)
    h2h = not any((m.get("district") or "").upper() == "NO. CALIFORNIA" and m.get("kind") != "champ" for m in matches)
    games = defaultdict(lambda: [0, 0])
    missed = defaultdict(int)
    met = defaultdict(list)  # (team, opponent) -> [did team win?]
    for m in matches:
        if not played(m):
            continue
        h, a = side_key(m, 0), side_key(m, 1)
        _, _, hg, ag = tie_totals(m)
        blank = 12 * sum(ln.get("winner") not in ("home", "away") for ln in standing_lines(m))  # defaulted by both
        for t, won, lost in ((h, hg, ag), (a, ag, hg)):
            games[t][0] += won
            games[t][1] += lost
            missed[t] += blank
        w = match_result(m)[2]
        if w:
            met[h, a].append(w == "h")
            met[a, h].append(w == "a")

    def beat(t, o):
        r = met.get((t, o)) or []
        return 2 * sum(r) > len(r)

    def beat_all(group):
        if not all(met.get((t, o)) for t in group for o in group if t != o):
            return None
        return next((t for t in group if all(beat(t, o) for o in group if o != t)), None)

    row = lambda t: st.get(t) or z  # noqa: E731
    pct = lambda t: games[t][0] / (sum(games[t]) or 1)  # noqa: E731
    before = [lambda t: -pts[t]] if pts is not None else [lambda t: -row(t)[0], lambda t: -row(t)[2]]
    after = [lambda t: row(t)[5], lambda t: games[t][1] + missed[t], lambda t: -pct(t), lambda t: row(t)[1]]

    def split(group, step):
        by = defaultdict(list)
        for t in group:
            by[step(t)].append(t)
        return [by[v] for v in sorted(by)]

    def rank(group):
        if len(group) < 2:
            return group
        for step in before:
            parts = split(group, step)
            if len(parts) > 1:
                return [t for p in parts for t in rank(p)]
        top = beat_all(group) if h2h else None
        if top is not None:
            return [top] + rank([t for t in group if t != top])
        for step in after:
            parts = split(group, step)
            if len(parts) > 1:
                return [t for p in parts for t in rank(p)]
        return group
    return rank(keys)


def knockout_order(matches: list[dict], st: dict, side_key) -> list:
    """Nationals-style: pool play, then semifinals, a 3rd-place match and a final
    on the last day. Places 1-4 from those; the rest by record."""
    base = order(st, None, matches, side_key)
    pm = [m for m in matches if played(m)]
    if not pm:
        return base
    last_day = max(_dk(m["date"]) for m in pm)
    last = [m for m in pm if _dk(m["date"]) == last_day]

    def wl(m):
        _, _, w = match_result(m)
        a, b = side_key(m, 0), side_key(m, 1)
        return (a, b) if w == "h" else (b, a)
    try:
        if len(last) == 1:
            w, l_ = wl(last[0])
            return [w, l_] + [n for n in base if n not in (w, l_)]
        res = [wl(m) for m in last]
        won_other = lambda t, i: any(r[0] == t for j, r in enumerate(res) if j != i)  # noqa: E731
        fin = next((i for i, r in enumerate(res) if won_other(r[0], i) and won_other(r[1], i)), None)
        if fin is not None:
            champ_, runner = res[fin]
            semis = [r for i, r in enumerate(res) if i != fin and (r[0] in (champ_, runner))]
            losers = {r[1] for r in semis}
            third = next((r for i, r in enumerate(res) if i != fin and set(r) == losers), None)
            top = [champ_, runner] + (list(third) if third else sorted(losers, key=base.index))
        elif len(last) == 2:  # final + 3rd place on the same day: final has the better pair
            pairs = sorted(res, key=lambda p: min(base.index(p[0]), base.index(p[1])))
            top = [*pairs[0], *pairs[1]]
        else:
            return base
        return top + [n for n in base if n not in top]
    except (ValueError, StopIteration):
        pass
    return base


_SECTION_CHAMP = re.compile(r"(norcal|intermountain)\s*/", re.I)


def sectional_order(matches: list[dict], st: dict, side_key) -> list:
    """Sectionals: the winner is renamed "<Section>/<Captain>/<Division>", so that team is 1st even when a
    pooled record ranks it lower. When its last match was a final on the last day (the opponent won a
    semifinal earlier that day), the opponent is 2nd. Everyone else keeps the pooled order (Shirin,
    2026-12-11: NorCal/Wang beat Walnut Creek in the final but was listed 2nd)."""
    base = order(st, None, matches, side_key)
    champ = [n for n in base if _SECTION_CHAMP.match(n or "")]
    if len(champ) != 1:
        return base
    c = champ[0]
    top = [c]
    pm = [m for m in matches if played(m)]
    mine = [m for m in pm if c in (side_key(m, 0), side_key(m, 1))]
    if mine:
        last_day = max(_dk(m["date"]) for m in pm)
        fin = [m for m in mine if _dk(m["date"]) == last_day]
        if len(fin) == 1:
            m = fin[0]
            _, _, w = match_result(m)
            opp = side_key(m, 1) if side_key(m, 0) == c else side_key(m, 0)
            won_c = (w == "h") == (side_key(m, 0) == c)
            semi = any(x is not m and _dk(x["date"]) == last_day and opp in (side_key(x, 0), side_key(x, 1))
                       and ((match_result(x)[2] == "h") == (side_key(x, 0) == opp)) for x in pm)
            if won_c and semi and opp in base:
                top.append(opp)
    return top + [n for n in base if n not in top]


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------

# Flight letters TennisLink's team pages leave out, read off its standings page: one team per flight is enough,
# since split_pools finds the rest. {(league, flight): {team: letter}}
KNOWN_FLIGHTS = {
    ("2025 NTA SUMMER LEAGUE", "3.0 WOMEN"): {"DTC #1": "A", "WHITNEY MESA PARK": "B"},  # Shirin's screenshots, 2026-12-22
    ("2026 NTA SUMMER LEAGUE", "3.0 WOMEN"): {"SPANISH OAKS #2": "A", "DTC #1": "B"},
}


class SeasonBuilder:
    def __init__(self, crawl: dict, year: int, state: str, people_info: dict, line_tl: dict):
        self.c = crawl
        self.year = year
        self.state = state.upper()                     # NV
        self.state_name = STATE_NAMES.get(self.state, self.state.title())
        self.prefix = AREA_DISTRICT.get(self.state, self.state_name.upper()) + "|"
        self.people_info = people_info                 # pid -> {page, usta, shiq, bump}
        self.line_tl = line_tl                         # pid -> {"mid|line": [b, a]}
        self.ident = crawl.get("identity_person", {})
        # teams with no results yet, from the registration rosters: a season can be both, its winter leagues playing
        # while spring still signs up (merge_registration)
        self.forming = set(crawl.get("teams") or {}) if crawl.get("registration") else crawl.get("forming") or set()
        self.teams = crawl.get("teams", {})
        self.matches = crawl.get("matches", {})
        self.champs = crawl.get("champ_flights", {})
        self.section = ""
        self.now = max((_days(m.get("date")) for m in self.matches.values() if played(m)), default=0)
        from engine.crawl_history import renamed_team_origins
        self.origins = renamed_team_origins(crawl)
        # Some crawled teams have an empty match_ids list although their matches are in the crawl
        # (e.g. Fall 18+ 3.5 Dragonridge); find those through each match's own "teams" field.
        self._mids_by_team: dict[str, set] = defaultdict(set)
        for mid, m in self.matches.items():
            if not mid.startswith("L"):
                continue  # league matches only; playoffs live in champ_flights
            for t in m.get("teams") or []:
                if t:
                    self._mids_by_team[t].add(mid)

    def team_mids(self, tid) -> list[str]:
        """Crawl match keys ("L<tl_id>") for a team: its match_ids plus any match naming it."""
        out = {m for m in ("L" + i for i in self.teams.get(tid, {}).get("match_ids") or []) if m in self.matches}
        return sorted(out | self._mids_by_team.get(tid, set()))

    # -- helpers
    def pid(self, name, team_id):
        return self.ident.get(f"{norm_name(name)}#{team_id}")

    def groups(self):
        """{league id: {meta, teams: [tid]}} for this state's league teams."""
        out = {}
        for tid, t in self.teams.items():
            if t.get("kind") != "league" or not tid.startswith(self.prefix):
                continue
            league, flight = t.get("league", ""), t.get("flight", "")
            tag = _league_tag(league)
            div = _division(flight) or _division(tid.split("|")[2] if tid.count("|") >= 3 else "") or _division(league)
            lvl = _level(flight) or _level(league)
            if not tag or not div or not lvl:
                continue
            mids = self.team_mids(tid)
            if not mids and tid not in self.forming:
                continue
            if not self.section:
                self.section = (t.get("section") or "").replace("USTA/", "").title()
            dates = [self.matches[m]["date"] for m in mids]
            season = _season(league, dates, t.get("league_dates", ""))
            if "TRI" in league.upper():
                tag = "Tri-Level"
            lid = f"{season}-{_slug(tag.replace('+', ''))}-{div.lower()}-{lvl.replace('/', '-')}"
            g = out.setdefault(lid, {"lid": lid, "season": season, "tag": tag, "div": div, "level": lvl,
                                     "leagues": set(), "teams": [], "flights": defaultdict(list)})
            g["leagues"].add(league)
            g["teams"].append(tid)
            key = (league, _subflight(flight) or flight.split(" / ")[0])
            g["flights"][key].append(tid)
            if not _subflight(flight):
                g.setdefault("nosub", set()).add(key)
        return out

    def fold_strays(self, g) -> None:
        """A team TennisLink left without a flight (its flight is just the league title) joins the flight
        whose teams it played most, or the main flight if it played none of them; never a one-team card
        of its own (Shirin, 2026-12-02)."""
        fl = g["flights"]
        subs = [k for k in fl if k not in g.get("nosub", ())]
        if not subs:
            return
        where = {tid: k for k, v in fl.items() for tid in v}
        for k in [k for k in fl if k in g.get("nosub", ())]:
            for tid in list(fl[k]):
                cnt = defaultdict(int)
                for mid in self.team_mids(tid):
                    for o in self.matches[mid].get("teams") or []:
                        if o and o != tid and o in where:
                            cnt[where[o]] += 1
                best = max(cnt, key=lambda x: (cnt[x], x in subs), default=None)
                if best == k:
                    continue
                if best is None:
                    best = max(subs, key=lambda x: len(fl[x]))
                fl[k].remove(tid)
                fl[best].append(tid)
                where[tid] = best
            if not fl[k]:
                del fl[k]

    def split_pools(self, g) -> dict:
        """TennisLink's team pages sometimes leave out a league's flight letters (summer women's 3.0 in 2025 and
        2026), so two flights look like one (Shirin, 2026-12-22). When a flight's teams fall into groups that each
        played a full round robin and never played each other, every group becomes a flight of its own.
        Returns {new flight key: (original key, letter or None)}: the letter comes from KNOWN_FLIGHTS, else the
        flights are numbered."""
        fl, out = g["flights"], {}
        for key in list(fl):
            tids = set(fl[key])
            met = {t: {o for mid in self.team_mids(t) for o in self.matches[mid].get("teams") or []
                       if o in tids and o != t} for t in tids}
            pools, left = [], set(tids)
            while left:
                pool, todo = set(), [min(left)]
                while todo:
                    t = todo.pop()
                    if t not in pool:
                        pool.add(t)
                        todo.extend(met[t] - pool)
                left -= pool
                pools.append(pool)
            # early in a season teams that just haven't met yet also look separate: wait for full round robins
            if len(pools) < 2 or any(len(p) < 4 or any(met[t] != p - {t} for t in p) for p in pools):
                continue
            teams = fl.pop(key)
            known = KNOWN_FLIGHTS.get(key, {})
            for n, pool in enumerate(pools, 1):  # pools start from the lowest team id, so the order is stable
                letter = next((known[x] for x in (t.split("|")[-1] for t in pool) if x in known), None)
                new = (key[0], f"{key[1]} #{letter or n}")
                fl[new] = [t for t in teams if t in pool]
                out[new] = (key, letter)
        return out

    def flight_label(self, keys, key):
        sub = key[1]
        area = league_area(key[0])
        if area and area != self.state_name:  # Virginia's and Maryland's leagues are run by area: "NOVA", "Loudoun B"
            # an area's weekend and weeknight leagues of one level sit side by side: "Richmond Weekend"
            runs = {league_run(k[0]) for k in keys if league_area(k[0]) == area}
            if len(runs) > 1 and league_run(key[0]):
                area += f" {league_run(key[0])}"
            return f"{area} {sub.split()[-1]}" if len(sub.split()) == 2 and sub.startswith("Flight ") else area
        if len(keys) == 1:
            return ""
        if len(sub) <= 3:
            return f"Flight {sub}"
        others = [k[1] for k in keys]
        lvl = _level(sub) or ""
        # NorCal flights read "Women's 4.0 - MA - 1": drop the possessive with the division word
        rest = re.sub(r"\d\.\d|WOMEN'S|MEN'S|WOMEN|MEN|LADIES|\+|-|&|OVER|\b18\b|\b40\b|\b55\b|\b65\b", " ", sub.upper()).split()
        lab = " ".join(w.title() if len(w) > 3 else w for w in rest) or sub
        return lab if len(set(others)) == len(others) else sub.title()

    def team_entry(self, tid, lid, flight):
        t = self.teams[tid]
        raw = t.get("name") or tid.split("|")[-1]
        roster = []
        for r in t.get("roster") or []:
            pid = self.pid(r.get("name", ""), tid)
            # TennisLink's 2027 rosters print "4" for 4.0: show it as a level (Shirin, 2026-12-13: Jay Hu "4")
            roster.append([pid or r.get("name"), roster_level(r) or r.get("ntrp")])
        disp, sh = clean_team(raw, self.state), short_team(raw, self.state)
        full = clean_team(raw, self.state, once=False)  # links keep the whole name, so saved follows still work
        if is_renamed(raw):  # TennisLink renamed the whole season: club name, else state + captain
            origin = self.origins.get(tid)
            if origin:
                disp, sh = clean_team(origin, self.state), short_team(origin, self.state)
                full = clean_team(origin, self.state, once=False)
            elif t.get("facility"):
                # renamed in place, so no club team to borrow from: locally it goes by its home club,
                # e.g. "Spanish Oaks" for NV/EDGE/TRILEVEL (Shirin, 2026-12-02)
                full = disp = sh = club_from_facility(t["facility"])
            else:
                area, cap = renamed_parts(raw)
                if area in ("Intermountain",) or area == self.section:
                    area = self.area_of(tid) or area
                full = disp = sh = "\u2009·\u2009".join(x for x in (area, cap or "") if x)  # "Idaho · Wendel"
        e = {"t": _slug(lid + "-" + full), "lid": lid, "n": disp,
             "sh": sh, "raw": raw, "f": flight, "ro": roster}
        if t.get("captain"):
            e["cap"] = captain_short(t["captain"])
        if t.get("co_captain"):
            e["co"] = captain_short(t["co_captain"])
        if t.get("facility"):
            e["fac"] = t["facility"]
        if t.get("league_dates"):
            e["ld"] = t["league_dates"]
        if t.get("url"):
            e["url"] = t["url"]
        return e

    def line_out(self, m, ln, tids, people):
        lab = ln.get("line", "")
        mm = re.match(r"#(\d+)\s+(Singles|Doubles)", lab)
        short = (mm.group(2)[0] + mm.group(1)) if mm else lab
        sides = []
        q = {}
        from engine.crawl_events import awarded, dq_names, line_void, star_names
        ref = f"{m['_id']}|{lab}"
        dqn, dqr = set(dq_names(ln)), []
        stn, stars = set(star_names(ln)), []
        for side, key in ((0, "players_home"), (1, "players_away")):
            refs = []
            for n in ln.get(key) or []:
                pid = self.pid(n, tids[side]) if tids[side] else None
                if pid:
                    people.add(pid)
                    v = (self.line_tl.get(pid) or {}).get(ref) or (_mxq.LINE_D.get(pid) or {}).get(ref)  # mixed: mxQ
                    if v:
                        q[pid] = [round(float(v[0]), 3), round(float(v[1]), 3)]
                    sv = (SLINE_TL.get(pid) or {}).get(ref) if short.startswith("S") else None
                    if sv:
                        LINE_SS[(m["_id"], short, ALIAS.get(pid, pid))] = [round(float(sv[0]), 3), round(float(sv[1]), 3)]
                    refs.append(pid)
                else:
                    refs.append("~" + n)
                if n in stn:
                    stars.append(refs[-1])
                if n in dqn:
                    dqr.append(refs[-1])
                    if pid:
                        self.dq_pids.add(pid)
            sides.append(refs)
        w = {"home": "h", "away": "a"}.get(ln.get("winner"), "")
        o = {"l": short, "h": sides[0], "a": sides[1], "s": ln.get("score", ""), "w": w}
        if w and sides[0] and sides[1] and _retire.is_retired(ln.get("score"), m.get("league"), ln.get("status")):
            o["rt"] = 1  # the losing side retired: partial score (Shirin, 2026-12-14)
        tm = w and sides[0] and sides[1] and _retire.is_timed(ln.get("score"), m.get("league"), ln.get("status"))
        if tm:
            o["tm"] = tm  # time ran out: a clock beside that set, counted from the end (Shirin, 2026-12-28)
        if q:
            o["q"] = q
            hp = line_win_pct(sides[0], sides[1], q, ref, playoff=str(m.get("_id") or "").startswith("C"))
            if hp is not None:
                o["p"] = hp
        if ref in _mxq.PCT:  # mixed: home side's chance from mxQ (Shirin, 2026-12-10)
            o["p"] = _mxq.PCT[ref]
        # USTA rating on the match date, only where it differs from the season's roster level (P[3])
        from engine.build_directory import rating_held
        u = {}
        names = [ln.get("players_home") or [], ln.get("players_away") or []]
        for side, refs in enumerate(sides):
          for n, pid in zip(names[side], refs):
            if pid.startswith("~"):
                continue
            person = (self.c.get("people") or {}).get(pid) or {}
            season = _season_level(person, self.year)
            # TennisLink rating or year-end list first; a crawled roster's level (no letter) only when neither has
            # one, then the out-of-section opponent's own team roster
            # someone who appealed or self-rated again that season shows the rating they held that day; a D counts all year
            held = "" if season.endswith("d") else rating_held(person.get("tl_pid") or _url_par1(person.get("history_url")),
                                                               m.get("date", ""), self.year)
            on = (held or usta_on(pid, m.get("date", ""), self.year, season) or roster_level(person)
                  or opponent_roster_level(tids[side] or "", n))
            if on != season:
                u[pid] = on
        if u:
            o["u"] = u
        if dqn:
            o["dq"] = dqr or 1  # who was disqualified, by the same refs as h/a
        if stars:
            o["st"] = stars  # a bare "*": the line went to the opponents without a DQ, same refs as h/a
        if line_void(ln):
            o["dv"] = 1  # the result doesn't stand
        aw = awarded(ln)
        if aw:
            o["aw"] = aw[0]  # "h" / "a": the side TennisLink gave the line to; w and s stay as played
        return o

    def match_out(self, mid, people, home_t=None, away_t=None, hn=None, an=None, ctx=None):
        m = dict(self.matches[mid], _id=mid)
        tids = m.get("teams") or [None, None]
        o = {"m": mid, "d": m.get("date", ""), "h": home_t, "a": away_t,
             "lines": [self.line_out(m, ln, tids, people) for ln in m.get("lines") or []]}
        if hn:
            o["hn"] = hn
        if an:
            o["an"] = an
        if ctx:
            o["x"] = ctx
        if not played(m):  # a posted schedule's start time and home side (Shirin's H1, 2026-12-21)
            if m.get("time"):
                o["t"] = m["time"]
            if m.get("home_known"):
                o["ho"] = 1
        if played(m):
            h, a, w = match_result(m)
            o["r"] = [h, a, w]
            if h == a:
                o["tb"] = tie_totals(m)
            if m.get("awarded"):  # the whole match went to one side, whatever the lines say
                o["aw"] = 1
        return o

    def build(self) -> dict:
        groups = self.groups()
        people: set = set()
        leagues, teams, matches, champs = {}, {}, {}, {}
        self.po_raw = []
        self.dq_pids = set()
        self.po_xraw = []
        tid_short = self.tid_short = {}
        for lid, g in sorted(groups.items()):
            self.fold_strays(g)
            pools = self.split_pools(g)
            fkeys = sorted(g["flights"], key=lambda k: (k[1], k[0]))
            numbered = defaultdict(int)
            bases = list(dict.fromkeys(pools.get(k, (k, None))[0] for k in fkeys))
            flights = []
            all_mids = set()
            for fk in fkeys:
                ftids = g["flights"][fk]
                base, letter = pools.get(fk, (fk, None))
                lab = self.flight_label(bases, base)
                if letter:
                    lab = f"{lab or 'Flight'} {letter}"
                elif fk in pools:  # numbered on across leagues that share a label (Colorado Flex, one per season)
                    lab = lab or "Flight"
                    numbered[lab] += 1
                    lab = f"{lab} {numbered[lab]}"
                ft = []
                for tid in ftids:
                    e = self.team_entry(tid, lid, lab)
                    tid_short[tid] = e["t"]
                    teams[e["t"]] = e
                    ft.append(e["t"])
                fm = set()
                for tid in ftids:
                    fm.update(self.team_mids(tid))
                flights.append({"name": lab, "teams": ft, "mids": sorted(fm)})
                if self.state in STATE_AREAS:
                    flights[-1]["ar"] = state_flight_area(self.state, *fk)
                all_mids |= fm
            if AREA_SECTION.get(self.state) == "Mid-Atlantic":  # an area's flights together: "Richmond Weekend A", "... B"
                flights.sort(key=lambda f: f["name"])
            for mid in all_mids:
                m = self.matches[mid]
                ts = m.get("teams") or [None, None]
                matches[mid] = self.match_out(mid, people, tid_short.get(ts[0]), tid_short.get(ts[1]),
                                              None if ts[0] in tid_short else clean_team(m.get("home", ""), self.state),
                                              None if ts[1] in tid_short else clean_team(m.get("away", ""), self.state))
            for fl in flights:
                fms = [dict(self.matches[mid], _id=mid) for mid in fl["mids"]]
                key = lambda m, i: tid_short.get((m.get("teams") or [None, None])[i])  # noqa: E731
                st = tally(fms, key)
                st.pop(None, None)
                ordered = order(st, fl["teams"], fms, key)
                fl["st"] = [[t] + st.get(t, [0] * 6) for t in ordered]
                if points_ranked(fms):  # what these flights are ranked by, in a column of its own
                    pts = points(fms, key)
                    fl["st"] = [r + [pts[r[0]]] for r in fl["st"]]
                fl["mids"] = sorted(fl["mids"], key=lambda x: (_dk(self.matches[x]["date"]), x))
            # unplayed matches dated well before the crawl's latest result were never played
            pending = sum(1 for mid in all_mids if not played(self.matches[mid])
                          and _days(self.matches[mid]["date"]) > self.now - 14)
            dates = [self.matches[x]["date"] for x in all_mids]
            leagues[lid] = {"lid": lid, "season": g["season"], "tag": g["tag"], "div": g["div"], "level": g["level"],
                            "flights": flights, "n": len(g["teams"]),
                            "status": "registration" if self.forming.issuperset(g["teams"]) else "progress" if pending else "complete",
                            "from": min(dates, key=_dk) if dates else "", "to": max(dates, key=_dk) if dates else ""}
            self.attach_champs(lid, g, leagues[lid], teams, tid_short, matches, champs, people)
        self.raw_of = defaultdict(list)
        for raw, site in tid_short.items():
            self.raw_of[site].append(raw)
        for raw, site in self.po_raw:
            if raw not in tid_short and raw not in self.raw_of[site]:
                self.raw_of[site].append(raw)
        return {"leagues": leagues, "teams": teams, "matches": matches, "champs": champs, "people": people}

    # -- playoffs
    def champ_keys_for(self, g):
        ks = set()
        for tid in g["teams"]:
            for c in self.teams[tid].get("champs") or []:
                k = f"{c.get('name')}|{c.get('date')}"
                if k in self.champs:
                    ks.add(k)
        return ks

    def national_for(self, sect_key):
        cf = self.champs[sect_key]
        sig = _sig(cf.get("name", "") + " " + sect_key)
        y = _dk(cf.get("date"))
        best = []
        for k, c in self.champs.items():
            if _stage(c) != "Nationals" or _dk(c.get("date")) <= y or _dk(c.get("date"))[0] != y[0]:
                continue
            s2 = _sig(c.get("name", "") + " " + k)
            if s2[1] == sig[1] and s2[2] == sig[2] and s2[3] == sig[3] and (s2[0] == sig[0] or not s2[0] or not sig[0]):
                best.append(k)
        return best

    def champ_team_label(self, name, local: bool, group_tids, tid_short, champ_tid=None, stage=None):
        """(display, captain, local alias tid)."""
        if not is_renamed(name):
            for tid in group_tids:
                if (self.teams[tid].get("name") or "").upper() == name.upper():
                    e = tid_short[tid]
                    return clean_team(name, self.state), None, e
            # renamed after winning Districts (Red Rock 2 became NV/WITHERSPOON/...): the league team whose roster
            # its Districts players share (Shirin, 2026-12-07: team pages show their own postseason)
            # NorCal-style areas keep club names through Sectionals, so another area's club sharing a few players
            # (Walnut Creek RC) is not one of ours: exact names only there
            if self.state in AREA_PLAYOFFS and stage in ("Sectionals", "Nationals"):
                return clean_team(name, self.state), None, None
            return clean_team(name, self.state), None, self.roster_match(champ_tid, group_tids, tid_short)
        area, cap = renamed_parts(name)
        alias = None
        # only our own state's or section's renamed teams can be one of our league teams: Southwest/Martinez at
        # Nationals is not LTF just because LTF's captain is also a Martinez (Hector Montalvo, Shirin 2026-12-08)
        ours = not area or area in self.own_areas()
        for tid in (group_tids if ours else []):
            for c in (self.teams[tid].get("captain") or "", self.teams[tid].get("co_captain") or ""):
                if c and cap and c.split()[-1].lower() == cap.split()[-1].lower():
                    alias = tid_short[tid]
                    break
            if alias:
                break
        if not alias and ours and champ_tid in self.origins:  # club team most of its players came from
            club = self.origins[champ_tid].upper()
            alias = next((tid_short[t] for t in group_tids if (self.teams[t].get("name") or "").upper() == club), None)
        if not alias and area in self.own_areas() and cap:
            # our own renamed team with no captain on record (NV/WITHERSPOON/... at Sectionals, INTERMOUNTAIN/WITHERSPOON/...
            # at Nationals): same captain in its renamed name, so the headline links its team page (Shirin, 2026-12-07)
            for tid in group_tids:
                tn = self.teams[tid].get("name") or ""
                if is_renamed(tn) and (renamed_parts(tn)[1] or "").lower().split()[-1:] == cap.lower().split()[-1:] and renamed_parts(tn)[1]:
                    alias = tid_short[tid]
                    break
        if area in self.own_areas() and area not in MA_AREA_NAMES and area != self.state_name and stage != "Nationals":  # the section's name only at Nationals
            area = self.area_of(champ_tid) or area
        if local and alias:
            return None, None, alias
        return area, cap, alias

    def own_areas(self) -> set:
        """Area names a renamed playoff team of ours can carry: the state, its section, and the section's short
        name (NORCAL/WANG/... is San Francisco's Goldman TC, Shirin 2026-12-09: its team page had no Sectionals
        or Nationals and its player's Nationals rows opened Utah's copy)."""
        s = {self.state_name, self.section, SECTION_SHORT.get((self.section or "").upper(), "")}
        if self.state not in AREA_SECTION:
            s.add("Intermountain")
        if AREA_SECTION.get(self.state) == "Mid-Atlantic":  # its championship teams are named by local area
            s |= {n for d, n in MA_AREAS.values() if d + "|" == self.prefix}
        return s - {"", None}

    def xstate_team(self, champ_tid, name):
        """Raw id of the other state's league team behind a playoff entry: the league team (not ours) that
        TennisLink lists as advancing to this event, by the same team name or captain (Shirin, 2026-12-08:
        Utah/Idaho/... playoff teams link their own state's team page)."""
        if not champ_tid or not champ_tid.startswith("CHAMP|"):
            return None
        key = "|".join(champ_tid.split("|")[1:3])
        cap = (renamed_parts(name)[1] or "").split()[-1:] if is_renamed(name) else []
        ours = (self.state_name or "").upper()
        cands = []
        for tid, t in (self.c.get("teams") or {}).items():
            if t.get("kind") != "league" or (t.get("district") or "").upper() in ("", ours):
                continue
            if not any(f"{c.get('name')}|{c.get('date')}" == key for c in t.get("champs") or []):
                continue
            cands.append(tid)
        if len(cands) > 1 or (cands and cap):  # a renamed team must match by name or captain, even as the only candidate
            nm = (name or "").upper()
            same = [x for x in cands if (self.c["teams"][x].get("name") or "").upper() == nm]
            if not same and cap:
                same = [x for x in cands if cap[0].upper() in (self.c["teams"][x].get("name") or "").upper().replace("-", "/").split("/")]
            if not same and cap:
                # a renamed Nationals team ("NORCAL/WANG/18&OVER4.5W") is its league team with that captain
                # (Shirin, 2026-12-09: NorCal's Nationals team opened a roster-only page with no USTA levels)
                same = [x for x in cands if any((self.c["teams"][x].get(f) or "").upper().split()[-1:] == [cap[0].upper()]
                                                for f in ("captain", "co_captain"))]
            cands = same
        return cands[0] if len(cands) == 1 else None

    def roster_match(self, champ_tid, group_tids, tid_short, need=3):
        """Site id of the league team sharing the most players with a playoff team (at least `need`), else None."""
        if not champ_tid:
            return None
        have = set()
        for m in self.matches.values():
            ts = m.get("teams") or []
            if champ_tid not in ts:
                continue
            side = ts.index(champ_tid)
            for ln in m.get("lines") or []:
                for n in ln.get("players_home" if side == 0 else "players_away") or []:
                    pid = self.pid(n, champ_tid)
                    if pid:
                        have.add(pid)
        if len(have) < need:
            return None
        best, bn, tie = None, 0, False
        for tid in group_tids:
            ro = {self.pid(r.get("name", ""), tid) for r in self.teams[tid].get("roster") or []} - {None}
            n = len(have & ro)
            if n > bn:
                best, bn, tie = tid, n, False
            elif n == bn and n:
                tie = True
        return tid_short.get(best) if best and bn >= need and not tie else None

    def area_of(self, champ_tid):
        if not champ_tid:
            return None
        cnt = Counter()
        for mid, m in self.matches.items():
            ts = m.get("teams") or []
            if champ_tid not in ts:
                continue
            side = ts.index(champ_tid)
            for ln in m.get("lines") or []:
                for n in ln.get("players_home" if side == 0 else "players_away") or []:
                    pid = self.pid(n, champ_tid)
                    a = ((self.c.get("people") or {}).get(pid) or {}).get("area")
                    if a:
                        cnt[a] += 1
            if sum(cnt.values()) > 12:
                break
        if not cnt:
            return None
        a = cnt.most_common(1)[0][0]
        return a.title() if a.isupper() else a

    @staticmethod
    def match_fits_league(m, lid, every_name=False):
        """False when a playoff match's team names (NorCal/Yang/18&Over3.5W) name another age, level or division
        than the league. Knockout flights carry generic names ("- National Semifinals/Final|10/27/2024") that
        collide across events, so a flight key alone can pull in another event's matches (Shirin, 2026-12-07)."""
        parts = lid.split("-")
        div = next((p.upper() for p in parts if p in ("w", "m", "x")), None)
        lv = set(re.findall(r"\d\.\d", lid))
        age = "18" if "tri" in parts else next((p for p in parts if p.isdigit()), None)
        # One side that fits is enough: TennisLink typos a team's name now and then (WY/FOSTER/TRILEVEL/3.5/4.0/4.5M
        # played the women's Tri-Level Sectionals, Shirin 2026-12-08: Seda's 11/15 match was missing); an event
        # collision has both sides from the other event.
        fit = miss = False
        for nm in (m.get("home"), m.get("away")):
            if not every_name and not is_renamed(nm or ""):
                continue
            a, tri, lvs, d = _sig(nm)
            if every_name and not a:  # NorCal team codes: "Napa Valley Tc 40AW3.5A" = 40+ women's 3.5
                c = re.search(r"(18|40|55|65|70)[AM][WMX]\d", (nm or "").upper().replace(" ", ""))
                a = c.group(1) if c else None
            if (d and div and d != div) or (lvs and lv and not (set(lvs) & lv)) or (a and age and a != age):
                miss = True
            elif (d and div) or (lvs and lv) or (a and age):  # a name with nothing to compare proves nothing
                fit = True
        return fit or not miss

    def attach_champs(self, lid, g, league, teams, tid_short, matches, champs, people):
        keys = self.champ_keys_for(g)
        by_stage = defaultdict(list)
        for k in keys:
            by_stage[_stage(self.champs[k])].append(k)
        sect = sorted(by_stage.get("Sectionals", []), key=lambda k: _dk(self.champs[k]["date"]))
        if sect and not by_stage.get("Nationals"):
            by_stage["Nationals"] = self.national_for(sect[-1])
        out = {}
        for stage in ("Playoffs", "Districts", "Regionals", "Sectionals", "Nationals"):
            ks = by_stage.get(stage) or []
            if self.state in AREA_SECTION and stage != "Nationals":
                # generic flight keys ("Women's 4.5|8/14/2026") are shared by every section's championship: keep
                # only our section's (Texas teams Houston and Abilene sat in NorCal's Sectionals)
                ks = [k for k in ks if AREA_SECTION_TL[self.state] in (self.champs[k].get("level") or "").upper()]
            if not ks:
                continue
            # NorCal holds one area playoff per area (SF, EB, LP, ...): each is its own Districts table, never one
            # table of every area's teams (Shirin, 2026-12-09)
            groups = [("", ks)]
            if self.state in AREA_PLAYOFFS and stage == "Districts":
                by_area = defaultdict(list)
                for k in ks:
                    by_area[_area_code(self.champs[k])].append(k)
                if len(by_area) > 1:
                    groups = sorted(by_area.items())
            if stage == "Playoffs":  # each area's own table
                by_area = defaultdict(list)
                for k in ks:
                    by_area[playoff_area(self.champs[k])].append(k)
                groups = sorted(by_area.items())
            for area, ks in groups:
                # one stage may be split over several TennisLink flights (pool + final rounds)
                mids = []
                for k in sorted(ks, key=lambda k: _dk(self.champs[k]["date"])):
                    for i in self.champs[k].get("match_ids") or []:
                        if "C" + i in self.matches and "C" + i not in mids and self.match_fits_league(self.matches["C" + i], lid, self.state in AREA_PLAYOFFS):
                            mids.append("C" + i)
                if not mids:
                    continue
                first = self.champs[sorted(ks, key=lambda k: _dk(self.champs[k]["date"]))[0]]
                cid = f"{lid}-{stage.lower()}" + (f"-{_slug(area)}" if area else "")
                local = stage in ("Playoffs", "Districts")
                names = {}
                # one team carries a different TennisLink key per flight of the stage (pool rounds 11/13, semifinal
                # and final 11/15): every key must reach the same page (Shirin, 2026-12-10: Elaine's 11/15 rows
                # were plain text)
                more = defaultdict(list)
                # NorCal-style areas keep club names at Sectionals and only exact names alias there, so those
                # entries are our own teams too (Shirin, 2026-12-10: Sectionals rows on NorCal pages were plain text)
                area_club = self.state in AREA_PLAYOFFS and stage == "Sectionals"
                for mid in mids:
                    m = self.matches[mid]
                    for i, side in enumerate(("home", "away")):
                        ct = (m.get("teams") or [None, None])[i]
                        nm = m.get(side, "")
                        if nm in names:
                            if ct and ct != names[nm][0] and ct not in more[nm]:
                                more[nm].append(ct)
                                disp, _cap, alias = names[nm][1]
                                if alias and (local or disp in self.own_areas() or area_club):
                                    self.po_raw.append((ct, alias))
                        else:
                            names[nm] = (ct, self.champ_team_label(nm, local, g["teams"], tid_short, ct, stage))
                            disp, _cap, alias = names[nm][1]
                            # our own team's playoff entry links its league team from player pages too (Shirin, 2026-12-08:
                            # playoff rows' team names weren't clickable); other states' teams never borrow a local page
                            if ct and alias and (local or disp in self.own_areas() or area_club):
                                self.po_raw.append((ct, alias))
                ms = [dict(self.matches[x], _id=x) for x in mids]
                key = lambda m, i: m.get("home" if i == 0 else "away")  # noqa: E731
                st = tally(ms, key)
                ordered = (knockout_order(ms, st, key) if stage == "Nationals"
                           else sectional_order(ms, st, key) if stage in ("Regionals", "Sectionals")
                           else order(st, None, ms, key))
                tlist = []
                nmap = {}
                for j, nm in enumerate(ordered):
                    ct, (disp, cap, alias) = names.get(nm, (None, (nm, None, None)))
                    row = {"k": j, "st": st[nm]}
                    if alias:
                        row["t"] = alias
                    elif ct:
                        row["ct"] = ct  # popped at write time: a roster-only page when no team page resolves
                        if more.get(nm):
                            row["cts"] = more[nm]  # the same team's keys from the stage's other flights
                        xr = None if local else self.xstate_team(ct, nm)
                        if xr:
                            row["xr"] = xr  # resolved to [st, year, season, team] once every state is built
                            for c in [ct] + more.get(nm, []):
                                self.po_xraw.append((c, xr))
                    if disp:
                        row["n"] = disp
                    if cap:
                        row["cap"] = cap
                        if ct in self.origins:  # the club most of its players came from, shown under the state (Shirin, 2026-12-02)
                            row["club"] = short_team(self.origins[ct], self.state)
                    tlist.append(row)
                    nmap[nm] = j
                dates = [self.matches[x]["date"] for x in mids]
                where = {"Playoffs": area or self.state_name, "Districts": area or self.state_name, "Sectionals": self.section or "Section",
                         "Regionals": "MD/DC" if " MD/DC " in first.get("name", "") else "VA/WV"}.get(stage, "")
                if stage == "Nationals":
                    where = f"{len(ordered)} sections"
                rounds = {}
                if stage == "Nationals":
                    last = max(_dk(d) for d in dates)
                    lm = [x for x in mids if _dk(self.matches[x]["date"]) == last and played(self.matches[x])]
                    if 0 < len(lm) <= 4:
                        for x in lm:
                            h, a = nmap.get(self.matches[x]["home"]), nmap.get(self.matches[x]["away"])
                            rounds[x] = ("Final" if {h, a} == {0, 1} else "3rd place" if {h, a} == {2, 3}
                                         else "Semifinal" if len(lm) > 2 else "")
                cms = []
                for x in sorted(mids, key=lambda x: (_dk(self.matches[x]["date"]), x)):
                    m = self.matches[x]
                    mo = self.match_out(x, people, ctx=cid)
                    mo["hk"], mo["ak"] = nmap.get(m.get("home")), nmap.get(m.get("away"))
                    if rounds.get(x):
                        mo["rd"] = rounds[x]
                    matches[x] = mo
                    cms.append(x)
                champs[cid] = {"cid": cid, "lid": lid, "stage": stage, "where": where, **({"area": area} if area else {}),
                               # the area picker's code for an area's own playoff (Shirin, 2026-12-28)
                               **({"ac": ac} if (ac := champ_area_code(self.state, {"area": area})) else {}),
                               "from": min(dates, key=_dk), "to": max(dates, key=_dk),
                               "teams": tlist, "mids": cms, "name": first.get("name", "")}
                out.setdefault(stage, cid)
                if area:
                    out.setdefault("areas", []).append(cid)  # every area's Districts table, in area order
                # how far each of our teams went (highest stage only)
                for row in tlist:
                    if row.get("t") and row["t"] in teams:
                        teams[row["t"]]["far"] = [stage, row["k"] + 1]
        league["champs"] = out


# ---------------------------------------------------------------------------
# USTA rating in effect on a match date (Shirin's option A, 2026-12-03): a year-end list takes over from
# its release, so late-season matches after it show the new level. 2027's release is known (Nov 30, 2026);
# earlier releases are assumed to be Dec 1 of the year before.
LIST_RELEASE = {2027: (2026, 11, 30)}
_YEAR_END: dict | None = None
GENDER: dict = {}  # crawl pid -> "M"/"F", set by build_directory before build_site runs
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _release(year: int) -> tuple:
    return LIST_RELEASE.get(year, (year - 1, 12, 1))


def _lvl_text(level, letter) -> str:
    mm = re.match(r"(\d\.\d)\s*([A-Z])?", f"{level or ''}{letter or ''}")
    return f"{mm.group(1)}{(mm.group(2) or '').lower()}" if mm else ""


def year_end_levels() -> dict:
    """{list year: {TennisLink par1: "3.5c"}} from every data/ntrp_<st>_<year>.json."""
    global _YEAR_END
    if _YEAR_END is None:
        from urllib.parse import parse_qs, unquote, urlparse
        _YEAR_END = defaultdict(dict)
        for f in sorted(DATA_DIR.glob("ntrp_*_*.json")):
            mm = re.match(r"ntrp_([a-z]{2})_(\d{4})\.json$", f.name)
            if not mm:
                continue
            for r in json.loads(f.read_text()):
                q = parse_qs(urlparse(r.get("history_url") or "").query).get("par1")
                t = _lvl_text(r.get("level"), r.get("rating_type"))
                if q and t:
                    _YEAR_END[int(mm.group(2))][unquote(q[0])] = t
                    dm = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", r.get("rating_date") or "")
                    if dm:
                        k = (unquote(q[0]), t)
                        dt = (int(dm.group(3)), int(dm.group(1)), int(dm.group(2)))
                        _RATED.setdefault(k[0], set()).add((_rated_season(dt), dt, t))
                        _LEVEL_DATE[k] = min(_LEVEL_DATE.get(k, dt), dt)
        # looked-up levels of new roster players fill in only where no list has them
        for f in sorted(DATA_DIR.glob("tl_rosters_*_*.json")):
            mm = re.match(r"tl_rosters_(\d{4})_[a-z]+\.json$", f.name)
            if not mm:
                continue
            for rows in roster_lookups(int(mm.group(1))).values():
                for r in rows:
                    q = parse_qs(urlparse(r["history_url"]).query).get("par1")
                    t = _lvl_text(r.get("level"), r.get("rating_type"))
                    if q and t:
                        _YEAR_END[int(mm.group(1))].setdefault(unquote(q[0]), t)
                        dm = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", r.get("rating_date") or "")
                        if dm:
                            dt = (int(dm.group(3)), int(dm.group(1)), int(dm.group(2)))
                            _LEVEL_DATE.setdefault((unquote(q[0]), t), dt)
                            _RATED.setdefault(unquote(q[0]), set()).add((_rated_season(dt), dt, t))
    return _YEAR_END


_RATED: dict = {}  # TennisLink par1 -> {(first season it rates, date, "3.0c")}, every dated rating any list shows
PAGE_YEARS: dict = {}  # TennisLink par1 -> {season: "3.0c"}, the ratings chart on that player's page


def _rated_season(dt: tuple) -> int:
    """The first season a rating counts for: a 12/31/2025 rating is the 2026 season's."""
    return dt[0] + 1 if dt[1:] == (12, 31) else dt[0]


def dated_letter(pid: str, level, year: int) -> str:
    """The letter of a level a player held in season `year`, "" when no list says. TennisLink's lists show the rating
    of the day they were read, so its date decides: Amy Pan's 4.0 C of 12/31/2025 says nothing about 2024, when her
    roster only says 4.0 (Shirin, 2026-12-28)."""
    year_end_levels()
    held = [x for x in _RATED.get(pid) or () if x[0] <= year]
    if not held or level is None:
        return ""
    t = max(held)[2]
    return t[3:] if abs(float(t[:3]) - float(level)) < 0.01 else ""


_LEVEL_DATE: dict = {}  # (TennisLink par1, "3.0c") -> earliest rating date any list shows for it
_LOOKUPS: dict = {}


def roster_lookups(year: int) -> dict:
    """{region code: [rating-list-style rows]} for registration-roster players on no ratings list, whose level,
    letter and date the Mac looked up by name ("lookup" on roster rows in data/tl_rosters_<year>_<code>.json,
    scrapers/tl_ntrp_lookup.py). They count like a year-`year` list row, so a new person shows their letter from
    the pull that found them (Shirin, 2026-12-25: Brenda Bourn on DTC4 showed a bare 3.0)."""
    if year not in _LOOKUPS:
        out: dict = defaultdict(list)
        seen: set = set()
        for f in sorted(DATA_DIR.glob(f"tl_rosters_{year}_*.json")):
            code = f.stem.rsplit("_", 1)[-1].lower()
            for t in (json.loads(f.read_text()).get("teams") or {}).values():
                for r in t.get("roster") or []:
                    lk = r.get("lookup") or {}
                    if lk.get("history_url") and lk.get("level") and (code, lk["history_url"]) not in seen:
                        seen.add((code, lk["history_url"]))
                        out[code].append({"name": lk.get("name") or r.get("name"), "level": lk["level"],
                                          "rating_type": lk.get("rating_type") or "",
                                          "rating_date": lk.get("rating_date") or "",
                                          "history_url": lk["history_url"]})
        _LOOKUPS[year] = dict(out)
    return _LOOKUPS[year]


@functools.lru_cache(maxsize=1)
def _dq_fixes() -> dict:
    """Confirmed mid-season disqualifications in data/rating_overrides.json: {(TennisLink id, year): "4.0d"}."""
    f = DATA_DIR / "rating_overrides.json"
    by_id = (json.loads(f.read_text()) if f.exists() else {}).get("_by_id") or {}
    return {(k, int(y)): f'{float(fix["level"]):.1f}d' for k, ys in by_id.items() for y, fix in ys.items()
            if fix.get("rating_type") == "D" and fix.get("from")}


def _dq_level(person: dict, year: int) -> str:
    """A disqualified player's D for that season, or "". It applies to the whole year, so matches before it came show it
    too (Shirin, 2026-12-28: a 2.5 roster that became a 4.0 D shows 4.0d in spring too)."""
    if not _dq_fixes():
        return ""
    k = person.get("tl_pid")
    if not k and (m := re.search(r"[?&]par1=([^&]+)", person.get("history_url") or "")):
        k = urllib.parse.unquote(m.group(1))
    return _dq_fixes().get((k, year), "")


def season_level(person: dict, year: int) -> str:
    """The player's level for a year-`year` crawl's season (P[3]). A crawl's own "level" is the rating TennisLink
    showed when it was crawled, which for a past year is often a later one (Danika Johnson's 2025 Fall 2.5 rows
    showed her 12/31/2025 3.0c; Shirin, 2026-12-03). When that rating was set at or after year-end `year`
    (or we can't date it) and the year's roster level differs, the roster level (no letter) is the one in effect."""
    if dq := _dq_level(person, year):
        return dq
    lv = _lvl_text(person.get("level"), None)
    try:
        n = float(person.get("ntrp") or 0)
    except ValueError:
        n = 0
    # the season the ratings chart on their page shows wins, and a letter only comes with a rating dated for that
    # season or before (Shirin, 2026-12-28: Amy Pan)
    pid = person.get("tl_pid") or _url_par1(person.get("history_url"))
    if on_page := (PAGE_YEARS.get(pid) or {}).get(year):
        return on_page
    if not lv:  # no rating on the list: the season's roster level (Shirin, 2026-12-09: Michele Kreuzberger)
        return roster_level(person)
    year_end_levels()
    dt = _LEVEL_DATE.get((pid, lv))
    if not (1.0 <= n <= 7.0) or abs(float(lv[:3]) - n) < 0.01:
        return lv if dt is None or _rated_season(dt) <= year else lv[:3] + dated_letter(pid, lv[:3], year)
    if dt is not None and dt < (year, 12, 31):
        return lv  # set during the year (a mid-year D or S): in effect for the season
    return f"{n:.1f}" + dated_letter(pid, n, year)


def _url_par1(url: str | None) -> str:
    from urllib.parse import parse_qs, urlparse
    return (parse_qs(urlparse(url or "").query).get("par1") or [""])[0]


def roster_level(person: dict) -> str:
    """A team roster's level for a player with no rating of their own ("3.5", no letter; Shirin 2026-12-03)."""
    try:
        x = float(person.get("ntrp") or 0)
    except ValueError:
        return ""
    return f"{x:.1f}" if 1.0 <= x <= 7.0 else ""


_OPP: dict | None = None


def opponent_roster_level(team_key: str, name: str) -> str:
    """The season level on an out-of-section opponent's team roster (data/opponent_rosters, crawled 2026-12-03;
    no letters), for a player with no rating of their own."""
    global _OPP
    if _OPP is None:
        from engine.crawl_history import norm_name
        _OPP = {}
        f = DATA_DIR / "opponent_rosters" / "rosters_2024_2026.json"
        if f.exists():
            for k, t in (json.loads(f.read_text()).get("teams") or {}).items():
                _OPP[k] = {norm_name(r.get("name") or ""): roster_level({"ntrp": r.get("level")})
                           for r in t.get("roster") or []}
    from engine.crawl_history import norm_name
    return (_OPP.get(team_key) or {}).get(norm_name(name or ""), "")


def usta_on(pid: str, date: str, year: int, season: str) -> str:
    """The USTA rating in effect for pid on date (m/d/yyyy) in the year-`year` crawl; season = its roster level."""
    try:
        mo, d, y = (int(x) for x in date.split("/"))
    except (ValueError, AttributeError):
        return season
    eff = y + 1 if (y, mo, d) >= _release(y + 1) else y
    # the roster level is the one the league used (a fall league already plays at next year's levels), so it
    # wins; a player with none takes the year-end list in effect on the date, or nothing (shIQ only)
    return season or year_end_levels().get(eff, {}).get(pid, "")


def _season_level(person: dict, year: int) -> str:
    return season_level(person, year)  # same text as P[3]


SEASON_U: dict = {}  # (crawl pid, year) -> that season's USTA level ("3.5c")
LINE_U: dict = {}  # (match id, crawl pid) -> USTA rating in effect on the match date
LINE_P: dict = {}  # (match id, crawl pid) -> that player's side's pre-match chance (whole %), for profile rows
# refit 2026-12-12 on NV + NorCal lines through June 2026, checked on July-December (said 85%, won 87% before;
# 84% now): singles 3.9 with a 3.5% upset floor, doubles 4.15 with 1%
XP_SLOPE_S, XP_SLOPE_D = 4.04, 4.21  # refit on the clean forward test (2026-12-16), half of 2026 / other half
XP_FLOOR_S, XP_FLOOR_D = 0.035, 0.01
# playoff lines are closer than the ratings say (clean forward test 2025-26: favourites at 80-90% won 80.5%, at
# 60-70% won 62.0%), so playoff odds use flatter curves, fit on the first half of 2025-26 playoff lines and checked
# on the second (doubles .2146 -> .2137, singles .2062 -> .2050). Ratings and Sharks don't use these.
XP_PO_SLOPE_S, XP_PO_SLOPE_D = 3.3, 3.6
LEVEL_PLAYED: dict = {}  # crawl pid -> highest NTRP level played (the display scale's evidence ceiling)


def line_win_pct(home: list, away: list, q: dict, ref: str | None = None, playoff: bool = False) -> int | None:
    """Home side's chance (whole %) to win a line, from everyone's pre-match shIQ: the display numbers go back to
    the engine scale first, a pair is the mean of its two. Same curve as the old dashboard's explorer "fav %"
    (Shirin, 2026-12-07: bring fav % back). None when anyone lacks a pre-match rating (mixed, unknowns)."""
    from engine.shiq_display import from_display
    from engine.ratings_v9 import win_probability
    if not home or not away or len(home) != len(away):
        return None
    side = []
    for ps in (home, away):
        v = []
        for p in ps:
            pre = (q.get(p) or [None])[0]
            if pre is None:
                return None
            # the engine number itself where we have it (display history is capped as of its date)
            raw = ((LINE_TL_E.get(p) or {}).get(ref) or [None])[0] if ref else None
            v.append(raw if raw is not None else from_display(pre, LEVEL_PLAYED.get(p)))
        side.append(sum(v) / len(v))
    # slope fit on NV 2024-26 lines (40,860; Brier): singles 3.5 (.1888 vs .1907 at the engine's settled 4.5),
    # doubles 4.0 (.1853 vs .1858); the display->engine mapping flattens the gaps a little
    s = len(home) == 1
    slope = (XP_PO_SLOPE_S if s else XP_PO_SLOPE_D) if playoff else (XP_SLOPE_S if s else XP_SLOPE_D)
    return round(100 * win_probability(side[0] - side[1], slope,
                                       floor=XP_FLOOR_S if s else XP_FLOOR_D))


ALIAS: dict = {}  # crawl alias pid -> the real person's crawl pid (build_directory._crawl_aliases)


def _canon_match(m: dict) -> dict:
    """A match with crawl aliases swapped for the real person, in sides, shIQ and DQ lists."""
    c = lambda x: ALIAS.get(x, x)  # noqa: E731
    lines = []
    for ln in m["lines"]:
        ln = dict(ln, h=[c(x) for x in ln["h"]], a=[c(x) for x in ln["a"]])
        for k in ("q", "u"):
            if ln.get(k):
                ln[k] = {c(p): v for p, v in ln[k].items()}
        for k in ("dq", "st"):
            if isinstance(ln.get(k), list):
                ln[k] = [c(x) for x in ln[k]]
        lines.append(ln)
    return dict(m, lines=lines)


def _playoff_done(c: dict, matches: dict) -> bool:
    """Every match played, or the last scheduled date has passed (a settled round robin skips its last match)."""
    import datetime as _dt
    ms = [matches.get(x) or {} for x in c.get("mids") or []]
    if all(m.get("r") for m in ms):
        return True
    dates = []
    for m in ms:
        try:
            mo, da, yr = (int(z) for z in str(m.get("d") or "").split("/"))
            dates.append(_dt.date(yr, mo, da))
        except ValueError:
            pass
    return bool(dates) and max(dates) < _dt.date.today()


def dq_level(text: str, tl_pid: str | None, year: int) -> str:
    """The season's rating of a player TennisLink marks (DQ), always a D (Shirin, 2026-12-28): the one in
    data/rating_overrides.json, else the season's level. A (DQ) that wasn't about their rating leaves it alone."""
    from engine.build_directory import _dq_not_rating, _overrides_by_id
    if tl_pid in _dq_not_rating(year):
        return text
    o = (_overrides_by_id().get(tl_pid or "") or {}).get(str(year)) or {}
    if o.get("rating_type") == "D":
        return f"{float(o['level']):.1f}d"
    return re.sub(r"[A-Za-z]$", "", str(text)).strip() + "d"


def _people_table(pids: set, crawl: dict, info: dict, year: int) -> dict:
    out = {}
    for pid in pids:
        person = (crawl.get("people") or {}).get(pid) or {}
        i = info.get(pid) or {}
        row = [name_case(person.get("name") or i.get("name") or ""), i.get("page")]
        # teams forming in registration play on the newest year-end list (2027 rosters: the Dec 2026 ratings;
        # Shirin, 2026-12-10), not the rating their last crawl showed
        reg = crawl.get("registration") or pid in (crawl.get("forming_people") or ())
        row.append((i.get("usta") or season_level(person, year)) if reg else season_level(person, year))
        row.append(round(float(i["shiq"]), 2) if i.get("shiq") is not None else None)
        row.append(i.get("bump"))
        row.append(i.get("usta") or None)  # newest year-end rating we have ("USTA now" on rosters)
        row.append(GENDER.get(pid) or "")  # their own gender: the ink their rating takes (P[7])
        out[pid] = row
    return out


def _bump_brief(b) -> list | None:
    """[direction up/down/hold, levels, confidence likely/maybe] for EoY Bump labels."""
    if not b or not isinstance(b, dict):
        return None
    call = b.get("call") or ""
    if call in ("up", "down"):
        return [call, b.get("levels") or 1, "likely"]
    if call in ("lean_up", "lean_down"):
        return [call[5:], 1, "maybe"]
    if call == "hold":
        return ["hold", 0, ""]
    return None


def _dkey(d):
    try:
        mo, dd, yy = (int(x) for x in str(d or "").split("/"))
        return (yy, mo, dd)
    except ValueError:
        return None


def _lvl_num(text) -> float | None:
    try:
        return float(str(text or "").split()[0])
    except (ValueError, IndexError):
        return None


_ENGINE = False  # True while team_strength picks Sharks on engine-scale numbers
# Sharks plays against a presumed strong opponent (Shirin, 2026-12-18: "your best lineup against presumed strong
# opponents"): the strongest other team in the flight, as its own Sharks doubles lines (engine mean per pair).
# tid -> [pair means], strongest first (Tri-Level: by line). Filled between two team_strength passes.
SHARKS_OPP: dict = {}
_OPP_CUR = None  # the opponent lines for the team being picked (engine pass only)
SHARKS_SPREAD_MIN = 0.05  # expected lines won a different lineup must add to replace the strongest one
SHARKS_KEEP = 0.25  # lineups within this pair-sum total of the strongest are rescored on expected lines won
LINE_TL_E: dict = {}  # line_tl on the engine scale (build_directory fills it)
ASOF_E: dict = {}  # ASOF on the engine scale, for Sharks picks
ASOF: dict = {}  # pid -> [(date key, shIQ after that line), ...] sorted (build_site fills it)
# Singles list and league Singles tab: the singles rating, never shIQ (Shirin, 2026-12-24)
SLINE_TL: dict = {}  # pid -> {"match id|line": [singles rating going in, after]}, display scale (build_directory fills it)
ASOF_S: dict = {}  # pid -> [(date key, singles rating after that line), ...] sorted (build_site fills it)
LINE_SS: dict = {}  # (match id, short line, pid) -> [going in, after] on a singles line


def _asof_s(pid, when, now):
    """pid's singles rating after their last singles line on or before `when`: `now` (today's number) when no singles
    line came later, None when they had no rated singles by then."""
    from bisect import bisect_right
    pts = ASOF_S.get(pid)
    i = bisect_right(pts, (when, float("inf"))) if pts and when else 0
    if not i:
        return None
    # today's number only for a date that is still recent; an old season keeps the number after its own last
    # singles line (2026-12-25: Brezya J Rhodes, last singles 5/2024, showed today's 3.92 on spring 2024 3.0 DTC2)
    t0 = _date.today()
    recent = (t0.year - when[0]) * 372 + (t0.month - when[1]) * 31 + (t0.day - when[2]) <= 62
    return now if i == len(pts) and now is not None and recent else pts[i - 1][1]


PAIR_RES: dict = {}  # (pid, pid) sorted -> [(date key, game share minus expected), ...] (build_directory fills it)
PAIR_SLOPE = 0.4     # game share per rating point near an even match (0.5 * K)
PAIR_PRIOR = 10      # shrink: a pair's chemistry = sum of residuals / (n + PAIR_PRIOR); 2-3 lines say little
PAIR_CAP = 0.3       # rating points, either way


PAIR_HALF = 120   # days: a line together counts half as much this long before `when` (Shirin, 2026-12-07:
                  # "there should be a fall off")


def _pair_w(d, when):
    age = (when[0] - d[0]) * 372 + (when[1] - d[1]) * 31 + (when[2] - d[2])
    return 0.5 ** (age / PAIR_HALF) if 0 <= age <= 372 else 0.0


def pair_chem(a, b, when) -> float:
    """How much better (+) or worse (-) a doubles pair has done together than their ratings expected, in
    rating points, from their lines in the year up to `when`, recent lines weighing more; shrunk toward 0
    for few (or old) matches."""
    rs = PAIR_RES.get(tuple(sorted((a, b))))
    if not rs or not when:
        return 0.0
    r = [(_pair_w(d, when), x) for d, x in rs if d <= when]
    r = [(w, x) for w, x in r if w]
    if len(r) < FAMILIAR_N:  # one or two lines together shouldn't push a weaker player in (Shirin, 2026-12-06:
        return 0.0          # Val + Melissa Hicks on a 6-1 6-0 win last July)
    sw = sum(w for w, _ in r)
    return max(-PAIR_CAP, min(PAIR_CAP, sum(w * x for w, x in r) / (sw + PAIR_PRIOR) / PAIR_SLOPE))


SING_RES: dict = {}; SING_PRIOR = 5; SING_CAP = 0.4; SING_DAYS = 744


def singles_form(p, when) -> float:
    """How much better (+) or worse (-) a player has done in singles than their rating expected, in rating
    points, from their singles lines in the two years up to `when`; shrunk toward 0 for few lines."""
    rs = SING_RES.get(p)
    if not rs or not when:
        return 0.0
    r = [x for d, x in rs if d <= when and (when[0] - d[0]) * 372 + (when[1] - d[1]) * 31 + (when[2] - d[2]) <= SING_DAYS]
    if not r:
        return 0.0
    return max(-SING_CAP, min(SING_CAP, sum(r) / (len(r) + SING_PRIOR) / PAIR_SLOPE))


SING_WIN: dict = {}  # pid -> [(date key, won - win chance)] per singles line (build_directory)


def singles_won_over(p, when) -> float:
    """Singles lines won beyond what the ratings expected, in the two years up to `when` (Sharks' near-tie key)."""
    if not when:
        return 0.0
    return sum(x for d, x in SING_WIN.get(p) or [] if d <= when
               and (when[0] - d[0]) * 372 + (when[1] - d[1]) * 31 + (when[2] - d[2]) <= SING_DAYS)


SING_FORM = 0.10  # times singles wins beyond expected over two years, shrunk by n + 5 (clean forward test on top of
# the no-singles penalty: better in every resample, Jan-Jun -> Jul-Dec 2026 and 2025 -> 2026; Shirin, 2026-12-23)


def singles_form(p, when=None) -> float:
    """Singles wins beyond expected in the two years up to `when` (default today), shrunk toward 0 by n + 5 lines."""
    if not when:
        t = _date.today()
        when = (t.year, t.month, t.day)
    xs = [x for d, x in SING_WIN.get(p) or [] if d <= tuple(when[:3])
          and (when[0] - d[0]) * 372 + (when[1] - d[1]) * 31 + (when[2] - d[2]) <= SING_DAYS]
    return sum(xs) / (len(xs) + 5)


FAMILIAR_W = 2.0  # familiar pair: recency-weighted lines together (3 recent, or more spread out)
FAMILIAR_N = 3        # pairs with this many lines together in the past year ...
FAMILIAR_BONUS = 0.035  # ... get this much on their pair sum (2024-26 lines: such pairs beat their
                        # ratings by ~0.007 game share vs -0.002 for first-time pairs)
# familiar pairs: 0.01 per recency-weighted line together, up to 0.10 (Shirin, 2026-12-16: Kami/Christina, 12
# lines on fall 3.5 DTC1, were split over a 0.03 chemistry difference); replaces the flat FAMILIAR_BONUS in Sharks
FAMILIAR_PER, FAMILIAR_MAX = 0.01, 0.10  # (old Sharks familiar bonus; replaced by FAMILIAR_FLAT)
# Sharks pair fit (Shirin, 2026-12-18: Sharks = "your best lineup against presumed strong opponents"): on the clean
# forward test a pair's record versus expectation (pair_chem) predicts nothing, in general or against stronger
# opponents (best weight 0), so it no longer picks players. Pairs who've played together in the past year win
# ~1.3 points more often than expected, flat with more lines: worth ~0.025 on the pair sum.
FAMILIAR_FLAT = 0.025
FAMILIAR_FULL = 10  # recency-weighted lines together for the full bonus; it builds up line by line so two pairs
                    # who've each played once never outscore a long-standing pair (Kyle/Val, 10 lines, 8.5 mixed)
MIXED_ORDER = 0.2     # mixed: pair sum + this per NTRP level the man is above the woman (Shirin, 2026-12-04:
                      # "you want the man to be the higher rated player"); refit with mxQ on 2025-26 mixed lines
                      # (engine/mxq.py MAN_ABOVE, was 0.085)


def pair_count(a, b, when) -> float:
    """Lines together in the year up to `when`, recent ones counting more (see PAIR_HALF)."""
    rs = PAIR_RES.get(tuple(sorted((a, b)))) or []
    return sum(_pair_w(d, when) for d, _ in rs if when and d <= when)


# Sharks: 0 = the engine number after the player's last line (a 365-day average looked better on 2026-12-16 but
# only on leaky numbers; on the clean forward test the latest number wins: .1924 vs .1955)
SMOOTH_DAYS = 0
LINE_NEAR = 0.10  # Sharks line order: pairs this close (mean engine shIQ) go where the captain played them


def _asof(pid, when, fallback):
    """pid's shIQ after their last line on or before `when` (a date key); fallback when none."""
    from bisect import bisect_right
    pts = (ASOF_E if _ENGINE else ASOF).get(pid)
    if _ENGINE and not when and SMOOTH_DAYS:
        _t = _date.today()  # a team with no match yet: the year up to today
        when = (_t.year, _t.month, _t.day)
    if not pts or not when:
        return fallback
    i = bisect_right(pts, (when, float("inf")))
    if _ENGINE and i and SMOOTH_DAYS:
        # Sharks picks on the player's average over the past year, not one hot or cold streak (Shirin,
        # 2026-12-16: Suzette's 4.64 peak put her at S1 over Tharika on winter 40+ 4.0 DTC3; on 2026 lines
        # the year's average predicts better than the latest number, Brier .1598 -> .1528 in doubles)
        cut = when[0] * 372 + when[1] * 31 + when[2] - SMOOTH_DAYS
        xs = [v for k, v in pts[:i] if k[0] * 372 + k[1] * 31 + k[2] > cut]
        if xs:
            return sum(xs) / len(xs)
    if not i or i == len(pts):
        return fallback
    # ASOF is already on the display scale, each line capped by the level evidence the player had then
    # (Shirin, 2026-12-15: date-by-date caps), so the number then is just that line's after-value
    return pts[i - 1][1]


_INFO_E: dict = {"src": None, "view": None}


def _engine_info(info: dict) -> dict:
    """info with engine-scale shIQ and singles offset in place of the display ones (built once per info)."""
    if _INFO_E["src"] is not info:
        _INFO_E["view"] = {p: ({**v, "shiq": v["eq"], "so": v.get("eso", 0.0)} if v.get("eq") is not None else v)
                           for p, v in info.items()}
        _INFO_E["src"] = info
    return _INFO_E["view"]


SINGLES_POINTS = 3.0  # singles lines in the last 6 months count 1, older ones up to 2 years 0.5
SINGLES_TIE = 0.0  # lineup totals this close count as a tie, broken by singles experience
SINGLES_NEAR = 2.0  # a near miss can still play singles when clearly stronger than every qualifier

LINE_FMT: dict = defaultdict(Counter)  # (season, tag, div, level) and coarser keys -> Counter of (singles, doubles)


def _fmt_keys(lg: dict) -> list:
    k = (lg.get("season"), lg.get("tag"), lg.get("div"), str(lg.get("level") or ""))
    return [k, k[:3], k[1:3]]


def note_line_format(lg: dict, m: dict) -> None:
    """Count one played match's line format for its league (only matches with every line in)."""
    labs = [ln.get("l") or "" for ln in m.get("lines") or []]
    ns, nd = sum(x.startswith("S") for x in labs), sum(x.startswith("D") for x in labs)
    if ns + nd:
        for k in _fmt_keys(lg):
            LINE_FMT[k][(ns, nd)] += 1


def line_format(lg: dict) -> tuple:
    """(singles, doubles) lines the league usually plays: same season + league + level, else the league at
    any level, else the league in any season; 2 singles + 3 doubles when nothing has been played."""
    for k in _fmt_keys(lg):
        c = LINE_FMT.get(k)
        if c:
            return c.most_common(1)[0][0]
    return 2, 3


def odds_inputs(p, v: dict) -> tuple:
    """(engine shIQ, internal mxQ or None, mixed lines rated): the numbers Matchups' chances run on (people.js [7]-[9])
    and upcoming matches' "fp" too, so the two always agree (Shirin, 2026-12-22: DTC3 vs Life Time said 93% on the
    schedule and 89% on Matchups). "eq" is the engine's own number; undoing the rounded display one is the fallback."""
    from engine.shiq_display import from_display
    e = v.get("eq")
    if not isinstance(e, (int, float)):
        e = from_display(v["shiq"], LEVEL_PLAYED.get(p)) if isinstance(v.get("shiq"), (int, float)) else None
    return (round(e, 3) if e is not None else None), _mxq.NOW.get(p), _mxq.N.get(p, 0)


NO_SINGLES_PEN = 0.40  # singles strength lost by a doubles player with no singles (fit Jan-Jun 2026, graded Jul-Dec)
NO_SINGLES_FULL = 5   # the penalty fades out by this many singles lines in the past two years


def no_singles_penalty(sn: int, dn: int) -> float:
    """Doubles players playing their first singles lose ~11 points more often than their shIQ says (2025-26, 200
    lines with 30+ doubles: predicted 49.9%, won 39.0%). Full penalty at 0 singles and 30+ doubles, scaled down
    with fewer doubles lines and gone at 5 singles lines. Clean forward test, fit on Jan-Jun 2026 and graded on
    Jul-Dec singles: Brier .17728 -> .17444 (2025 fits smaller, 0.24 at under 3: its two-year window held only one
    year of our data, so "no singles" there included people who played singles before 2024). Shirin, 2026-12-23:
    Dan Michalski, never plays singles, was 71% over Nabil Nassri, a singles player; "don't shy away"."""
    if sn >= NO_SINGLES_FULL:
        return 0.0
    return NO_SINGLES_PEN * min(dn, 30) / 30 * (NO_SINGLES_FULL - sn) / NO_SINGLES_FULL


def singles_inputs(p, v: dict) -> tuple:
    """(singles strength on the engine scale, rated singles lines): people.js [10], [11]."""
    e = odds_inputs(p, v)[0]
    n = int(v.get("sn") or 0)
    if e is None:
        return None, n
    return round(e + float(v.get("eso") or 0.0) - no_singles_penalty(n, int(v.get("dn") or 0))
                 + SING_FORM * singles_form(p), 3), n


def _mixed_pair(ps: list, info: dict):
    """(strength, fewest mixed lines) of a mixed pair, exactly as assets/site.js TM.mixedChance reads people.js."""
    vals = []
    for p in ps:
        v = info.get(p) or {}
        e, mx, n = odds_inputs(ALIAS.get(p, p), v)
        m = re.match(r"\s*(\d+(?:\.\d+)?)", str(v.get("usta") or ""))
        lv = float(m.group(1)) if m else None
        mx = mx if mx is not None else e if e is not None else lv - 0.25 if lv is not None else None
        if mx is None:
            return None
        vals.append((mx, n, lv, v.get("g") or ""))
    (a, na, la, ga), (b, nb, lb, gb) = vals
    up = (la - lb if ga == "M" else lb - la) if ga and gb and ga != gb and la and lb else 0.0
    return (a + b) / 2 + _mxq.MAN_ABOVE * up / 2, min(na, nb)


def team_strength(tid: str, team: dict, matches: dict, info: dict, league: dict,
                  people: dict | None = None) -> dict:
    """See _team_strength. Sharks picks the lineup on engine-scale shIQ (Shirin, 2026-12-08: "the display
    number is ONLY for display; models and decisions use our internal numbers"); the averages, roster
    "then" numbers and the numbers shown beside each Sharks player stay on the display scale."""
    global _ENGINE, _OPP_CUR
    out = _team_strength(tid, team, matches, info, league, people)
    _ENGINE, _OPP_CUR = True, SHARKS_OPP.get(tid)
    try:
        eng = _team_strength(tid, team, matches, _engine_info(info), league, people)
    finally:
        _ENGINE, _OPP_CUR = False, None
    # engine doubles lines (mean per pair, in line order), for this team's flight-mates' opponent profile
    out["_eskl"] = [sum(v) / len(v) for ln, _, v in eng.get("skl") or [] if ln.startswith("D") and v and None not in v]
    # the Sharks lineup's players at today's engine shIQ, for an upcoming match's chance (match_chances)
    # singles lines use singles strength (people.js [10]), as Matchups does (Shirin, 2026-12-23: "they should match")
    out["_ep"] = [[ln, [(singles_inputs if ln.startswith("S") else odds_inputs)(ALIAS.get(p, p), info.get(p) or {})[0]
                        for p in ps]] for ln, ps, _ in eng.get("skl") or []]
    if league.get("div") == "X":  # mixed: mxQ pairs, one (strength, fewest mixed lines) a line
        out["_ep"] = [[ln, [_mixed_pair(ps, info)], "X"] for ln, ps, _ in eng.get("skl") or [] if len(ps) == 2]
    out["_et"] = eng.get("_et")
    out["_es"] = eng.get("_es")
    out["_sd"] = eng.get("_sd")
    if not eng.get("skl"):
        out["sk"], out["skl"] = eng.get("sk"), eng.get("skl")
        return out
    last_ = max((k for k in (_dkey(m.get("d")) for m in matches.values() if tid in (m.get("h"), m.get("a"))) if k),
                default=None)
    mx_when = last_ or (9999, 12, 31)  # no match yet (registration): today's mxQ (Shirin, 2026-12-13: DTC3 showed shIQ)

    def shown(p, singles):
        if league.get("div") == "X" and _mxq.DISP.get(p):  # mixed: display mxQ as of then
            v = _mxq.disp_asof(p, mx_when)
            if v is not None:
                return round(v, 2)
        # a singles spot shows the singles number Team matchups shows for that player ("sd"), when they have one
        # (Shirin, 2026-12-25)
        sd = (eng.get("_sd") or {}).get(p)
        if singles and sd and sd[0] is not None:
            return sd[0]
        i = info.get(p) or {}
        v = _asof(p, last_, float(i["shiq"])) if i.get("shiq") is not None else None
        if v is None:
            return None
        return round(v + (float(i.get("so") or 0.0) if singles else 0.0), 2)
    skl = [[ln, ps, [shown(p, ln.startswith("S")) for p in ps]] for ln, ps, _ in eng["skl"]]
    vals = [x for _, _, vs in skl for x in vs if x is not None]
    out["skl"] = skl
    out["sk"] = round(sum(vals) / len(vals), 3) if vals else None
    return out


def _team_strength(tid: str, team: dict, matches: dict, info: dict, league: dict,
                  people: dict | None = None) -> dict:
    """Team strength numbers for the team page (Shirin, 2026-12-04; tested on 2024-26 team matches):
    ta  Team avg: mean shIQ of everyone on the roster or in its lines.
    la  Lineup Avg: shIQ weighted by lines played for this team; only once the team has played
        2 matches (before that the roster number predicts as well), else None. lan = matches played.
    sk  Sharks: the lineup we think wins the most: singles spots filled by singles shIQ, doubles
        spots by shIQ, each player once; the number is the mean over the spots.
        skl = [[line, [pids], [values]], ...]. Mixed, combo and Tri-Level flights use the
        strongest LEGAL lineup (_sharks_ruled)."""
    lines_by: dict = defaultdict(int)
    lines_s: dict = defaultdict(int)  # of those, singles lines
    d_use: dict = defaultdict(list)  # pid -> doubles line numbers played for this team
    pair_use: dict = defaultdict(list)  # sorted pair -> doubles line numbers they played together for this team
    played = 0
    n_s = n_d = 0
    for m in matches.values():
        side = "h" if m.get("h") == tid else "a" if m.get("a") == tid else None
        if not side:
            continue
        for ln in m.get("lines") or []:
            lab = ln.get("l") or ""
            num = int(lab[1:]) if lab[1:].isdigit() else 0
            if lab.startswith("S"):
                n_s = max(n_s, num)
            elif lab.startswith("D"):
                n_d = max(n_d, num)
                if num:
                    for p in ln.get(side) or []:
                        d_use[p].append(num)
                    if len(ln.get(side) or []) == 2:
                        pair_use[tuple(sorted(ln[side]))].append(num)
            if ln.get("w") in ("h", "a"):
                for p in ln.get(side) or []:
                    if not str(p).startswith("~"):
                        lines_by[p] += 1
                        if lab.startswith("S"):
                            lines_s[p] += 1
        if m.get("r"):
            played += 1
    pids = [p for p, _ in team.get("ro") or [] if p and not str(p).startswith("~")]
    pids += [p for p in lines_by if p not in pids]
    sq = {p: float((info.get(p) or {}).get("shiq")) for p in pids if (info.get(p) or {}).get("shiq") is not None}
    mixed_t = league.get("div") == "X"
    if mixed_t and not _ENGINE:
        # mixed teams show mxQ (Shirin, 2026-12-10): each player's latest display mxQ, shIQ when they have none
        sq = {p: v for p in pids if (v := _mxq.disp_asof(p, (9999, 12, 31)) if _mxq.DISP.get(p) else sq.get(p)) is not None}
    out = {"ta": round(sum(sq.values()) / len(sq), 3) if sq else None, "la": None, "lan": played,
           "sk": None, "skl": None}
    tot = sum(lines_by[p] for p in sq)
    if played >= 2 and tot:
        # singles lines count at the player's singles rating (the roster's pink singles number), doubles lines at
        # shIQ (Shirin, 2026-12-25: "to be technically correct we should use their singles ratings")
        def at_line(p):
            v = (info.get(p) or {}).get("ssq")
            s_v = float(v) if v is not None and not mixed_t and not _ENGINE else sq[p]
            return sq[p] * (lines_by[p] - lines_s[p]) + s_v * lines_s[p]
        out["la"] = round(sum(at_line(p) for p in sq) / tot, 3)
    last_ = max((k for k in (_dkey(m.get("d")) for m in matches.values() if tid in (m.get("h"), m.get("a"))) if k),
                default=None)
    # a team with no match yet (registration) rates on today's mxQ (Shirin, 2026-12-13: DTC3's Sharks showed shIQ)
    mx_when = last_ or (9999, 12, 31)

    def _then(p, v):
        x = _mxq.disp_asof(p, mx_when) if mixed_t and not _ENGINE else None
        return x if x is not None else _asof(p, last_, v)
    sq = {p: _then(p, v) for p, v in sq.items()}  # Sharks: ratings as of the team's last match
    if _ENGINE and league.get("div") == "X":
        # mixed Sharks pick on mxQ: shIQ plus each player's mixed offset as of then; mixed-only players (no
        # shIQ) join at their mxQ (Shirin, 2026-12-10)
        sq = {p: v + _mxq.offset_asof(p, mx_when) for p, v in sq.items()}
        for p in pids:
            if p not in sq and p in _mxq.BASE:
                sq[p] = _mxq.BASE[p] + _mxq.offset_asof(p, mx_when)
    # roster "then" shIQ (Shirin, 2026-12-07: shIQ then and now on rosters, like USTA): the as-of number, or
    # None for players with no rated line on or before the team's last match
    from bisect import bisect_right
    out["_then"] = {p: (round(v, 2) if last_ and bisect_right(ASOF.get(p) or [], (last_, float("inf"))) else None)
                    for p, v in sq.items()}
    if _ENGINE and last_:
        # the numbers Matchups' Teams tab plays a finished team with (Shirin, 2026-12-22: "evaluate them based on
        # that team at that point in time"): engine shIQ then; mixed teams, mxQ then and mixed lines rated by then
        out["_et"] = {p: [round(v, 3), bisect_right(_mxq.OFF.get(p) or [], (last_, float("inf")))] if mixed_t else round(v, 3)
                      for p, v in sq.items()}
    if mixed_t and not _ENGINE:
        out["_then"] = {p: (round(x, 2) if (x := _mxq.disp_asof(p, last_)) is not None else None) for p in sq}
    if not n_d and not n_s:
        # no matches yet: the league's usual format (Shirin, 2026-12-14: 40+ plays one singles line, not two)
        n_s, n_d = line_format(league)
    lvtxt = str(league.get("level") or "")
    lv = _lvl_num(lvtxt.replace("/", " "))
    tri = "/" in lvtxt or "TRI" in str(league.get("tag") or "").upper()
    mixed = league.get("div") == "X"
    combo = lv is not None and lv > 5.5 and not tri
    # singles spots: not for a player whose last singles line was over a year before the team's last
    # match AND at a lower level than the team's (Shirin, 2026-12-04: Mary Lind's last singles was 3.5
    # in 9/2025, so not on a fall 2026 4.0 team). A player who played only singles that year (no
    # doubles line) doesn't get a doubles spot. Others fill in only when there aren't enough.
    last = max((k for k in (_dkey(m.get("d")) for m in matches.values() if tid in (m.get("h"), m.get("a"))) if k),
               default=None)
    if last is None:
        # a team with no matches yet (a new season) judges singles duty from today, not from nothing (Shirin,
        # 2026-12-11: Tanya Hale, 0 singles in 214 lines, at S1 on winter 2027 Red Rock 2)
        _t = _date.today()
        last = (_t.year, _t.month, _t.day)

    def within(k):
        return bool(k and last and (last[0] - k[0]) * 372 + (last[1] - k[1]) * 31 + (last[2] - k[2]) <= 372)

    def recent(p):
        return within((info.get(p) or {}).get("ls"))

    def singles_ok(p):
        # within a year at any level, or within 18 months at the team's level or higher (Shirin, 2026-12-04:
        # Christina Drees' last singles was spring 2024, so not on the spring 2026 3.5 team)
        r = info.get(p) or {}
        k = r.get("ls")
        grace = bool(k and last and (last[0] - k[0]) * 372 + (last[1] - k[1]) * 31 + (last[2] - k[2]) <= 558)
        return recent(p) or (grace and r.get("sl") is not None and lv is not None and r["sl"] >= lv - 1e-9)

    def singles_only(p):
        return recent(p) and not within((info.get(p) or {}).get("ld"))

    def by_usage(skl):
        """chosen doubles pairs onto lines: strongest pair first; among pairs within LINE_NEAR of each other,
        the one the captain played on a higher line goes first (Shirin, 2026-12-04, Christine; 2026-12-16)."""
        d = [x for x in skl if x[0].startswith("D")]
        if len(d) < 2:
            return skl
        def use(ps):
            # where the captain played this pair: together 2+ times for this team -> their mean line there;
            # otherwise the usual line of the partner who plays higher (Shirin, 2026-12-19: averaging put Anna/Emmy
            # above Shi/Kim on spring 3.0 DTC3, though Shi played D1 in 4 of 5 lines); None if neither has lines
            pu = pair_use.get(tuple(sorted(ps))) or []
            if len(pu) >= 2:
                return sum(pu) / len(pu)
            v = [sum(d_use[p]) / len(d_use[p]) for p in ps if d_use.get(p)]
            return min(v) if v else None

        def strength(ps):
            return sum(sq.get(p, 0.0) for p in ps) / len(ps)
        # strongest pair on D1 (Shirin, 2026-12-16: Shi/Rachel, far the stronger pair, sat at D2 on fall 3.0
        # DTC2 because one D3 night pulled their mean line down); the captain's usage only breaks near-ties
        # (pairs within LINE_NEAR of each other: Shi/Darian at D1 on spring 3.0 DTC3, rated 0.05 lower)
        d = sorted(d, key=lambda x: -strength(x[1]))
        moved = True
        while moved:
            moved = False
            for i in range(len(d) - 1):
                ua, ub = use(d[i][1]), use(d[i + 1][1])
                if strength(d[i][1]) - strength(d[i + 1][1]) <= LINE_NEAR + 1e-9 and ua is not None \
                        and ub is not None and ub < ua - 1e-9:
                    d[i], d[i + 1] = d[i + 1], d[i]
                    moved = True
        d = [[f"D{i + 1}", x[1], x[2]] for i, x in enumerate(d)]
        return [x for x in skl if not x[0].startswith("D")] + d

    if tri or mixed or combo:
        ok_d = {p: v for p, v in sq.items() if not singles_only(p)}
        out.update(_sharks_ruled(ok_d, people or {}, n_d, lvtxt, lv, tri, mixed, last)
                   or _sharks_ruled(sq, people or {}, n_d, lvtxt, lv, tri, mixed, last))
        if out.get("skl") and not tri:  # Tri-Level lines are fixed by level
            out["skl"] = by_usage(out["skl"])
        return out
    if lv is None:
        return out
    need = n_s + 2 * n_d
    if len(sq) < need:
        return out
    # singles strength = the (as-of) shIQ plus the player's singles offset, shrunk toward 0 when it rests on few
    # singles matches, all on the display scale
    # (no singles-form penalty any more: it didn't predict singles results once the rating is known, and it kept
    # Tharika Irvin, 47-9 in singles, off S1 on winter 40+ 4.0 DTC3; Shirin, 2026-12-16)
    # minus the no-singles penalty: doubles players with under 3 singles lines (Shirin, 2026-12-23, picked for
    # Matchups and Sharks)
    def _sn(p):  # singles lines on or before the team's last match (all of them for a team yet to play)
        # (rated lines today, less the singles days after it: "sx" holds one entry a day and level)
        n = int((info.get(p) or {}).get("sn") or 0)
        if last:
            n -= sum(1 for y, mo, d, fl in (info.get(p) or {}).get("sx") or [] if (y, mo, d) > tuple(last[:3]))
        return max(n, 0)
    ss = {p: sq[p] + float((info.get(p) or {}).get("so") or 0.0)
          - no_singles_penalty(_sn(p), int((info.get(p) or {}).get("dn") or 0))
          for p in sq}
    # ...plus singles form: these replace the singles-duty gates (Shirin, 2026-12-23)
    ss = {p: ss[p] + SING_FORM * singles_form(p, last) for p in ss}
    if _ENGINE:
        # singles strength as Sharks saw it, for Matchups' Teams tab on finished teams (team "es", beside "et")
        out["_es"] = {p: round(v, 3) for p, v in ss.items()}
        # and the singles rating people see (no penalty), with the singles lines behind it: singles lines in Team
        # matchups show it (team "sd"; Shirin, 2026-12-23)
        # (2026-12-25: the same singles number as the roster's pink singles chip and the singles lines, as of the
        # team's last match: today's number on the engine scale skipped the date-by-date display cap, so Kelly
        # Elwart showed 3.98 on a 2025 3.5 team where her shIQ then was 3.44)
        def _sdv(p):
            v = (info.get(p) or {}).get("ssq")
            x = _asof_s(p, last, float(v) if v is not None else None) if _sn(p) else None
            return round(x, 2) if x is not None else None
        out["_sd"] = {p: [_sdv(p), _sn(p)] for p in sq}
    # first choice (Shirin, 2026-12-05): players on "active duty" in singles: singles for this team, or
    # singles on any other team (any level) within about a season (186 days) of this team's last match
    # (Maria Allen played S1 at 3.5 while her 3.0 team only used her in doubles)
    team_sn = Counter(p for m in matches.values() if tid in (m.get("h"), m.get("a"))
                      for ln in m.get("lines") or [] if (ln.get("l") or "").startswith("S")
                      for p in ln.get("h" if m.get("h") == tid else "a") or [])
    team_s = set(team_sn)
    # the captain's own choices count too: +0.02 per singles line WON for this team, up to 5 (Shirin, 2026-12-04:
    # Yari plays way more singles than Emmy; 2026-12-19: Michelle Meert, 2-3 at S1 on fall 3.5 DTC2, shouldn't
    # earn the full bonus for being sent out and losing)
    team_sw = Counter(p for m in matches.values() if tid in (m.get("h"), m.get("a"))
                      for ln in m.get("lines") or [] if (ln.get("l") or "").startswith("S")
                      and ln.get("w") == ("h" if m.get("h") == tid else "a")
                      for p in ln.get("h" if m.get("h") == tid else "a") or [])
    spick = {p: ss[p] + 0.02 * min(team_sw.get(p, 0), 5) for p in ss}

    def singles_now(p):
        if p in team_s:
            return True
        # comfortable in singles (Shirin, 2026-12-14): "you've played it enough recently to be thrown in, or
        # within recent enough history you played it all the time, like an old friend". Singles lines in the
        # last six months count 1, older ones up to two years back count half; 3 points makes a singles player
        # (3 in six months, or 6 in two years, or a mix). Morgan Daley (1 line in two years) is out; Tina Back
        # (10 lines, last one ten months ago) is in.
        return singles_points(p) >= SINGLES_POINTS

    def singles_recent(p):
        # at least one singles line in the last six months (a near miss must be playing singles now: Arika
        # Carrier's four singles lines were all a year ago, at 3.0)
        return any(0 <= (last[0] - y) * 372 + (last[1] - mo) * 31 + (last[2] - d) <= 186
                   for y, mo, d, fl in (info.get(p) or {}).get("sx") or []) if last else False

    def singles_year(p):
        # a singles line within a year of the team's last match (of today, for a team yet to play)
        return any(0 <= (last[0] - y) * 372 + (last[1] - mo) * 31 + (last[2] - d) <= 372
                   for y, mo, d, fl in (info.get(p) or {}).get("sx") or []) if last else False

    def singles_points(p):
        if not last:
            return 0.0
        ago = [(last[0] - y) * 372 + (last[1] - mo) * 31 + (last[2] - d)
               for y, mo, d, fl in (info.get(p) or {}).get("sx") or [] if (y, mo, d) <= last]
        return sum(1.0 if a <= 186 else 0.5 for a in ago if a <= 744)

    # players who played singles for THIS team come first; singles elsewhere only fills in (Shirin,
    # 2026-12-06: Stacia Walker at S1 on summer 4.0 DTC, where Samantha and Alex played the singles)
    cand = [p for p in sq if p in team_s]
    # ...unless someone on singles duty elsewhere is clearly the better singles player (Shirin, 2026-12-06:
    # Megan Bell over Michelle Meert on fall 3.5 DTC2; but Samantha, not Stacia, on summer 4.0 DTC)
    top_team = max((ss[p] for p in cand), default=None)
    # no singles-duty gate any more: the no-singles penalty and singles form are in ss (Shirin, 2026-12-23);
    # someone from outside the team's singles still has to be clearly better
    # (2026-12-23: and has played singles lately; with no singles record, a strong doubles player like Jennifer
    # Covington took S1 from the team's own singles player)
    # (2026-12-25: an outsider also needs a singles line in the past year)
    cand += [p for p in sq if p not in cand and singles_now(p) and singles_year(p) and top_team is not None
             and ss[p] >= top_team + 0.15]
    # a team short of its own singles players fills from people who play singles, recent first (2026-12-23: with
    # anyone allowed, the line math parked a weak doubles player with no singles at S1, Shannon Demus on spring 3.0
    # Club Ridges, so it can keep stronger players in doubles)
    # people with singles in the past year come before "old friends" whose last singles was longer ago (Shirin,
    # 2026-12-25: Dorothea Cheng, no singles since 4/2025, at S1 on winter 40+ 4.0 DTC2 over Tharika, Mari and Alex,
    # who all played lots of singles this year)
    if len(cand) < n_s:
        cand += [p for p in sq if p not in cand and singles_now(p) and singles_year(p)]
    if len(cand) < n_s:
        cand += [p for p in sq if p not in cand and singles_now(p)]
    if len(cand) < n_s:
        cand += [p for p in sq if p not in cand and singles_ok(p)]
    if len(cand) < n_s:
        cand += sorted((p for p in sq if p not in cand), key=lambda p: -sq[p])[:n_s - len(cand)]
    def singles_lines_2y(p):
        return sum(1 for y, mo, d, fl in (info.get(p) or {}).get("sx") or []
                   if last and 0 <= (last[0] - y) * 372 + (last[1] - mo) * 31 + (last[2] - d) <= 744)

    from itertools import combinations
    combos = []
    for singles in combinations(sorted(cand), n_s):
        rest = sorted((p for p in sq if p not in singles), key=lambda p: (singles_only(p), -sq[p]))[:2 * n_d]
        # every line is one point: a singles player carries a whole line, a doubles player half of one
        # (Shirin, 2026-12-05: why Michelle Meert at S1 over Val, Megan or Chantel?)
        total = sum(spick[p] for p in singles) + 0.5 * sum(sq[p] for p in rest)
        # near-tie key: singles wins beyond what the ratings expected over two years (Shirin, 2026-12-19: Michelle
        # Meert, 2-3 in 2026 singles against 4.2 expected, took S1 over Megan Bell on singles "experience")
        # (2026-12-23: in close 2026 singles lines, wins beyond expected picked the winner 49% of the time, no
        # better than a coin; singles record 50%, more singles lines 51.5%, the higher strength 52%. Shirin picked
        # no tie window: the best total wins; singles experience only settles exact ties)
        combos.append((total, sum(singles_lines_2y(p) for p in singles), sorted(singles, key=lambda p: -ss[p]), rest))
    top = max(c[0] for c in combos)
    # near tie: the players who have beaten their singles odds most take the singles spots (Shirin, 2026-12-16: Yari, 27.5
    # singles points, over Shi, 7.5, on 2027 40+ 3.5 All In 1; singles experience doesn't predict singles
    # results either way once the rating is known, so it only breaks ties)
    total, _pts, singles, dbl = max((c for c in combos if c[0] >= top - SINGLES_TIE), key=lambda c: (c[1], c[0]))
    out["sk"] = round((sum(ss[p] for p in singles) + sum(sq[p] for p in dbl)) / need, 3)
    # who plays with whom: the best pairing of the top doubles players plus a few more, counting each
    # pair's chemistry (their record together vs what their ratings expected)
    pool = sorted((p for p in sq if p not in singles), key=lambda p: (singles_only(p), -sq[p]))[:2 * n_d + 4]
    dr = _sharks_ruled({p: sq[p] for p in pool}, people or {}, n_d, lvtxt, lv, False, False, last, plain=True)
    if dr.get("skl"):
        out["sk"] = round((sum(ss[p] for p in singles) + dr["sk"] * 2 * n_d) / need, 3)
        out["skl"] = [[f"S{i + 1}", [p], [round(ss[p], 2)]] for i, p in enumerate(singles)] + dr["skl"]
        out["skl"] = by_usage(out["skl"])
        return out
    out["skl"] = ([[f"S{i + 1}", [p], [round(ss[p], 2)]] for i, p in enumerate(singles)] +
                  [[f"D{i + 1}", dbl[2 * i:2 * i + 2], [round(sq[x], 2) for x in dbl[2 * i:2 * i + 2]]]
                   for i in range(n_d)])
    out["skl"] = by_usage(out["skl"])
    return out


def _sharks_ruled(sq: dict, people: dict, n_d: int, lvtxt: str, lv, tri: bool, mixed: bool,
                  when=None, plain: bool = False) -> dict:
    """Strongest legal doubles lineup for flights with level rules (Shirin, 2026-12-04), using each
    player's NTRP level for the season (people row [2]) and gender (row [6]):
      combo (e.g. 7.0): a pair's levels add up to at most the combo; no player above combo/2 + 0.5
      mixed: one man + one woman per pair, levels at most 1.0 apart, plus the combo rules
      Tri-Level (e.g. 3.0/3.5/4.0): D1 is the top level's line, D2 the middle, D3 the bottom; a
        player fills their own level's line or one level up. Mixed Tri-Level (6.0/7.0/8.0): the
        lines are combo levels; a man + woman pair (at most 1.0 apart) fills its own combo's line or one up.
    Returns {"sk", "skl"} or {} when no legal lineup exists."""
    lvl, gen = {}, {}
    for p in sq:
        row = people.get(p) or []
        x = _lvl_num(str(row[2] if len(row) > 2 else "")[:3])
        if x is not None or plain:
            lvl[p] = x
            gen[p] = (row[6] if len(row) > 6 else "") or ""
    pool = sorted(lvl, key=lambda p: -sq[p])
    if plain:  # no level rules: best pairing of these players (partner chemistry decides who plays with whom)
        line_lv = [0.0] * n_d
    elif tri:
        levels = sorted({float(x) for x in re.findall(r"\d\.\d", lvtxt)}, reverse=True)
        line_lv = (levels + [levels[-1]] * n_d)[:n_d] if levels else []
    else:
        line_lv = [lv] * n_d
    if not plain and (not line_lv or lv is None and not tri):
        return {}

    def ok(a, b, i):
        if plain:
            return True
        if mixed and ({gen[a], gen[b]} != {"M", "F"} or abs(lvl[a] - lvl[b]) > 1.0 + 1e-9):
            return False  # mixed pair: one man + one woman, at most 1.0 apart (Shirin, 2026-12-04)
        if tri and line_lv[i] > 5.5:
            # Mixed Tri-Level (e.g. 6.0/7.0/8.0): each line is a combo level; a pair fits its own
            # combo's line or one up (sum within 1.0 below the line)
            L = line_lv[i]
            return L - 1.0 - 1e-9 <= lvl[a] + lvl[b] <= L + 1e-9
        if tri:
            L = line_lv[i]
            return all(L - 0.5 <= lvl[x] <= L for x in (a, b))
        cap = line_lv[i]
        return lvl[a] + lvl[b] <= cap + 1e-9 and max(lvl[a], lvl[b]) <= cap / 2 + 0.5 + 1e-9

    @functools.cache
    def fit(a, b):
        n_tog = pair_count(a, b, when)
        # small bonus for lines played together, up to FAMILIAR_FLAT at FAMILIAR_FULL lines; it also settles
        # ties between two pairings of the same four players, which the search order would otherwise pick
        # (Summerlin 7.5, 2026-12-16: Val/Caleb + Scott/Seda lost a dead tie to Scott/Val + Caleb/Seda)
        v = FAMILIAR_FLAT * min(n_tog, FAMILIAR_FULL) / FAMILIAR_FULL
        # (no "partners of similar strength" tie-break any more: 2025-26 doubles pairs win as often as expected
        # whatever their partner gap, Shirin 2026-12-19)
        if mixed and lvl.get(a) is not None and lvl.get(b) is not None:
            man, wom = (a, b) if gen[a] == "M" else (b, a)
            v += MIXED_ORDER * (lvl[man] - lvl[wom])
        return v

    pairs = [[(sq[a] + sq[b] + fit(a, b), a, b) for i_a, a in enumerate(pool) for b in pool[i_a + 1:] if ok(a, b, i)]
             for i in range(n_d)]
    for pl in pairs:
        pl.sort(reverse=True)
    best = [None, None]
    opp = _OPP_CUR if _ENGINE and _OPP_CUR else None
    keep = SHARKS_KEEP if opp else 0.0
    near: list = []  # (total, chosen) within keep of the best total
    rank = {p: i for i, p in enumerate(pool)}

    def go(i, used, total, chosen):
        if i == n_d:
            if best[0] is None or total > best[0]:
                best[0], best[1] = total, list(chosen)
            if opp:
                near.append((total, list(chosen)))
            return
        tops = [next((v for v, a, b in pairs[j] if a not in used and b not in used), -1e9) for j in range(i, n_d)]
        bound = total + sum(tops)
        rest = sum(tops[1:])
        if best[0] is not None and bound <= best[0] - keep:
            return
        for v, a, b in pairs[i]:
            if best[0] is not None and total + v + rest < best[0] - keep - 1e-6:
                break  # pairs come strongest first: none from here on can lead to a lineup worth keeping
            if a in used or b in used:
                continue
            if opp and plain and chosen and rank[min(a, b, key=rank.get)] < rank[min(chosen[-1], key=rank.get)]:
                continue  # plain lines are interchangeable: each set of pairs once (rescored in strength order)
            chosen.append((a, b)); used.update((a, b))
            go(i + 1, used, total + v, chosen)
            chosen.pop(); used.difference_update((a, b))
    go(0, set(), 0.0, [])
    if best[1] is None or not n_d:
        return {}
    if opp:
        # against the presumed strong opponent: the lineup that wins the most lines on average, our strongest
        # pair against theirs and so on (Tri-Level: line against line). Two pairings of the same players have
        # the same total, but spreading strength can win more lines than stacking it (Shirin, 2026-12-19: "it
        # doesn't always make sense to put the strongest players together at D1"). Ties go to the higher total.
        from engine.ratings_v9 import win_probability
        o = list(opp) + [opp[-1]] * max(0, n_d - len(opp))

        def won(ch):
            ms = [(sq[a] + sq[b] + fit(a, b)) / 2 for a, b in ch]
            if not tri:
                ms.sort(reverse=True)
            if mixed:  # mixed lines on mixed's own settled curve (engine.mxq PCT)
                return sum(win_probability(m - o[k], _mxq.MX_SLOPE * 4.5, floor=_mxq.MX_FLOOR) for k, m in enumerate(ms))
            return sum(win_probability(m - o[k], XP_SLOPE_D, floor=XP_FLOOR_D) for k, m in enumerate(ms))
        cut = best[0] - keep - 1e-9
        top = max((c for c in near if c[0] >= cut), key=lambda c: (round(won(c[1]), 6), c[0]))
        # only for a real gain: the strongest lineup (with its familiar pairs) stands unless another wins at
        # least SHARKS_SPREAD_MIN more lines on average (tiny gains reshuffled long-standing pairs like Val/Caleb)
        gain = won(top[1]) - won(best[1])
        if os.environ.get("SHARKS_LOG"):
            with open(os.environ["SHARKS_LOG"], "a") as fh:
                fh.write(f"{gain:.4f}\n")
        if gain >= SHARKS_SPREAD_MIN:
            best[1] = list(top[1])
    order = list(range(n_d)) if tri else sorted(range(n_d), key=lambda i: -(sq[best[1][i][0]] + sq[best[1][i][1]]))
    lines = [best[1][i] for i in order]
    # the number is the plain mean shIQ of the chosen players; chemistry and mixed form only pick them
    out = {"sk": round(sum(sq[x] for pr in lines for x in pr) / (2 * n_d), 3),
           "skl": [[f"D{k + 1}", list(pr), [round(sq[x], 2) for x in pr]] for k, pr in enumerate(lines)]}
    return out


def match_chances(ma: dict, strength: dict, tm: dict, lg: dict) -> None:
    """An upcoming match gets "fp": the home team's chance (whole %) to win it, from both teams' Sharks lineups
    line by line (S1 vs S1, D1 vs D1 ...), each line on the season pages' curves at today's engine shIQ (singles
    strength on singles lines), then the
    chance of winning most lines (a tie counts half; same as TM.matchChance). Lineups that don't
    line up get none (Shirin's round 21, 2026-12-21). Mixed lines use each pair's mxQ (plus the man-above bonus)
    on mixed's own curve. Inputs and curves are Matchups' own (odds_inputs), so both show the same number."""
    from engine.ratings_v9 import win_probability
    for m in ma.values():
        if m.get("r") or m.get("lines") or not m.get("h") or not m.get("a"):
            continue
        th, ta = tm.get(m["h"]), tm.get(m["a"])
        if not th or not ta:
            continue
        mixed = (lg.get(th["lid"]) or {}).get("div") == "X"
        eh = dict((x[0], x[1]) for x in (strength.get(m["h"]) or {}).get("_ep") or [] if (len(x) > 2) == mixed)
        ea = dict((x[0], x[1]) for x in (strength.get(m["a"]) or {}).get("_ep") or [] if (len(x) > 2) == mixed)
        if not eh or set(eh) != set(ea):
            continue
        ps = []
        for ln, vh in eh.items():
            va = ea[ln]
            if not vh or len(vh) != len(va) or None in vh or None in va:
                ps = []
                break
            if mixed:  # mixed's own curve, flatter while anyone has few mixed lines (engine.mxq PCT, TM.mixedChance)
                (sh, nh), (sa, na) = vh[0], va[0]
                ps.append(win_probability(sh - sa, _mxq.MX_SLOPE * (2.0 + 2.5 * (1 - math.exp(-min(nh, na) / 3.0))),
                                          floor=_mxq.MX_FLOOR))
                continue
            s1 = len(vh) == 1
            ps.append(win_probability(sum(vh) / len(vh) - sum(va) / len(va), XP_SLOPE_S if s1 else XP_SLOPE_D,
                                      floor=XP_FLOOR_S if s1 else XP_FLOOR_D))
        if not ps:
            continue
        dist = [1.0]
        for p in ps:
            dist = [(dist[k] if k < len(dist) else 0) * (1 - p) + (dist[k - 1] * p if k else 0) for k in range(len(dist) + 1)]
        n = len(ps)
        m["fp"] = round(100 * sum(v if 2 * k > n else v / 2 if 2 * k == n else 0 for k, v in enumerate(dist)))


def line_view(tid: str, matches: dict) -> dict:
    """{line: [mean pre-match shIQ of this team's players on that line, wins, losses]} (team page by-line view)."""
    acc: dict = {}
    for m in matches.values():
        side = "h" if m.get("h") == tid else "a" if m.get("a") == tid else None
        if not side:
            continue
        for ln in m.get("lines") or []:
            if ln.get("w") not in ("h", "a"):
                continue
            a = acc.setdefault(ln.get("l") or "", [0.0, 0, 0, 0])
            for p in ln.get(side) or []:
                q = (ln.get("q") or {}).get(p)
                if q and q[0] is not None:
                    a[0] += float(q[0]); a[1] += 1
            a[2 if ln["w"] == side else 3] += 1
    return {k: [round(v[0] / v[1], 2) if v[1] else None, v[2], v[3]] for k, v in
            sorted(acc.items(), key=lambda kv: (kv[0][:1] != "S", kv[0]))}


class XpYear:
    """One state's year of lines for the state-wide Singles & Doubles explorer (sitedata/<st>/xp-<year>.js).
    Compact: P people [pid, name, page, season USTA, shIQ, gender, shIQ at that year's end]; T teams [season, tid, short name, lid];
    L leagues [season, lid, tag, div, level]; M matches [date, league ix, home team ix or name, away ..., stage];
    R lines [match ix, line, home P ixs, away P ixs (or "~name"), score, winner h/a, home fav % or null,
    [pre, post] shIQ per player in home+away order (null when unknown)]. Singles lines carry the singles rating in
    place of shIQ, and P[7] is each singles player's singles rating at that year's end (Shirin, 2026-12-24)."""

    def __init__(self, crawl=None, year=None, info=None):
        self.crawl = crawl or {}
        self.info = info or {}
        self.year = year
        self.P, self.pix, self.T, self.tix, self.L, self.lix, self.M, self.R = [], {}, [], {}, [], {}, [], []

    def _p(self, pid, people):
        if str(pid).startswith("~"):
            return pid
        if pid not in self.pix:
            r = people.get(pid)
            if not r:
                return "~" + str(pid)
            self.pix[pid] = len(self.P)
            # no rating of their own that year (Erin Wilson 2026): the roster's level, no letter (Shirin, 2026-12-03)
            lvl = r[2] or roster_level((self.crawl.get("people") or {}).get(pid) or {})
            # P[6]: shIQ at the end of this year, so a past year shows the rating then (Shirin, 2026-12-08)
            then = r[3]
            if self.year and isinstance(r[3], (int, float)):
                then = round(_asof(pid, (int(self.year), 12, 31), r[3]), 2)
            self.P.append([pid, r[0], r[1], lvl, r[3], r[6] if len(r) > 6 else "", then])
        return self.pix[pid]

    def add(self, season, lg, tm, ch, ma, people):
        for lid, v in lg.items():
            if lid not in self.lix:
                self.lix[lid] = len(self.L)
                self.L.append([season, lid, v["tag"], v["div"], v["level"]])
        for tid, t in tm.items():
            if tid not in self.tix:
                self.tix[tid] = len(self.T)
                self.T.append([season, tid, t.get("sh") or t["n"], t["lid"]])
        where, mar = {}, {}  # mar: the area (NorCal, VA, MD) of the match's flight or area playoff ("" = section-wide)
        for v in lg.values():
            for f in v["flights"]:
                for x in f["mids"]:
                    where[x] = (v["lid"], None)
                    mar[x] = f.get("ar") or ""
        for c in ch.values():
            a = c.get("ac") or ""
            for x in c["mids"]:
                where[x] = (c["lid"], c)
                mar[x] = a
        tag_area = any(mar.values())
        for mid, m in ma.items():
            if mid not in where:
                continue
            lid, C = where[mid]

            def side(k):
                if not C:
                    return self.tix.get(m.get(k), m.get(k + "n") or "")
                r = C["teams"][m[k + "k"]] if m.get(k + "k") is not None and m[k + "k"] < len(C["teams"]) else {}
                return self.tix[r["t"]] if r.get("t") in self.tix else "~" + (r.get("n") or "")
            mi = len(self.M)
            self.M.append([mid, m.get("d") or "", self.lix[lid], side("h"), side("a"), C["stage"] if C else ""]
                          + ([mar.get(mid, "")] if tag_area else []))
            for ln in m.get("lines") or []:
                if ln.get("w") not in ("h", "a"):
                    continue
                q = dict(ln.get("q") or {})
                refs = ln["h"] + ln["a"]
                if ln["l"].startswith("S"):
                    self._singles(mid, m, ln, refs, people)
                    continue
                # mixed lines don't feed shIQ, so they carry none: use each player's shIQ just before the match
                # (their last line before that day), never a year-end number (Shirin, 2026-12-08)
                dk = _dkey(m.get("d"))
                for x in refs:
                    if q.get(x) is None and dk and isinstance((people.get(x) or [None] * 4)[3], (int, float)):
                        pre = round(_asof(x, (dk[0], dk[1], dk[2] - 1), people[x][3]), 3)
                        q[x] = [pre, pre]
                self.R.append([mi, ln["l"], [self._p(x, people) for x in ln["h"]], [self._p(x, people) for x in ln["a"]],
                               ln.get("s") or "", ln["w"], ln.get("p"), [q.get(x) for x in refs]])

    def _singles(self, mid, m, ln, refs, people):
        q, dk = {}, _dkey(m.get("d"))
        for x in refs:
            v = LINE_SS.get((mid, ln["l"], x))
            if v is None and dk:  # an unrated line (default, retired): the rating they had that day
                pre = _asof_s(x, (dk[0], dk[1], dk[2] - 1), (self.info.get(x) or {}).get("ssq"))
                v = [round(pre, 3)] * 2 if pre is not None else None
            q[x] = v
        self.R.append([len(self.M) - 1, ln["l"], [self._p(x, people) for x in ln["h"]], [self._p(x, people) for x in ln["a"]],
                       ln.get("s") or "", ln["w"], ln.get("p"), [q[x] for x in refs]])
        for x in refs:
            i = self.pix.get(x)
            if i is not None and len(self.P[i]) == 7:
                s = _asof_s(x, (int(self.year), 12, 31), (self.info.get(x) or {}).get("ssq"))
                self.P[i].append(round(s, 2) if s is not None else None)

    def out(self, st, year):
        return {"state": st.upper(), "year": year, "P": self.P, "T": self.T, "L": self.L, "M": self.M, "R": self.R}


def _cal_divs(lg: dict) -> set:
    """Genders a league-calendar entry covers (W, M, X), from its div, its flights or its estimated ends."""
    if lg.get("div"):
        return {lg["div"]}
    return {f.get("div") for f in lg.get("flights") or [] if f.get("div")} | set(lg.get("est_end") or {})


def _registration_closed(code: str, year: int, today: _date | None = None):
    """A test: has this registration team's league passed its team registration deadline? The deadline comes from
    the state's league calendar (data/schedule/<st>-<year>.json): the league with the team's tag whose first match is
    the team's league start date, else the only league with that tag that season. Unknown league -> still open."""
    today = today or _date.today()
    try:
        cal = json.loads((DATA_DIR / "schedule" / f"{code.lower()}-{year}.json").read_text()).get("leagues") or []
    except (OSError, ValueError):
        cal = []

    def closed(t: dict) -> bool:
        tag = _league_tag(t.get("league", ""))
        m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", t.get("league_dates") or "")
        start = f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None
        same = [lg for lg in cal if lg.get("tag") == tag and lg.get("deadline")]
        hit = [lg for lg in same if start and lg.get("start") == start]
        if not hit and start:
            season = _season(t.get("league", ""), [], t.get("league_dates", ""))
            hit = [lg for lg in same if lg.get("season") == season]
            div = _division(t.get("flight", "")) or _division(t.get("league", ""))
            if len(hit) > 1 and div:   # e.g. 40+ (women and men) vs 40+ Mixed: same tag and season
                hit = [lg for lg in hit if div in _cal_divs(lg)] or hit
        if len({lg["deadline"] for lg in hit}) != 1:
            return False
        return today.isoformat() > hit[0]["deadline"]
    return closed


def registration_crawl(year: int, latest: dict, older: tuple = (), today: _date | None = None) -> dict | None:
    """Teams forming in registration (no matches yet), from data/tl_rosters_<year>_<st>.json (the Mac crawl), as a
    crawl the season builder reads: the Schedule's registration chips open these league pages (Shirin, 2026-12-10).
    Roster names link to a person only when the latest crawl has exactly one person of that name in the state."""
    files = sorted(DATA_DIR.glob(f"tl_rosters_{year}_*.json"))
    if not files:
        return None
    # newest crawl first, then older years: a player who sat out the latest year still links (Shirin, 2026-12-13:
    # Jay Hu played 2024-25, not 2026, and showed a bare "4" with no mxQ on Life Time 1's 2027 roster)
    by_name: dict = {}
    lp: dict = {}
    for c in (latest,) + tuple(older):
        seen: dict = defaultdict(set)
        for key, pid in ((c or {}).get("identity_person") or {}).items():
            nm, _, tid = key.partition("#")
            seen[(tid.split("|")[0], nm)].add(pid)
        for k, v in seen.items():
            by_name.setdefault(k, v)
        for pid, row in ((c or {}).get("people") or {}).items():
            lp.setdefault(pid, row)
    # people on a state's year-end list who never played a crawled match (a new self-rate): their TennisLink id is
    # their person id, and a unique name on the state's list links them (Shirin, 2026-12-16: Prakash Holalkere
    # showed a bare "4.0" with no page on Whitney's 2027 roster)
    from urllib.parse import parse_qs, unquote, urlparse
    for code in sorted({f.stem.rsplit("_", 1)[-1].upper() for f in files}):
        area = AREA_DISTRICT.get(code, STATE_NAMES.get(code, code).upper())
        by_list: dict = defaultdict(set)
        rows_by: dict = {}
        for ly in (year, year - 1):
            for r in (json.loads((DATA_DIR / f"ntrp_{code.lower()}_{ly}.json").read_text())
                      if (DATA_DIR / f"ntrp_{code.lower()}_{ly}.json").exists() else []) + \
                    (roster_lookups(year).get(code.lower(), []) if ly == year else []):
                q = parse_qs(urlparse(r.get("history_url") or "").query).get("par1")
                if q and r.get("name"):
                    k = unquote(q[0])
                    by_list[norm_name(r["name"])].add(k)
                    rows_by.setdefault(k, r)
        for nm, ks in by_list.items():
            if (area, nm) not in by_name and len(ks) == 1:
                k = next(iter(ks))
                by_name[(area, nm)] = {k}
                r = rows_by[k]
                lp.setdefault(k, {"name": r["name"], "area": area, "tl_pid": k, "history_url": r.get("history_url"),
                                  "level": f"{r.get('level') or ''} {r.get('rating_type') or ''}".strip(),
                                  "on_list": True, "teams": [], "matches": []})
    teams, ident, people = {}, {}, {}
    seen_roster: dict = {}
    alias_tid: dict = {}
    sched: list = []
    for f in files:
        code = f.stem.rsplit("_", 1)[-1].upper()
        area = AREA_DISTRICT.get(code, STATE_NAMES.get(code, code).upper())
        # a team re-read with a URL (a live TennisLink page) wins over an older copy without one, so it is the copy
        # kept when the same team is in the file twice (see the roster check below)
        recs = sorted((json.loads(f.read_text()).get("teams") or {}).values(), key=lambda t: not t.get("url"))
        split = {(t.get("league"), t.get("flight"), t.get("name")) for t in recs if t.get("subflight")}
        closed = _registration_closed(code, year, today)
        for t in recs:
            if not t.get("name") or not t.get("league"):
                continue
            # the pre-split copy of a team whose flight TennisLink has since split into subflights
            if not t.get("subflight") and (t["league"], t.get("flight"), t["name"]) in split:
                continue
            # once a league's registration deadline has passed, TennisLink drops every team that didn't reach its
            # roster minimum: a team with no players is gone (Shirin, 2026-12-16: 7 zero-player 40+ W 3.5 teams
            # still showed after the Dec 15 deadline)
            if not t.get("roster") and closed(t):
                continue
            # TennisLink pads a forming flight with numbered placeholder slots ("14", "15", "20"): skip a team whose
            # name is only a number when it has no roster and no captain, so a real team named "20" still shows
            # (Shirin, 2026-12-10)
            if str(t["name"]).strip().isdigit() and not t.get("roster") and not t.get("captain"):
                continue
            flight = t.get("flight", "") + (" / " + t["subflight"] if t.get("subflight") else "")
            # a team TennisLink renamed during registration ("DTC #1" -> "DTC") stays in the crawl file under both
            # names with the same captain and roster: list it once, under the name seen first (Shirin, 2026-12-14:
            # Bill Oakley's 40+ 4.0 team showed twice)
            names = tuple(sorted(norm_name(r.get("name", "")) for r in t.get("roster") or []))
            if names:
                # keyed on the flight WITHOUT its subflight: when TennisLink splits a forming flight into
                # subflights ("3.5 WOMEN- 40 & OVER" -> ".../A"), the crawl file keeps the old copy too, and every
                # NV team showed twice (Shirin, 2026-12-16: LTF1 M. Fenn twice)
                sig = (area, t["league"], t.get("flight", ""), norm_name(t.get("captain") or ""), names)
                if sig in seen_roster:
                    # the dropped copy's name still points at the kept team: a posted schedule can name either
                    alias_tid[(area, t["league"], flight, norm_name(t["name"]))] = seen_roster[sig]
                    continue
                seen_roster[sig] = "|".join((area, t["league"], flight, t["name"])).upper()
            tid = "|".join((area, t["league"], flight, t["name"])).upper()
            alias_tid[(area, t["league"], flight, norm_name(t["name"]))] = tid
            if (t.get("schedule") or {}).get("rows"):
                sched.append((area, t["league"], flight, tid, t["schedule"]["rows"]))
            teams[tid] = {"name": t["name"], "league": t["league"], "flight": flight, "kind": "league",
                          "roster": t.get("roster") or [], "match_ids": [], "url": t.get("url"),
                          **{k: t[k] for k in ("captain", "co_captain", "facility", "league_dates") if t.get(k)}}
            for r in t.get("roster") or []:
                nm = norm_name(r.get("name", ""))
                pids = by_name.get((area, nm)) or set()
                # a scorecard-only alias (x:..., never on a TennisLink roster or rating list) doesn't make a name
                # ambiguous when exactly one real TennisLink person has it (Shirin, 2026-12-15: Jason Roberts on
                # DTC1's 2027 Mixed 7.0 roster showed a bare 3.0 with no page because of a one-line "x:" alias)
                if len(pids) > 1:
                    real = {p for p in pids if not str(p).startswith("x:")}
                    if len(real) == 1:
                        pids = real
                if len(pids) == 1:
                    pid = next(iter(pids))
                    ident[f"{nm}#{tid}"] = pid
                    if pid in lp:
                        people[pid] = lp[pid]
    matches = registration_schedule(sched + pdf_schedule(year, sched, alias_tid), alias_tid, teams, year)
    return {"year": year, "registration": True, "teams": teams, "matches": matches, "champ_flights": {},
            "people": people, "identity_person": ident}


def _crawl_tid(tid: str) -> str:
    """A registration team id as the results crawl spells it: without the subflight ("... / A")."""
    area, league, flight, name = tid.split("|", 3)
    return "|".join((area, league, re.sub(r"\s*/\s*[A-Z0-9]{1,3}\s*$", "", flight), name))


def merge_registration(crawl: dict, reg: dict) -> dict:
    """One crawl for a season that is playing and signing up at once (2027 from January 2: Nevada's winter 40+ has
    results while its other leagues are still forming). The results crawl wins wherever it has a team or match; the
    registration rosters add the teams it doesn't have yet, posted schedules, start times and links for rostered
    players with no line yet. "forming" holds the teams whose flight has no result yet, so each league gets its own
    status. Neither input is changed."""
    def flight_of(tid):
        return tid.rsplit("|", 1)[0]

    def caps(t):
        return norm_name(t.get("captain") or "")
    teams, matches = dict(crawl.get("teams") or {}), dict(crawl.get("matches") or {})
    league_ms = {k: m for k, m in matches.items() if k.startswith("L")}
    started = {flight_of(t) for m in league_ms.values() if played(m) for t in m.get("teams") or [] if t}
    covered: dict = defaultdict(set)  # flight -> captains of its teams in the results crawl
    for tid, t in teams.items():
        if t.get("kind") == "league" and caps(t):
            covered[flight_of(tid)].add(caps(t))
    tid_of, forming = {}, set()
    for rid, t in (reg.get("teams") or {}).items():
        tid = _crawl_tid(rid)
        if tid in teams:
            have = teams[tid]
            teams[tid] = {**t, **{k: v for k, v in have.items() if v}, "match_ids": have.get("match_ids") or []}
        elif flight_of(tid) in started and caps(t) in covered[flight_of(tid)]:
            continue  # renamed since: the results crawl has this captain's team under its new name
        else:
            teams[tid] = t
        tid_of[rid] = tid
        if flight_of(tid) not in started:
            forming.add(tid)
    now = max((_dk(m.get("date")) for m in league_ms.values() if played(m)), default=(0, 0, 0))
    pairs = {(m.get("date"), frozenset(m.get("teams") or [])) for m in league_ms.values()}
    for mid, m in (reg.get("matches") or {}).items():
        if not all(t in tid_of for t in m["teams"]):
            continue
        ts = [tid_of[t] for t in m["teams"]]
        have = matches.get(mid)
        if have is not None:
            # the scorecard has no start time until it's played; a rescheduled match's old time is no use
            if not played(have) and have.get("date") == m["date"] and have.get("teams") == ts:
                matches[mid] = {**have, **{k: m[k] for k in ("time", "home_known") if m.get(k)}}
        elif (m["date"], frozenset(ts)) not in pairs and (_dk(m["date"]) > now or flight_of(ts[0]) not in started):
            matches[mid] = dict(m, teams=ts)
    ident = dict(crawl.get("identity_person") or {})
    for k, pid in (reg.get("identity_person") or {}).items():
        nm, _, rid = k.partition("#")
        if rid in tid_of:
            ident.setdefault(f"{nm}#{tid_of[rid]}", pid)
    people = dict(crawl.get("people") or {})
    extra = {p: v for p, v in (reg.get("people") or {}).items() if p not in people}
    # an earlier season's record, so without that season's matches
    people.update({p: dict(v, matches=[], teams=[]) for p, v in extra.items()})
    return dict(crawl, teams=teams, matches=matches, identity_person=ident, people=people, forming=forming,
                forming_people=set(extra))


def fmt_time(t: str) -> str:
    """'2:00 PM' -> '2pm', '2:30 PM' -> '2:30pm' (Shirin, 2026-12-21)."""
    m = re.match(r"^(\d{1,2})(?::(\d\d))?\s*([AaPp])\.?[Mm]\.?$", (t or "").strip())
    if not m:
        return (t or "").strip()
    return m.group(1) + ("" if m.group(2) in (None, "00") else ":" + m.group(2)) + m.group(3).lower() + "m"


def schedule_time_fixes(year: int) -> dict:
    """{TennisLink match id: time} from data/schedule_times_<year>_<st>.json: start times Shirin knows (Nevada posts
    the real ones in a PDF). Kept apart from the Mac crawl's file so the next registration poll can't undo them."""
    out: dict = {}
    for f in sorted(DATA_DIR.glob(f"schedule_times_{year}_*.json")):
        j = json.loads(f.read_text())
        out.update({str(m["match_id"]): str(m["time"]) for m in j.get("matches") or [] if m.get("time")})
        out.update({str(k): str(v) for k, v in (j.get("times") or {}).items()})
    return out


def level_times(year: int) -> dict:
    """{(league, level): time} from data/schedule_times_<year>_<st>.json "level_times": a level that really does play
    every match at one time (Shirin, 2026-12-22: Mixed 7.0 and 9.0 at 12pm, 6.0 and 8.0 at 3pm), so TennisLink's
    single time for it isn't read as unknown."""
    out: dict = {}
    for f in sorted(DATA_DIR.glob(f"schedule_times_{year}_*.json")):
        for lg, lv in (json.loads(f.read_text()).get("level_times") or {}).items():
            out.update({(lg, k): v for k, v in lv.items()})
    return out


def pdf_schedule(year: int, crawled: list, alias_tid: dict) -> list:
    """Matches from data/schedule_times_<year>_<st>.json "matches" (a flight's schedule PDF from Shirin, 2026-12-22:
    Mixed 40+ 7.0 Flight A before TennisLink posted it), as registration_schedule rows on the home team. A match
    whose TennisLink id is already on a crawled team schedule is left out, so the crawl's copy (and any new date)
    wins and nothing shows twice."""
    seen = {str(r["match_id"]) for *_, rows in crawled for r in rows if r.get("match_id")}
    out = []
    for f in sorted(DATA_DIR.glob(f"schedule_times_{year}_*.json")):
        code = f.stem.rsplit("_", 1)[-1].upper()
        area = AREA_DISTRICT.get(code, STATE_NAMES.get(code, code).upper())
        for m in json.loads(f.read_text()).get("matches") or []:
            if str(m["match_id"]) in seen:
                continue
            tid = alias_tid.get((area, m["league"], m["flight"], norm_name(m["home"])))
            if not tid:
                print(f"  [schedule pdf] no team {m['home']} in {m['league']} {m['flight']}")
                continue
            out.append((area, m["league"], m["flight"], tid, [{"date": m["date"], "opponent": m["away"], "home": True,
                                                              "time": m.get("time") or "", "match_id": m["match_id"]}]))
    return out


def registration_schedule(sched: list, alias_tid: dict, teams: dict, year: int | None = None) -> dict:
    """Unplayed league matches from the team schedules TennisLink posts once a league's registration closes
    (data/tl_rosters_<year>_<st>.json teams[...].schedule, from the Mac crawl; Shirin 2026-12-21: "some schedules
    are out now"). Each match is on both teams' schedules: it is kept once, keyed "LS" + a stable digest of
    league, flight, date and the two teams. Each row says whether the team is home and the start time (Mac
    crawl, 2026-12-21), so the home team goes first and the time rides along (Shirin's H1, 2026-12-21). A match whose
    TennisLink id is known is keyed "L" + that id, the key its result comes in under, so its page keeps its address. A row
    without the home flag falls back to name order with no time."""
    import hashlib
    out: dict = {}
    slots: set = set()
    fixes = schedule_time_fixes(year) if year else {}
    lvl_known = level_times(year) if year else {}
    # TennisLink fills a level's schedule with one placeholder time until the real ones are set: when every row of a
    # league level says the same time, the time isn't known yet and shows as TBD (Shirin, 2026-12-21)
    lvl_times: dict = {}
    for area, league, flight, tid, rows in sched:
        for r in rows:
            if (r.get("time") or "").strip():
                lvl_times.setdefault((area, league, flight), set()).add(re.sub(r"^R\s+", "", r["time"].strip()))
    for area, league, flight, tid, rows in sched:
        for r in rows:
            d, opp = (r.get("date") or "").strip(), (r.get("opponent") or "").strip()
            if not d or not opp or (r.get("result") or "").strip().lower() not in ("", "not played"):
                continue
            otid = alias_tid.get((area, league, flight, norm_name(opp)))
            if not otid or otid == tid or otid not in teams or tid not in teams:
                continue
            a, b = sorted((tid, otid), key=lambda x: (norm_name(teams[x]["name"]), x))
            slot = "LS" + hashlib.sha1("|".join((league, flight, d, a, b)).encode()).hexdigest()[:12]
            mid = f"L{r['match_id']}" if r.get("match_id") else slot
            if slot in slots or mid in out:
                continue
            slots.add(slot)
            hk = isinstance(r.get("home"), bool)
            if hk:
                a, b = (tid, otid) if r["home"] else (otid, tid)
            out[mid] = {"tl_id": mid[1:], "kind": "league", "date": d, "league": league, "flight": flight,
                        "home": teams[a]["name"], "away": teams[b]["name"], "teams": [a, b], "lines": []}
            if hk:
                out[mid]["home_known"] = True
                # TennisLink prefixes a rescheduled match's time with "R " (28 NV rows, 2026-12-21): keep the time only
                tm = re.sub(r"^R\s+", "", (r.get("time") or "").strip())
                if len(lvl_times.get((area, league, flight), ())) == 1:
                    lv = re.search(r"\b\d\.\d\b", flight)
                    tm = lvl_known.get((league, lv.group() if lv else ""), "TBD")
                tm = fixes.get(str(r.get("match_id") or ""), tm)
                if tm:
                    out[mid]["time"] = tm if tm == "TBD" else fmt_time(tm)
    return out


def _area_summary(lg: dict, ch: dict, ma: dict, tm: dict) -> dict:
    """{area: [teams, winner or None, status]} for a league in a state with areas (NorCal, VA, MD). Section-wide flights ("ar" "") count under "".
    An area's winner is its Districts playoff winner once played, else its best flight finisher when complete."""
    out: dict = {}
    po = set()  # areas with a playoff still being played: no winner yet
    for f in lg["flights"]:
        a = f.get("ar") or ""
        o = out.setdefault(a, [0, None, "complete"])
        o[0] += len(f["teams"])
        if lg["status"] != "complete":
            o[2] = lg["status"]
    for cid in (lg.get("champs") or {}).get("areas") or []:
        C = ch.get(cid) or {}
        a = C.get("ac") or ""
        if a not in out or not C.get("teams"):
            continue
        if not _playoff_done(C, ma):
            out[a][2] = "progress"
            po.add(a)
            continue
        r0 = C["teams"][0]
        tt = tm.get(r0.get("t") or "")
        out[a][1] = [r0.get("t"), (tt or {}).get("n") or r0.get("n"), (tt or {}).get("cap") or r0.get("cap"),
                     bool(tt and (tt.get("far") or [""])[0] == "Nationals")]
    for a, o in out.items():
        if o[1] is None and o[2] == "complete":
            best = max((f["st"][0] for f in lg["flights"] if (f.get("ar") or "") == a and f["st"]),
                       key=lambda r: (r[1], -r[2]), default=None)
            if best and best[0] in tm:
                o[1] = [best[0], tm[best[0]]["n"], tm[best[0]].get("cap"), False]
        elif o[1] is None and lg["status"] == "progress" and a not in po:  # an area can be settled before the league is
            t0 = clinched([f for f in lg["flights"] if (f.get("ar") or "") == a], ma)
            if t0 in tm:
                o[1] = [t0, tm[t0]["n"], tm[t0].get("cap"), False]
    return out


def clinched(flights: list[dict], ma: dict) -> str | None:
    """The first-place team of a league still being played, once no match left can change it (Shirin, 2026-12-28:
    fall's Mixed Tri has one match left and its winner is settled). First place goes by most wins, then fewest losses,
    like a finished league's, so a level record only counts while either team still has a match to play."""
    left = defaultdict(int)
    for f in flights:
        for mid in f["mids"]:
            if not ma[mid].get("r"):
                left[ma[mid].get("h")] += 1
                left[ma[mid].get("a")] += 1
    top = max((f["st"][0] for f in flights if f["st"]), key=lambda r: (r[1], -r[2]), default=None)
    if not top:
        return None
    worst = (top[1], -(top[2] + left[top[0]]))
    for r in (r for f in flights for r in f["st"] if r[0] != top[0]):
        best = (r[1] + left[r[0]], -r[2])
        if best > worst or (best == worst and (left[r[0]] or left[top[0]])):
            return None
    return top[0]


def played_lines(year_crawls: dict) -> dict:
    """{pid: (sorted singles dates, sorted doubles dates)}: every played line that isn't mixed or a default."""
    from engine.crawl_history import _is_mixed
    seen = defaultdict(lambda: ({}, {}))
    for crawl in year_crawls.values():
        ms = (crawl or {}).get("matches") or {}
        days = {mid: _dkey(m.get("date")) for mid, m in ms.items() if not _is_mixed(m)}
        real = {(mid, ln.get("line")) for mid in days for ln in ms[mid].get("lines") or []
                if ln.get("winner") and ln.get("players_home") and ln.get("players_away")}
        for pid, person in ((crawl or {}).get("people") or {}).items():
            for mid, lab, _side in person.get("matches") or []:
                if days.get(mid) and (mid, lab) in real:
                    seen[ALIAS.get(pid, pid)]["Singles" not in lab][(mid, lab)] = days[mid]
    return {p: (sorted(s.values()), sorted(d.values())) for p, (s, d) in seen.items()}


ROSTER_SINGLES = 3  # singles lines in a year that make someone a singles player on a roster (Shirin, 2026-12-24)


def roster_ratings(data: dict, dates: dict, lines: dict, people_info: dict) -> None:
    """Each women's and men's roster's singles side (Shirin's BC2, 2026-12-24), in roster order, as of the team's last
    match (a team still playing: today):
      sr  [singles rating then, now, 1 if they hardly play doubles] for players with 3+ singles lines in the past year
      yr  [singles, doubles] lines in the past year, only until the team's first match"""
    from bisect import bisect_right
    P = data.get("P") or []
    mine = defaultdict(list)
    for mid, m in (data.get("matches") or {}).items():
        if m.get("r") and dates.get(mid):
            for t in (m.get("h"), m.get("a")):
                mine[t].append(dates[mid])
    t0 = _date.today()
    now = (t0.year, t0.month, t0.day)
    for tid, t in (data.get("teams") or {}).items():
        lg = (data.get("leagues") or {}).get(t.get("lid")) or {}
        if lg.get("div") == "X" or not t.get("ro"):
            continue
        ds = mine.get(tid) or [dates[x] for x in ((data.get("champs") or {}).get(t.get("po")) or {}).get("mids") or []
                               if dates.get(x)]
        when = max(ds) if ds and lg.get("status") == "complete" else now
        since = (when[0] - 1, when[1], when[2])
        sr, yr = [], []
        for r in t["ro"]:
            pid = P[r[0]][0] if isinstance(r[0], int) and r[0] < len(P) else r[0]
            s, d = (bisect_right(x, when) - bisect_right(x, since) for x in lines.get(pid) or ((), ()))
            yr.append([s, d])
            v = (people_info.get(pid) or {}).get("ssq")
            then = _asof_s(pid, when, v) if s >= ROSTER_SINGLES else None
            sr.append([round(then, 2), round(v if v is not None else then, 2), 1 if d <= s * .1 else 0] if then is not None else 0)
        if any(sr):
            t["sr"] = sr
        if not ds:
            t["yr"] = yr


def _fill_season_levels(year_crawls: dict) -> None:
    """SEASON_U for everyone else in the crawls: opponents whose own state's season wasn't built, so every
    player on a profile match row has an NTRP (Shirin, 2026-12-24). A person's own id wins over an alias's."""
    for year, crawl in year_crawls.items():
        people = (crawl or {}).get("people") or {}
        for pid in sorted(people, key=lambda p: p in ALIAS):
            lv = season_level(people[pid], year)
            if lv:
                SEASON_U.setdefault((ALIAS.get(pid, pid), year), lv)


def build_site(year_crawls: dict, states: list[str], people_info: dict, line_tl: dict,
               bump_watch: list | None = None, home_panel: dict | None = None) -> dict:
    """year_crawls: {year: merged crawl}. Writes sitedata/<st>/... for each state."""
    OUT.mkdir(exist_ok=True)
    stats = {}
    # each person's shIQ after every crawled line, by date: a past season's Sharks lineup uses the ratings
    # players had then, not today's (Shirin, 2026-12-04: Christine and Kim were rated lower in spring)
    global ASOF, ASOF_E, ASOF_S
    dates = {mid: _dkey(m.get("date")) for c in year_crawls.values() if c
             for mid, m in (c.get("matches") or {}).items()}
    ASOF, ASOF_E, ASOF_S = {}, {}, {}
    for dst, src in ((ASOF, line_tl), (ASOF_E, LINE_TL_E), (ASOF_S, SLINE_TL)):
        for pid, tl in src.items():
            pts = sorted((dates[r.split("|")[0]], float(v[1])) for r, v in tl.items()
                         if v and v[1] is not None and dates.get(r.split("|")[0]))
            if pts:
                dst[pid] = pts

    def shiq_e(pid, when):
        pts = ASOF_E.get(pid)
        i = bisect_right(pts, (when, float("inf"))) if pts else 0
        return pts[i - 1][1] if i else None
    from bisect import bisect_right
    _retire.learn(year_crawls.values())
    from engine import mxq
    if not mxq.N:  # build_directory runs it before player pages; standalone runs here
        print(f"  [mxQ] {mxq.compute(year_crawls, shiq_e, GENDER, ALIAS)} mixed lines rated")
    pending, xraw = [], []
    year_crawls = dict(year_crawls)
    REG_TEAMS.clear()
    reg_pids: dict = {}
    # the season after the newest one with results is all registration; the newest one can still have leagues signing up
    ny = max(year_crawls) if year_crawls else None
    for y in ([ny, ny + 1] if ny else []):
        prev = [year_crawls[k] for k in sorted(year_crawls, reverse=True) if k < y]
        reg = registration_crawl(y, prev[0], (*prev[1:], year_crawls.get(y))) if prev else None
        if not reg:
            continue
        year_crawls[y] = merge_registration(year_crawls[y], reg) if year_crawls.get(y) else reg
        reg_pids[y] = {ALIAS.get(p, p) for p in year_crawls[y]["identity_person"].values()}
        print(f"  [reg] {y}: {len(reg['teams'])} registration teams, "
              f"{len({ALIAS.get(p, p) for p in reg['identity_person'].values()})} linked people"
              + (f"; {len(year_crawls[y]['forming'])} teams still without a result" if "forming" in year_crawls[y] else ""))

    def build_state(st):
        """One state's files, except its season files: those wait in `pending` until every state's links are known."""
        d = OUT / st.lower()
        d.mkdir(parents=True, exist_ok=True)
        index = {"state": st.upper(), "name": STATE_NAMES.get(st.upper(), st), "section": "", "years": {}}
        LINE_FMT.clear()  # formats are per state
        search_teams = []
        xp_years = []
        for year, crawl in sorted(year_crawls.items()):
            xp = XpYear(crawl, year, people_info)
            if not crawl:
                continue
            # a season we never crawled has only the odd team that met another state at Nationals: no pages for it
            if AREA_SECTION.get(st.upper()) == "Mid-Atlantic" and not crawl.get("registration") \
                    and not (DATA_DIR / "crawl" / str(year) / f"{st.lower()}.json").exists() \
                    and not ("forming" in crawl and (DATA_DIR / f"tl_rosters_{year}_{st.lower()}.json").exists()):
                continue
            sb = SeasonBuilder(crawl, year, st, people_info, line_tl)
            res = sb.build()
            xraw.extend(sb.po_xraw)
            if not res["leagues"]:
                continue
            index["section"] = index["section"] or sb.section
            people = _people_table(res["people"] | {p for t in res["teams"].values() for p, _ in t["ro"]
                                                    if p and not str(p).startswith("~") and p in (crawl.get("people") or {})},
                                   crawl, people_info, year)
            # disqualified that year: her "then" rating carries the D (disqualification) letter on every team
            # she played that year (Shirin, 2026-12-08)
            for p in sb.dq_pids:
                if p in people and people[p][2]:
                    people[p][2] = dq_level(people[p][2], ((crawl.get("people") or {}).get(p) or {}).get("tl_pid"), year)
            for a in [p for p in people if p in ALIAS]:  # aliases show as the real person (their page and rating)
                real = ALIAS[a]
                people.setdefault(real, _people_table({real}, crawl, people_info, year)[real])
                del people[a]
            ys = index["years"].setdefault(str(year), {})
            for p_, row_ in people.items():  # the season's USTA level, for mixed rows on player pages
                if row_[2]:
                    SEASON_U.setdefault((p_, year), row_[2])
            for season in SEASONS:
                lg = {k: v for k, v in res["leagues"].items() if v["season"] == season}
                if not lg:
                    continue
                tm = {k: v for k, v in res["teams"].items() if v["lid"] in lg}
                ch = {k: v for k, v in res["champs"].items() if v["lid"] in lg}
                mids = {x for v in lg.values() for f in v["flights"] for x in f["mids"]} | \
                       {x for v in ch.values() for x in v["mids"]}
                ma = {k: v for k, v in res["matches"].items() if k in mids}
                ma = {k: _canon_match(v) for k, v in ma.items()} if ALIAS else ma
                tm = {k: dict(v, ro=[[ALIAS.get(p, p), n] for p, n in v["ro"]]) for k, v in tm.items()} if ALIAS else tm
                for k_, v_ in ma.items():  # USTA rating in effect on the match date, per player (player pages' mixed rows)
                    for ln_ in v_["lines"]:
                        for p_, u_ in (ln_.get("u") or {}).items():
                            LINE_U.setdefault((k_, p_), u_)
                        if ln_.get("p") is not None:  # win chance on profile match rows (Shirin, 2026-12-19)
                            for p_ in ln_["h"]:
                                LINE_P.setdefault((k_, p_), ln_["p"])
                            for p_ in ln_["a"]:
                                LINE_P.setdefault((k_, p_), 100 - ln_["p"])
                pids = set()
                for m in ma.values():
                    for ln in m["lines"]:
                        pids.update(x for x in ln["h"] + ln["a"] if not x.startswith("~"))
                for t in tm.values():
                    pids.update(p for p, _ in t["ro"] if p and not str(p).startswith("~"))
                plist = sorted(p for p in pids if p in people)
                ix = {p: i for i, p in enumerate(plist)}
                rf = lambda x: ix.get(x, x if str(x).startswith("~") else "~" + str(x))  # noqa: E731
                ma_raw = ma
                ma = {k: dict(v, lines=[dict(ln, h=[rf(x) for x in ln["h"]], a=[rf(x) for x in ln["a"]],
                                             **({"q": {ix[p]: q for p, q in ln["q"].items() if p in ix}} if ln.get("q") else {}),
                                             **({"u": {ix[p]: u for p, u in ln["u"].items() if p in ix}} if ln.get("u") else {}),
                                             **{k: [rf(x) for x in ln[k]] for k in ("dq", "st") if isinstance(ln.get(k), list)})
                                        for ln in v["lines"]]) for k, v in ma.items()}
                for m in ma_raw.values():
                    t_ = tm.get(m.get("h")) or tm.get(m.get("a"))
                    if t_ and t_["lid"] in lg:
                        note_line_format(lg[t_["lid"]], m)
                strength = {k: team_strength(k, v, ma_raw, people_info, lg[v["lid"]], people) for k, v in tm.items()}
                # second pass: each team's Sharks against the strongest other team in its flight (SHARKS_OPP)
                SHARKS_OPP.clear()
                for k, v in tm.items():
                    for f in lg[v["lid"]].get("flights") or []:
                        if k not in f.get("teams") or []:
                            continue
                        rivals = [strength[t]["_eskl"] for t in f["teams"] if t != k and t in strength
                                  and strength[t].get("_eskl")]
                        if rivals:
                            best_ = max(rivals, key=lambda e: sum(e) / len(e))
                            SHARKS_OPP[k] = best_ if "/" in str(lg[v["lid"]].get("level") or "") or \
                                "TRI" in str(lg[v["lid"]].get("tag") or "").upper() else \
                                sorted(best_, reverse=True)
                strength = {k: team_strength(k, v, ma_raw, people_info, lg[v["lid"]], people) if k in SHARKS_OPP
                            else strength[k] for k, v in tm.items()}
                SHARKS_OPP.clear()
                match_chances(ma, strength, tm, lg)
                for st_ in strength.values():
                    st_.pop("_eskl", None)
                    st_.pop("_ep", None)
                for k, st_ in strength.items():
                    if st_.get("skl"):
                        st_["skl"] = [[sl, [ix.get(p, p) for p in ps], vals] for sl, ps, vals in st_["skl"]]
                    st_["lv"] = line_view(k, ma_raw)
                for k, st_ in strength.items():
                    then = st_.pop("_then", None) or {}
                    et = st_.pop("_et", None) or {}
                    es = st_.pop("_es", None) or {}
                    sd = st_.pop("_sd", None) or {}
                    if et and lg[tm[k]["lid"]].get("status") == "complete":  # engine shIQ then, in roster order
                        st_["et"] = [et.get(p) for p, _ in tm[k]["ro"]]
                        if es:  # singles strength then, same order (Matchups' singles lines)
                            st_["es"] = [es.get(p) for p, _ in tm[k]["ro"]]
                            st_["sd"] = [sd.get(p) for p, _ in tm[k]["ro"]]
                    mx_ = lg[tm[k]["lid"]].get("div") == "X"  # mixed rosters: mxQ now as a 4th field (Shirin, 2026-12-10)
                    tm[k] = dict(tm[k], ro=[[ix[p] if p in ix else p, n, then.get(p)]
                                            + ([_mxq.disp_asof(ALIAS.get(p, p), (9999, 12, 31))] if mx_ else [])
                                            for p, n in tm[k]["ro"]])
                tm = {k: dict(v, **strength[k]) for k, v in tm.items()}
                data = {"state": st.upper(), "stateName": index["name"], "section": sb.section, "year": year,
                        "season": season, "leagues": lg, "teams": tm, "matches": ma, "champs": ch,
                        "P": [[p] + people[p] for p in plist]}
                xp.add(season, lg, tm, ch, ma_raw, people)
                pending.append((d / f"{year}-{season}.js", data))  # written once every state is built (cross-state links)
                summ = {}
                for k, v in lg.items():
                    w = None
                    status = v["status"]
                    dcid = (v.get("champs") or {}).get("Districts")
                    if dcid and ch.get(dcid, {}).get("teams") and not _playoff_done(ch[dcid], ma):
                        status = "progress"  # a Districts playoff still being played: no winner yet (Shirin, 2026-12-04)
                    elif dcid and ch.get(dcid, {}).get("teams"):
                        r0 = ch[dcid]["teams"][0]
                        tt = tm.get(r0.get("t") or "")
                        w = [r0.get("t"), (tt or {}).get("n") or r0.get("n"), (tt or {}).get("cap") or r0.get("cap"),
                             bool(tt and (tt.get("far") or [""])[0] == "Nationals")]
                    elif v["status"] == "complete" and v["flights"]:
                        best = max((f["st"][0] for f in v["flights"] if f["st"]), key=lambda r: (r[1], -r[2]), default=None)
                        if best:
                            tt = tm[best[0]]
                            w = [best[0], tt["n"], tt.get("cap"), False]
                    elif v["status"] == "progress" and (t0 := clinched(v["flights"], ma)):
                        w = [t0, tm[t0]["n"], tm[t0].get("cap"), False]
                    summ[k] = {"tag": v["tag"], "div": v["div"], "level": v["level"], "n": v["n"],
                               "status": status, "win": w, "champs": v.get("champs") or {}}
                    if any(f.get("ar") for f in v["flights"]):  # NorCal: teams and winner per area
                        summ[k]["ar"] = _area_summary(v, ch, ma, tm)
                ys[season] = summ
                for mid in ma:
                    MATCH_LINKS[mid] = [st.lower(), year, season]
                    MATCH_STATES.setdefault(mid, {})[st.lower()] = [st.lower(), year, season]
                on_line = {(p_, m_[s_]) for m_ in ma_raw.values() for ln_ in m_["lines"] for s_ in "ha" for p_ in ln_[s_]}
                for t in tm.values():
                    rec = next((r[1:3] for f in lg[t["lid"]]["flights"] for r in f["st"] if r[0] == t["t"]), [0, 0])
                    L_ = lg[t["lid"]]
                    signing = L_["status"] == "registration"
                    # player pages list the teams they're registering on (Shirin, 2026-12-12), and keep a team whose
                    # league has just started there until their first line for it puts it on their Teams card
                    if signing or ("forming" in crawl and L_["status"] == "progress"):
                        for p_, *_ in t.get("ro") or []:
                            p_ = plist[p_] if isinstance(p_, int) else p_  # rosters hold people-table indices by now
                            if p_ in reg_pids.get(year, ()) and (p_, t["t"]) not in on_line:
                                REG_TEAMS.setdefault(p_, []).append([st.lower(), year, season, t["t"], t["lid"], t["n"],
                                                                      L_["level"], L_["tag"], L_["div"]])
                    for raw_tid in ([] if signing else sb.raw_of.get(t["t"], [])):  # no matches yet: player pages keep the played season as current
                        TEAM_LINKS[raw_tid] = [st.lower(), year, season, t["t"], t["lid"], rec[0], rec[1]]
                    search_teams.append([t["n"], year, season, t["t"], v["div"] if False else lg[t["lid"]]["div"],
                                         lg[t["lid"]]["level"], lg[t["lid"]]["tag"], t.get("cap")])
            if xp.L and not crawl.get("registration"):
                (d / f"xp-{year}.js").write_text("TM.xp(" + json.dumps(xp.out(st, year), ensure_ascii=False,
                                                                   separators=(",", ":")) + ");\n", encoding="utf-8")
                xp_years.append(year)
            stats[(st, year)] = (len(res["leagues"]), len(res["teams"]), len(res["matches"]))
        # years where nothing has been played yet: every league of this region is still signing up
        index["reg"] = [y for y, ss in index["years"].items()
                        if ss and all(L["status"] == "registration" for lg in ss.values() for L in lg.values())]
        index["teams"] = search_teams
        index["xp"] = xp_years  # years with a Singles & Doubles explorer file
        # lefties (Shirin's list, data/lefties.json): the explorers put her L hand after their names (2026-12-09)
        try:
            index["lefty"] = json.loads((DATA_DIR / "lefties.json").read_text()).get("pages") or []
        except (OSError, ValueError):
            index["lefty"] = []
        # Home is per state: its own Bump watch and Bumped lists (Shirin, 2026-12-02)
        index["bumpWatch"] = (bump_watch.get(st.upper(), []) if isinstance(bump_watch, dict) else bump_watch) or []
        hp = (home_panel or {}).get(st.upper()) if isinstance(home_panel, dict) and "bumped" not in home_panel else (home_panel if st == "NV" else None)
        if hp:
            index["home"] = hp
        (d / "index.js").write_text("TM.index(" + json.dumps(index, ensure_ascii=False, separators=(",", ":")) + ");\n",
                                    encoding="utf-8")
        # [name, page, NTRP, registered city + state, gender, shIQ, mxQ, engine shIQ, engine mxQ, mixed lines,
        #  singles strength, singles lines, shown singles rating,
        #  shown mxQ (any mixed line), doubles lines (mixed left out)]: search rows show the NTRP in the person's
        # gender ink and the place on the right (Shirin, 2026-12-03); a follow card whose player has no line in
        # the newest year takes the header shIQ from here
        # ... then mxQ, for a follow card's header like the profile's (Shirin, 2026-12-11): mixed-only players, and
        # players with MXQ_HEADER_LINES or more mixed lines in the past year
        from engine.player_page import MXQ_HEADER_LINES
        year_ago = (_date.today() - _timedelta(days=365)).timetuple()[:3]

        def _mx(cpid, sq):
            pts = _mxq.DISP.get(cpid)
            if not pts:
                return None
            if sq is None or sum(1 for k, _ in pts if k >= year_ago) >= MXQ_HEADER_LINES:
                return round(pts[-1][1], 2)
            return None
        plist = sorted({(name_case(v.get("name")), v.get("page"), v.get("usta") or "", v.get("place") or "", v.get("g") or "",
                         round(v["shiq"], 2) if isinstance(v.get("shiq"), (int, float)) else None,
                         _mx(cpid, v.get("shiq") if isinstance(v.get("shiq"), (int, float)) else None),
                         # engine shIQ, for Matchups' and the Predictor's win chances (Shirin, 2026-12-19)
                         # then internal mxQ today and mixed lines rated, for mixed chances (Shirin, 2026-12-21)
                         *odds_inputs(cpid, v),
                         # singles strength (engine shIQ + shrunk singles offset) and rated singles lines, for
                         # Matchups' separate singles edge (Shirin, 2026-12-23: Dan Michalski, no singles, was 71%
                         # over Nabil Nassri, a singles player)
                         *singles_inputs(cpid, v),
                         # the singles rating people see (player pages, Team matchups' singles lines); None with no singles
                         round(v["ssq"], 2) if v.get("ssq") is not None else None,
                         # mxQ today for anyone with a rated mixed line, however few ([6] is only for people who play a
                         # lot of it): mixed pairs in Matchups show it (Shirin, 2026-12-23)
                         round(_mxq.DISP[cpid][-1][1], 2) if _mxq.DISP.get(cpid) else None,
                         int(v.get("dn") or 0))
                        for cpid, v in people_info.items() if v.get("page") and v.get("name")}, key=lambda t: t[:5])
        (d / "people.js").write_text("TM.people(" + json.dumps([list(x) for x in plist], ensure_ascii=False,
                                                                separators=(",", ":")) + ");\n", encoding="utf-8")

    def link_states():
        # other states' playoff teams link their own state's team page, now that every state's teams are known
        for ct, xr in xraw:
            if ct not in TEAM_LINKS and xr in TEAM_LINKS:
                TEAM_LINKS[ct] = TEAM_LINKS[xr]  # player-page rows too

    def finish() -> dict:
        """The waiting season files; returns {state: [(playoff team key, its roster page or None, its other keys)]}."""
        lines = played_lines(year_crawls)
        pages = defaultdict(list)
        for path, data in pending:
            for cid, C in (data.get("champs") or {}).items():
                for k, row in enumerate(C.get("teams") or []):
                    xr = row.pop("xr", None)
                    ct = row.pop("ct", None)
                    cts = row.pop("cts", None) or []
                    if xr and xr in TEAM_LINKS:
                        row["x"] = TEAM_LINKS[xr][:4]
                    elif ct and not row.get("t"):
                        pages[path.parent.name].append((ct, _roster_only_team(data, cid, C, k, row, ct, people_info), cts))
            roster_ratings(data, dates, lines, people_info)
            path.write_text("TM.season(" + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ");\n",
                            encoding="utf-8")
        by_state = defaultdict(list)
        for path, data in pending:
            by_state[path.parent].append(data)
        for d, datas in by_state.items():
            write_rosters(d, datas)
        return pages

    n_workers = min(parallel.workers(each_mb=2600), len(states))
    if n_workers < 2:
        for st in states:
            build_state(st)
        link_states()
        roster_pages = finish()
    else:
        roster_pages = _build_states(states, build_state, link_states, finish, xraw, stats, n_workers)
    for st in states:
        for ct, page, cts in roster_pages.get(st.lower()) or ():
            if page:
                TEAM_STATES.setdefault(ct, {})[st.lower()] = page
            for c in cts:  # its other flights' keys open the same roster page
                TEAM_STATES.setdefault(c, {}).update(TEAM_STATES.get(ct) or {})
    from engine.site_pages import write_shells
    write_shells([(st.upper(), STATE_NAMES.get(st.upper(), st)) for st in states])
    write_moved(people_info)
    from engine.schedule import write_all as write_schedules
    write_schedules()  # sitedata/<st>/schedule.js from data/schedule/ (league calendar)
    _fill_season_levels(year_crawls)
    return stats


def _build_states(states: list, build_state, link_states, finish, xraw: list, stats: dict, n: int) -> dict:
    """build_site's states on n cores (engine/parallel.py), with the same result as one after another. Each worker
    takes the next biggest state until none is left and hands over what its states learned (team and match links,
    levels, chances). Those merge in state order and go back to every worker, which then writes its season files."""
    size = {st: sum(f.stat().st_size for f in (DATA_DIR / "crawl").glob(f"*/{st.lower()}.json")) for st in states}
    todo = sorted(states, key=lambda st: -size[st])
    take = parallel.counter()
    keep_first = (SEASON_U, LINE_U, LINE_P)  # the first state to know an entry keeps it
    keep_last = (TEAM_LINKS, MATCH_LINKS)    # a later state's entry replaces an earlier one's

    def worker(_i, sync):
        found = {}
        while (k := take()) < len(todo):
            for t in keep_first + keep_last + (MATCH_STATES, REG_TEAMS, xraw, stats):
                t.clear()
            build_state(todo[k])
            # pickled right away: the next state starts from empty tables
            found[todo[k]] = pickle.dumps((keep_first, keep_last, MATCH_STATES, REG_TEAMS, xraw, stats, LINE_FMT),
                                          protocol=5)
        links, fmt = sync(found)
        TEAM_LINKS.clear()
        TEAM_LINKS.update(links)
        LINE_FMT.clear()
        LINE_FMT.update(fmt)
        return finish()

    def merge(founds):
        found = {st: v for f in founds for st, v in f.items()}
        fmt: dict = {}
        for st in states:
            firsts, lasts, match_states, reg_teams, raw, stat, fmt = pickle.loads(found[st])
            for t, got in zip(keep_first, firsts):
                for k, v in got.items():
                    t.setdefault(k, v)
            for t, got in zip(keep_last, lasts):
                t.update(got)
            for k, v in match_states.items():
                MATCH_STATES.setdefault(k, {}).update(v)
            for k, v in reg_teams.items():
                REG_TEAMS.setdefault(k, []).extend(v)
            xraw.extend(raw)
            stats.update(stat)
        link_states()
        return TEAM_LINKS, fmt  # line formats: the last state's, as when the states run one after another

    pages: dict = {}
    for got in parallel.run(worker, n, merge):
        pages.update(got)
    return pages


def write_moved(people_info: dict) -> None:
    """sitedata/moved.js: {crawl alias id: [page, id, name]} of every alias joined to a real player, so a follow saved
    on the alias's old page carries over to the real one (Shirin, 2026-12-29: John Shook had two pages)."""
    from engine import crawl_alias
    from engine.normalize import _nkey
    out = {}
    for old, real in sorted(crawl_alias.alias_map().items()):
        v = people_info.get(real) or {}
        if v.get("page"):
            out[old] = [v["page"], real, name_case(v.get("name"))]
    # a page that went away can free a "-2" address for a namesake, so the players sharing those names are here too
    shared = {_nkey(row[2]) for row in out.values()}
    for pid, v in people_info.items():
        if v.get("page") and not str(pid).startswith("x:") and _nkey(v.get("name") or "") in shared:
            out[pid] = [v["page"], pid, name_case(v.get("name"))]
    (OUT / "moved.js").write_text("TM.moved(" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ");\n",
                                  encoding="utf-8")


def write_rosters(d: Path, seasons: list[dict]) -> None:
    """sitedata/<st>/rosters.js: every team's roster names, so Team matchups' search finds a team by anyone on it
    (Shirin, 2026-12-22). {"N": [names], "R": {"<year>~<team id>": [name indices]}}, from the season files' data."""
    ix: dict[str, int] = {}
    rosters = {}
    for data in seasons:
        P = data.get("P") or []
        for tid, t in data["teams"].items():
            names = [P[r[0]][1] if isinstance(r[0], int) else str(r[0])[1:] if str(r[0]).startswith("~") else ""
                     for r in t.get("ro") or []]
            rosters[f"{data['year']}~{tid}"] = [ix.setdefault(n, len(ix)) for n in names if n]
    out = {"state": seasons[0]["state"], "N": list(ix), "R": rosters}
    (d / "rosters.js").write_text("TM.rosters(" + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ");\n",
                                  encoding="utf-8")


def _roster_only_team(data: dict, cid: str, C: dict, k: int, row: dict, ct: str,
                      people_info: dict | None = None) -> list | None:
    """Another state's playoff team with no team page of its own (we never crawled that state's season): a
    roster-only team from the opponent rosters (data/opponent_rosters), so its name still opens a page with its
    players and levels (Shirin, 2026-12-09: Montana Taylor at 2024 Sectionals). Players who played us link by
    the season's people table; the rest show their name and roster level. Returns the page's place in the site
    ([state, year, season, team id, league id], for TEAM_STATES), or None when there is nobody to list."""
    from engine.crawl_history import norm_name
    P = data.get("P") or []
    played = set()
    for mid in C.get("mids") or []:
        m = (data.get("matches") or {}).get(mid) or {}
        side = "h" if m.get("hk") == k else "a" if m.get("ak") == k else None
        if side:
            for ln in m.get("lines") or []:
                played.update(x for x in ln.get(side) or [] if isinstance(x, int))
    opp = _opp_rosters().get(ct)
    ro = []
    if opp and opp.get("roster"):
        by_name = {norm_name(P[i][1]): i for i in played if i < len(P)}
        for r in opp["roster"]:
            nm = name_case(r.get("name") or "")
            if not nm:
                continue
            ref = by_name.get(norm_name(nm), "~" + nm)
            ro.append([ref, roster_level({"ntrp": r.get("level")}), None])
    else:
        # no roster crawled: every team we have matches for still gets a page, listing the players who played for
        # it here (Shirin, 2026-12-09: "any team we've seen in matches should have a roster page")
        ro = [[i, None, None] for i in sorted((i for i in played if i < len(P)), key=lambda i: str(P[i][1]))]
    if not ro:
        return None
    tid = f"{cid}-t{k}"
    nm = "\u2009·\u2009".join(x for x in (row.get("n"), row.get("cap")) if x)  # "Montana · Taylor", like renamed teams
    team = {"n": nm, "sh": nm, "lid": C.get("lid"), "ro": ro, "po": cid}
    lg = (data.get("leagues") or {}).get(C.get("lid"))
    if people_info is not None and lg:
        team.update(_roster_only_strength(data, C, k, tid, ro, lg, people_info))
    data.setdefault("teams", {})[tid] = team
    row["r"] = tid
    # player-page rows link this page too, the player's own state's copy first (Shirin, 2026-12-09: Elaine's
    # Nationals opponents were plain text)
    return [str(data.get("state") or "").lower(), data.get("year"), data.get("season"), tid, C.get("lid")]


def _roster_only_strength(data: dict, C: dict, k: int, tid: str, ro: list, lg: dict, people_info: dict) -> dict:
    """Team avg, Lineup Avg and Sharks for a roster-only team, from the players we have ratings for and the
    playoff matches it played here (Shirin, 2026-12-16: "yes to team/lineup avg and sharks for roster only
    teams"). Works on raw ids like team_strength, then maps back to this season's P indexes."""
    P = data.get("P") or []
    raw = lambda x: P[x][0] if isinstance(x, int) and x < len(P) else x  # noqa: E731
    ms = {}
    for mid in C.get("mids") or []:
        m = (data.get("matches") or {}).get(mid) or {}
        side = "h" if m.get("hk") == k else "a" if m.get("ak") == k else None
        if not side:
            continue
        other = "a" if side == "h" else "h"
        ms[mid] = dict(m, **{side: tid, other: "~opp"}, lines=[
            dict(ln, h=[raw(x) for x in ln.get("h") or []], a=[raw(x) for x in ln.get("a") or []],
                 **({"q": {raw(x): q for x, q in ln["q"].items()}} if ln.get("q") else {}))
            for ln in m.get("lines") or []])
    team = {"ro": [[raw(p), n] for p, n, _ in ro]}
    people = {r[0]: r[1:] for r in P}
    st_ = team_strength(tid, team, ms, people_info, lg, people)
    et = st_.pop("_et", None) or {}
    es = st_.pop("_es", None) or {}
    sd = st_.pop("_sd", None) or {}
    if et and lg.get("status") == "complete":
        st_["et"] = [et.get(raw(r[0])) for r in ro]
        if es:
            st_["es"] = [es.get(raw(r[0])) for r in ro]
            st_["sd"] = [sd.get(raw(r[0])) for r in ro]
    for k_ in ("_eskl", "_ep"):
        st_.pop(k_, None)
    ix = {r[0]: i for i, r in enumerate(P)}
    if st_.get("skl"):
        st_["skl"] = [[sl, [ix.get(p, p) for p in ps], vals] for sl, ps, vals in st_["skl"]]
    st_["lv"] = line_view(tid, ms)
    then = st_.pop("_then", None) or {}
    for r in ro:  # roster "then" numbers, like league teams
        r[2] = then.get(raw(r[0]))
    return st_


_OPPR: dict | None = None


def _opp_rosters() -> dict:
    global _OPPR
    if _OPPR is None:
        f = DATA_DIR / "opponent_rosters" / "rosters_2024_2026.json"
        _OPPR = (json.loads(f.read_text()).get("teams") or {}) if f.exists() else {}
    return _OPPR
