"""
engine/crawl_history.py
Player-page match histories from the TennisLink team crawl
(data/tl_team_matches_<year>.json; see notes/tl-team-crawl.md).

Every crawled person gets a history: each (match id, line, side) ref in the
crawl's ``people`` section becomes one row in the same shape the player pages
already use (date, div, team, line, score, partners, opponents, ...), plus
person ids for partners and opponents so links and ratings never mix up
two people with the same name.

Pre-match ShiQ comes from ``shiq_timeline`` ({date: [before, after]}): players.json
for core players, data/shiq_crawl_people/ for everyone else.
"""
from __future__ import annotations

from collections import Counter
import functools
import json
import re
import unicodedata
from pathlib import Path


def _is_mixed(m: dict) -> bool:
    from engine.crawl_events import is_mixed
    return is_mixed(m)

ROOT = Path(__file__).resolve().parent.parent


from engine.crawl_people import load_crawl_people  # noqa: E402
from engine.shiq_display import lp_unpack  # noqa: E402


def _disp(tl: dict, level=None, asof: dict | None = None) -> dict:
    """A {key: [before, after]} timeline on the shIQ display scale, each key capped by the anchor it had then
    (asof, else level). Players.json timelines arrive already mapped (callers pass display_players)."""
    from engine.shiq_display import to_display
    asof = asof or {}
    return {d: [to_display(x, asof.get(d, level)) for x in v] if isinstance(v, list)
            else to_display(v, asof.get(d, level)) for d, v in tl.items()}


def _js(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return {}
    return v or {}


def level_of(m: dict, line: dict) -> str:
    from engine.crawl_events import _level
    lv = _level(m, line)
    if not lv:  # championship labels like 'USTA ADULT 18 & OVER- W3.0', 'League National Adult 40 3.5F'
        x = re.search(r"(\d\.\d)", m.get("league") or "")
        lv = x.group(1) if x else ""
    if not lv:  # men's flights: '4.0M', '4.5M Saturday' (no word break between the level and the M)
        x = re.search(r"(?<![\d.])(\d\.\d)(?![\d.])", m.get("flight") or "")
        lv = x.group(1) if x else ""
    if not lv:  # local playoffs ('Flight D'): the level is in the flight path, '... 18 & Over - 2.5W AM'
        x = re.search(r"(\d\.\d)\s*[WMF]?\b[^\d]*$", m.get("level") or "")
        lv = x.group(1) if x else ""
    if not lv:  # NorCal area playoffs (league 'UP'): the team codes carry it, 'Bay Club 40AW3.0A', 'Club CW6.5A-DT'
        for nm in (m.get("home"), m.get("away")):
            x = re.search(r"(?:\d\d[AM]|C)[WMX](\d{1,2}\.\d)", (nm or "").upper().replace(" ", ""))
            if x:
                lv = x.group(1)
                break
    return lv


def league_tag(m: dict) -> str:
    """Short league label: 18+, 40+, Fall, Weekday, Summer, Tri-Level, Districts, Sectionals, Nationals..."""
    from engine.midatlantic import is_regional
    if m.get("kind") == "champ":
        lv = (m.get("level") or "").upper()
        lg = (m.get("league") or "").upper()
        if "NATIONAL" in lv or "NATIONAL" in lg:
            return "Nationals"
        if any(is_regional(t.split("|")[1]) for t in m.get("teams") or [] if (t or "").count("|") >= 3):
            return "Regionals"
        if "PLAYOFF" in lg:
            return "Playoff"
        if " - " in lv:  # 'USTA/INTERMOUNTAIN - NEVADA'
            return "Districts"
        return "Sectionals"
    lg = (m.get("league") or "").upper()
    if "PLAYOFF" in lg:
        return "Playoff"
    return _league_kind(lg)


_LEAGUE_PATS = [(r"TRI[- ]?LEVEL", "Tri-Level"), (r"\b18 ?& ?OVER", "18+"), (r"\b40 ?& ?OVER", "40+"),
                (r"\b55 ?& ?OVER", "55+"), (r"\b65 ?& ?OVER", "65+"), (r"\b70 ?& ?OVER", "70+"),
                (r"ADULT (18|40|55|65)\b", None),  # 'League National Adult 40 3.5F'
                (r"\bCOMBO\b", "Combo"),  # NorCal "2026 COMBO - Daytime" (age-group combos above stay 40+/55+)
                (r"WEEKDAY", "Weekday"), (r"SENIOR", "Senior"), (r"SUMMER", "Summer"),
                (r"FLEX", "Flex"), (r"MIXED", "Mixed"), (r"FALL", "Fall"), (r"SPRING", "Spring")]


def _league_kind(text: str) -> str:
    from engine.midatlantic import league_kind
    if k := league_kind(text):
        return k
    for pat, tag in _LEAGUE_PATS:
        x = re.search(pat, text or "")
        if x:
            return tag or f"{x.group(1)}+"
    return ""


POSTSEASON = ("Playoff", "Districts", "Regionals", "Sectionals", "Nationals")


def league_sub(m: dict, crawl: dict) -> str:
    """For a postseason match, the league it came out of (18+, Tri-Level, Weekday...):
    read from the match's league, its level path, and the championship's own name and
    feeder team (Shirin, 2026-11-25: show it under Districts/Sectionals/...)."""
    texts = [m.get("league") or "", m.get("level") or ""]
    champs, teams = crawl.get("champ_flights", {}), crawl.get("teams", {})
    for tid in m.get("teams") or []:
        cf = champs.get((teams.get(tid) or {}).get("champ", "")) or {}
        texts += [cf.get("name") or "", cf.get("from_team") or ""]
    for s in texts:
        k = _league_kind(s.upper().replace("PLAYOFF", ""))
        if k:
            return k
    return ""


# State · Captain separator: thin space, middle dot, thin space
CAP_SEP = "\u2009·\u2009"
_ST_NAMES = {"NV": "Nevada", "UT": "Utah", "ID": "Idaho", "CO": "Colorado", "MT": "Montana", "WY": "Wyoming",
             "AZ": "Arizona", "NM": "New Mexico", "CA": "California", "TX": "Texas", "OR": "Oregon", "WA": "Washington"}


_CAPS: dict = {}


def cap_initial(last: str) -> str:
    """'Edge' -> 'J. Edge' when the crawls name exactly one captain with that last name
    (Shirin, 2026-12-02: first initial when we know it, last name alone otherwise)."""
    if not last or " " in last.strip():
        return last
    if not _CAPS:
        from engine.crawl_events import crawl_years, load_crawl
        idx: dict = {}
        for y in crawl_years():
            try:
                c = load_crawl(y) or {}
            except Exception:
                continue
            for t in (c.get("teams") or {}).values():
                for full in (t.get("captain"), t.get("co_captain")):
                    w = (full or "").split()
                    if len(w) >= 2:
                        idx.setdefault(w[-1].lower(), set()).add(w[0][0].upper())
        _CAPS.update(idx or {"": set()})
    ini = _CAPS.get(last.lower()) or set()
    return f"{next(iter(ini))}. {last}" if len(ini) == 1 else last


def champ_team_label(name: str) -> str:
    """'Nevada/Cunningham/18&Over3.0W' -> 'Nevada · Cunningham'; 'NV/EDGE/...' -> 'NV · Edge'.
    Thin spaces around the dot; the site sets the captain in italics (Shirin, 2026-12-02: no parens)."""
    parts = [x.strip() for x in name.split("/")]
    if len(parts) >= 3:
        def fix(s):  # keep TennisLink's own casing (NorCal, MOValley) unless it's all caps
            return s.title() if s.isupper() and len(s) > 3 and s != "NOVA" else s
        return f"{fix(parts[0])}{CAP_SEP}{cap_initial(fix(parts[1]))}"
    return name


# USTA sections: a team renamed after its section ('Intermountain/Kunz/...') is that section's winner
SECTION_NAMES = {"Intermountain", "NorCal", "SoCal", "Midwest", "Southern", "Southwest", "Eastern", "Northern",
                 "Caribbean", "Hawaii", "Middle States", "Mid-Atlantic", "MOValley", "Missouri Valley",
                 "New England", "Pacific NW", "PNW", "Texas", "Florida"}


_AREAS: dict = {}


def _areas_by_name() -> dict:
    """name -> set of home states seen for it in every season's crawl (section-only areas left out)."""
    if not _AREAS:
        from engine.crawl_events import crawl_years, load_crawl
        for y in crawl_years():
            try:
                c = load_crawl(y) or {}
            except Exception:
                continue
            for p in (c.get("people") or {}).values():
                a = p.get("area")
                if a and (a.title() if a.isupper() else a) not in SECTION_NAMES:
                    _AREAS.setdefault(norm_name(p.get("name") or ""), set()).add(a)
        _AREAS.setdefault("", set())
    return {k: set(v) for k, v in _AREAS.items()}


def is_renamed(name: str) -> bool:
    """District/section winners are renamed STATE/CAPTAIN/DIVISION (e.g. NV/Song/40&Over3.5W)."""
    return (name or "").count("/") >= 2


# Renamed teams whose club name isn't in the crawl, from Shirin (2026-11-24/25)
KNOWN_ORIGINS = {
    "NV/EDGE/18&OVERW4.0": "Spanish Oaks",
}


def _team_sig(text: str):
    u = (text or "").upper().replace(" ", "")
    age = re.search(r"(18|40|55|65)&OVER", u)
    return (age.group(1) if age else None, "TRI" in u, set(re.findall(r"\d\.\d", u)))


def renamed_team_origins(crawl: dict) -> dict[str, str]:
    """{team id: original club team name} for renamed teams (Shirin, 2026-11-25).
    The original is the same age group / level (or Tri-Level) team most of the
    renamed team's players also played on, when that's a clear winner."""
    teams, people = crawl.get("teams", {}), crawl.get("people", {})
    members: dict[str, set] = {}
    for pid, p in people.items():
        for tid in p.get("teams", []):
            members.setdefault(tid, set()).add(pid)
    out = {}
    for tid, t in teams.items():
        name = t.get("name") or ""
        if not is_renamed(name):
            continue
        known = KNOWN_ORIGINS.get(name.upper().replace(" ", ""))
        if known:
            out[tid] = known
            continue
        age, tri, lv = _team_sig(name)
        cnt: dict[str, int] = {}
        for pid in members.get(tid, ()):
            for o in people[pid].get("teams", []):
                ot = teams.get(o) or {}
                on = ot.get("name") or o.split("|")[-1]
                if is_renamed(on):
                    continue
                a2, tri2, lv2 = _team_sig(" ".join([ot.get("league", ""), ot.get("flight", ""), o]))
                if tri != tri2 or (not tri and (a2 != age or not lv & lv2)):
                    continue
                cnt[on] = cnt.get(on, 0) + 1
        best = sorted(cnt.items(), key=lambda kv: -kv[1])
        if best and best[0][1] >= 3 and (len(best) == 1 or best[0][1] >= 2 * best[1][1]):
            out[tid] = best[0][0]
    return out


def _line_label(lbl: str) -> str:
    """'#1 Doubles' -> '1# Doubles' (the standings' spelling, which the pills read)."""
    m = re.match(r"#(\d+)\s+(Singles|Doubles)", lbl or "")
    return f"{m.group(1)}# {m.group(2)}" if m else lbl


def load_timelines(players: list[dict], crawl: dict, data_dir: Path | None = None) -> dict[str, dict]:
    """{crawl person id: {date: [before, after]}}."""
    from engine import ratings as R
    from engine.crawl_events import person_keys
    pbn = R._build_players_by_name(players)
    keys = person_keys(crawl, pbn)
    out = {}
    for pid, k in keys.items():
        p = pbn.get(k)
        if p and p.get("shiq_timeline"):
            out[pid] = _js(p["shiq_timeline"])
    for pid, v in load_crawl_people(data_dir or ROOT / "data").items():
        if pid not in out and v.get("timeline"):
            out[pid] = _disp(_js(v["timeline"]), v.get("level_played"), lp_unpack(v.get("lp_dates")))
    return out


def load_line_timelines(players: list[dict], crawl: dict,
                        data_dir: Path | None = None, raw: bool = False,
                        singles: bool = False) -> dict[str, dict]:
    """{crawl person id: {"match id|line": [before, after]}}: each line's own change. raw=True keeps crawl
    people on the engine scale (pass raw players.json records too). singles=True: singles lines only, with
    the singles rating (shIQ + shrunk singles offset, no no-singles penalty) instead of shIQ."""
    from engine import ratings as R
    from engine.crawl_events import person_keys
    pbn = R._build_players_by_name(players)
    out = {}
    for pid, k in person_keys(crawl, pbn).items():
        p = pbn.get(k)
        f = "shiq_slines" if singles else "shiq_lines"
        if p and p.get(f):
            out[pid] = p[f]
    data_dir = data_dir or ROOT / "data"
    sl = {}
    if singles:
        sp = data_dir / "shiq_crawl_slines.json"
        sl = json.loads(sp.read_text()) if sp.exists() else {}
    for pid, v in load_crawl_people(data_dir).items():
        src = sl.get(pid) if singles else v.get("lines")
        if pid not in out and src:
            tl = _js(src)
            if raw:
                out[pid] = tl
                continue
            # each line capped as of its match date; only this crawl's lines (a person's other years come
            # from those years' crawls: here they'd have no date and fall back to TODAY's cap, and
            # callers merge the years, so the last year's call overwrote earlier lines with today's cap)
            byd = lp_unpack(v.get("lp_dates"))
            cm = crawl.get("matches") or {}
            tl = {ref: x for ref, x in tl.items() if ref.split("|")[0] in cm}
            asof = {ref: byd[d] for ref in tl
                    if (d := (cm.get(ref.split("|")[0]) or {}).get("date")) in byd}
            out[pid] = _disp(tl, v.get("level_played"), asof)
    return out


def person_player_keys(players: list[dict], crawl: dict) -> dict[str, dict]:
    """{crawl person id: players.json entry} for crawled people who are core players."""
    from engine import ratings as R
    from engine.crawl_events import person_keys
    pbn = R._build_players_by_name(players)
    return {pid: pbn[k] for pid, k in person_keys(crawl, pbn).items() if k in pbn}


@functools.lru_cache(maxsize=None)
def norm_name(s: str) -> str:
    """Same key the identity pass uses (scrapers.scrape_tl_teams.norm):
    accents dropped, punctuation such as ' and - turned into spaces."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def crawl_histories(crawl: dict, timelines: dict[str, dict],
                    lines: dict[str, dict] | None = None,
                    slines: dict[str, dict] | None = None) -> dict[str, list[dict]]:
    """{person id: [history rows, oldest first]}."""
    ident = crawl.get("identity_person", {})
    teams = crawl.get("teams", {})
    champs = crawl.get("champ_flights", {})
    matches = crawl.get("matches", {})

    def pid_of(name, team_id):
        return ident.get(f"{norm_name(name)}#{team_id}")

    lines = lines or {}
    slines = slines or {}

    def line_ss(pid, ref):
        """singles rating [going in, after] on a singles line (display scale)"""
        v = (slines.get(pid) or {}).get(ref)
        return [round(float(v[0]), 4), round(float(v[1]), 4)] if v else None

    def line_sq(pid, ref):
        v = (lines.get(pid) or {}).get(ref)
        return [float(v[0]), float(v[1])] if v else None

    def pre(pid, date, ref=None):
        v = line_sq(pid, ref) if ref else None
        if v is None:
            v = (timelines.get(pid) or {}).get(date)
        return f"{float(v[0]):.2f}" if v else None

    def chg(pid, date, ref=None):
        """This person's own shIQ change on this line (display scale): each player
        moves by a different amount, so each gets their own (Shirin, 2026-12-02)."""
        v = line_sq(pid, ref) if ref else None
        if v is None:
            v = (timelines.get(pid) or {}).get(date)
        return round(float(v[1]) - float(v[0]), 4) if v and len(v) > 1 else None

    origins = renamed_team_origins(crawl)
    by_name = dict(KNOWN_ORIGINS)
    for tid, o in origins.items():
        by_name.setdefault((teams[tid].get("name") or "").upper().replace(" ", ""), o)

    people = crawl.get("people", {})

    area_by_name = _areas_by_name()
    for _p in people.values():
        _a = _p.get("area")
        if _a and (_a.title() if _a.isupper() else _a) not in SECTION_NAMES:
            area_by_name.setdefault(norm_name(_p.get("name") or ""), set()).add(_a)

    @functools.lru_cache(maxsize=None)
    def match_words(mid):
        """(league, postseason league, mixed) labels of a match: the same for everyone who played in it"""
        m = matches[mid]
        tag = league_tag(m)
        return tag, league_sub(m, crawl) if tag in POSTSEASON else "", _is_mixed(m)

    @functools.lru_cache(maxsize=None)
    def side_name(mid, side, opp):
        """One side's team name on a match row, as its own players' pages show it or their opponents'."""
        m = matches[mid]
        return team_name((m.get("teams") or ["", ""])[side], m.get("away" if side else "home", ""), m, side, opp=opp)

    def side_area(m, side):
        """Most common home area of the players on one side of a match ('Idaho')."""
        cnt = Counter()
        tid = (m.get("teams") or ["", ""])[side]
        for ln in m.get("lines") or []:
            for n in ln.get("players_home" if side == 0 else "players_away") or []:
                a = (people.get(pid_of(n, tid)) or {}).get("area")
                if a and (a.title() if a.isupper() else a) in SECTION_NAMES:
                    a = None  # the crawl only knew this player's section
                if not a:  # use the name's state from any season's crawl when it's unambiguous
                    s_ = area_by_name.get(norm_name(n)) or set()
                    a = next(iter(s_)) if len(s_) == 1 else None
                if a:
                    cnt[a] += 1
        if not cnt:
            return None
        a = cnt.most_common(1)[0][0]
        return a.title() if a.isupper() else a

    def team_name(team_id, raw, m=None, side=None, opp=False):
        """Display name; renamed district/section winners show their club team's name.
        A section-wide name ('Intermountain/Kunz/...') reads as its state except at Nationals
        (Shirin, 2026-12-02: 'Idaho Kunz' at Sectionals)."""
        lbl = _team_name(team_id, raw)
        # the other state's team at Sectionals/Nationals reads state + captain ("Utah · Hales"), not the club
        # it came from (Shirin, 2026-12-03: Suzette's 11/6 row said "The Bagel Project")
        if opp and m is not None and is_renamed(raw) and league_tag(m) in ("Regionals", "Sectionals", "Nationals"):
            lbl = champ_team_label(raw)
            area, _, rest = lbl.partition(CAP_SEP)
            if rest and area.upper() in _ST_NAMES:
                lbl = _ST_NAMES[area.upper()] + CAP_SEP + rest
        if m is not None and CAP_SEP in lbl and league_tag(m) != "Nationals":
            area, rest = lbl.split(CAP_SEP, 1)
            if area in SECTION_NAMES:
                st = side_area(m, side)
                if st:
                    lbl = st + CAP_SEP + rest
        return lbl

    def _team_name(team_id, raw):
        t = teams.get(team_id) or {}
        if t.get("kind") == "champ":
            src = (champs.get(t.get("champ", "")) or {}).get("from_team")
            if src and src.split("|")[-1] and raw.upper().startswith("NEVADA/"):
                # our own club team that advanced (renamed STATE/CAPTAIN/DIVISION);
                # that league team may itself carry the renamed name
                club = src.split("|")[-1]
                if not is_renamed(club):
                    return club
                if src in origins:
                    return origins[src]
        if is_renamed(raw):
            return (origins.get(team_id) or by_name.get(raw.upper().replace(" ", ""))
                    or champ_team_label(raw))
        return raw

    out: dict[str, list[dict]] = {}
    from engine.crawl_events import awarded, dq_names, line_void, star_names
    for pid, person in crawl.get("people", {}).items():
        rows = []
        seen = set()
        for mid, lbl, side in person.get("matches", []):
            if (mid, lbl) in seen:
                continue
            seen.add((mid, lbl))
            m = matches.get(mid)
            if not m:
                continue
            line = next((ln for ln in m.get("lines", []) if ln.get("line") == lbl), None)
            if not line:
                continue
            hi = 0 if side == "home" else 1
            mine = line.get("players_home" if side == "home" else "players_away") or []
            theirs = line.get("players_away" if side == "home" else "players_home") or []
            tids = m.get("teams") or ["", ""]
            my_tid, op_tid = tids[hi], tids[1 - hi]
            partners = [n for n in mine if pid_of(n, my_tid) != pid]
            if len(partners) == len(mine):  # couldn't tell which name is her: drop one same-name entry
                partners = [n for n in mine if n.lower() != person["name"].lower()]
            p_ids = [pid_of(n, my_tid) for n in partners]
            o_ids = [pid_of(n, op_tid) for n in theirs]
            date = m.get("date", "")
            tag, sub, mixed = match_words(mid)
            wko = not mine or not theirs or not line.get("winner")
            # a played line whose winner the scorecard left out (NorCal area playoffs): kept out of records like a
            # default, but shown as played (Shirin, 2026-12-09: the 4/4 Districts row looked like a DQ)
            no_win = bool(mine and theirs and line.get("score") and not line.get("winner"))
            rows.append({
                "date": date, "mid": mid, "div": level_of(m, line) or "?", "league": tag,
                "league_sub": sub,
                "league_full": m.get("league", ""), "flight": m.get("flight", ""), "mixed": mixed,
                "my_team": side_name(mid, hi, False),
                "opp_team": side_name(mid, 1 - hi, True),
                "my_team_full": m.get("home" if side == "home" else "away", ""),
                "opp_team_full": m.get("away" if side == "home" else "home", ""),
                "my_tid": my_tid, "opp_tid": op_tid,
                "line": _line_label(lbl), "score": line.get("score", ""), "status": line.get("status", ""),
                "won": line.get("winner") == side, "wko": wko, "no_win": no_win,
                "dq": dq_names(line), "void": line_void(line),
                "star": star_names(line), "awarded": awarded(line) and awarded(line) == side,
                "partners": partners, "partner_ids": p_ids, "partner_r": [pre(x, date, f"{mid}|{lbl}") for x in p_ids],
                "partner_d": [chg(x, date, f"{mid}|{lbl}") for x in p_ids],
                "opps": theirs, "opp_ids": o_ids, "opp_r": [pre(x, date, f"{mid}|{lbl}") for x in o_ids],
                "opp_d": [chg(x, date, f"{mid}|{lbl}") for x in o_ids],
                "sq": line_sq(pid, f"{mid}|{lbl}"),
                # singles lines: everyone's singles rating going in and after (Shirin, 2026-12-23)
                "ssq": line_ss(pid, f"{mid}|{lbl}"),
                "opp_s": [line_ss(x, f"{mid}|{lbl}") for x in o_ids],
                "year_end": (m.get("year_end") or {}).get("counts"),
            })

        def k(r):
            mm = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", r["date"])
            return (int(mm.group(3)), int(mm.group(1)), int(mm.group(2))) if mm else (0, 0, 0)
        rows.sort(key=k)
        if rows:
            out[pid] = rows
    return out


class TimelinePit:
    """pit(_, date, _) -> ShiQ going into that date; .post(_, date, _) -> ShiQ after it.
    Same call shape as build_html._make_pit_rating, for one person."""

    def __init__(self, timeline: dict):
        self.tl = timeline or {}

    def __call__(self, _nk, date, _div=None):
        v = self.tl.get(date)
        return f"{float(v[0]):.2f}" if v else None

    def post(self, _nk, date, _div=None):
        v = self.tl.get(date)
        return float(v[1]) if v else None
