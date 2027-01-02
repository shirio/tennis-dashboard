# ===========================================================================
# IMPORTANT NOTES — read before editing this file
# ===========================================================================
# 1. Builds nv_directory.html (every player on USTA's Nevada NTRP list) and
#    one page per player we have match history for: players/nv/<id>.html.
# 2. The player list comes from data/ntrp_nv_<year>.json (scraped with
#    scrapers/scrape_ntrp_list.py, parsed with scrapers/ntrp_list.py). Until
#    the 2026 list exists, the directory falls back to our own NV players.
# 3. Match history reuses build_html._traverse_match_histories and the shared
#    point-in-time rating lookup (build_html._make_pit_rating) so player pages
#    agree with the state dashboards.
# 4. These notes must be preserved unless the user explicitly says to remove them.
# ===========================================================================
"""
engine/build_directory.py
Nevada player directory + per-player match-history pages.

    from engine.build_directory import build_directory
    build_directory()          # writes nv_directory.html + players/nv/*.html
"""
from __future__ import annotations

from engine.season import bump_season
import functools
import gc
import hashlib
import html as _html
import json
import os
import re
import urllib.parse
from collections import defaultdict
from pathlib import Path

from engine.build_html import (
    _LINE_PILL_COLORS,
    _abbrev_team,
    _date_sort_key,
    _line_label_short,
    _make_pit_rating,
    _nkey,
    _traverse_match_histories,
)
from engine import parallel
from engine.appeals import appeal_call, appeal_guess, load_dynamics
from engine.crawl_people import load_crawl_people
from engine.ntrp_defs import RATING_TYPES, format_ntrp, parse_ntrp

DATA_DIR = Path("data")
PLAYERS_JSON = DATA_DIR / "players.json"
STATE = "NV"
DIRECTORY_HTML = Path("nv_directory.html")
PLAYER_DIR = Path("players") / "nv"
# Pages for every crawled player (all states) instead of Nevada's crawl only.
# The public site on Cloudflare R2 is built with ALL_STATES=1 by
# .github/workflows/deploy-r2.yml; the committed copy (GitHub Pages, 1 GB cap)
# stays Nevada-only.
ALL_STATES = os.environ.get("ALL_STATES") == "1"
YEAR_FROM = 2026
YEAR_TO = 2027
CRAWL_FIRST_YEAR = 2024  # oldest season in data/crawl/
DIR_YEARS = (2022, 2023, 2024, 2025, 2026, 2027)  # directory columns, oldest first


def _esc(s) -> str:
    return _html.escape(str(s if s is not None else ""), quote=True)


from engine.shiq_display import display_crawl_people, display_players


def _load(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


# ---------------------------------------------------------------------------
# Name matching (USTA list <-> our match database)
# ---------------------------------------------------------------------------

def match_key(name: str) -> str:
    """Loose key: lowercase, punctuation dropped, single spaces."""
    s = _nkey(name or "")
    s = re.sub(r"[.'’,]", "", s)
    s = re.sub(r"[-_]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def first_last_key(name: str) -> str:
    """First and last token only, so 'Shi L Oskooi' == 'Shi Oskooi'."""
    toks = match_key(name).split()
    if len(toks) < 2:
        return " ".join(toks)
    return f"{toks[0]} {toks[-1]}"


def link_usta_to_db(usta: list[dict], db_players: list[dict]) -> dict[int, dict]:
    """Map index in `usta` -> db player. Only unique matches on both sides are linked.

    Our database is women-only, so only USTA rows with gender F are candidates.
    """
    by_full: dict[str, list[dict]] = defaultdict(list)
    by_fl: dict[str, list[dict]] = defaultdict(list)
    for p in db_players:
        by_full[match_key(p["name"])].append(p)
        by_fl[first_last_key(p["name"])].append(p)

    usta_full: dict[str, list[int]] = defaultdict(list)
    usta_fl: dict[str, list[int]] = defaultdict(list)
    for i, r in enumerate(usta):
        if (r.get("gender") or "F") != "F":
            continue
        usta_full[match_key(r["name"])].append(i)
        usta_fl[first_last_key(r["name"])].append(i)

    links: dict[int, dict] = {}
    used: set[str] = set()
    for k, idxs in usta_full.items():
        cands = by_full.get(k, [])
        if len(idxs) == 1 and len(cands) == 1:
            links[idxs[0]] = cands[0]
            used.add(cands[0]["id"])
    for k, idxs in usta_fl.items():
        idxs = [i for i in idxs if i not in links]
        cands = [p for p in by_fl.get(k, []) if p["id"] not in used]
        if len(idxs) == 1 and len(cands) == 1 and len(usta_fl[k]) == 1:
            links[idxs[0]] = cands[0]
            used.add(cands[0]["id"])
    return links


TR_HISTORY = Path("data") / "rating_history_tr.json"
TR_FIRST_YEAR = 2022   # the TennisRecord history pull covers 2022 on


def _tr_history() -> dict[str, dict[int, float]]:
    """{name key: {year: level}} from TennisRecord team rosters
    (scrapers/scrape_tennisrecord_history.py). Rosters give the level a player
    played at that season, with no rating letter."""
    if not TR_HISTORY.exists():
        return {}
    out: dict[str, dict[int, float]] = {}
    for r in json.loads(TR_HISTORY.read_text()):
        cur = (r.get("current") or {}).get("level")
        if cur is not None:
            out.setdefault(_nkey(r["name"]), {})["cur"] = float(cur)
        played = [int(y) for y, v in (r.get("years") or {}).items()
                  if str(y).isdigit() and (v or {}).get("matches")]
        if played:
            out.setdefault(_nkey(r["name"]), {})["first"] = min(played)
        for y, v in (r.get("years") or {}).items():
            try:
                out.setdefault(_nkey(r["name"]), {})[int(y)] = float(v["level"])
            except (TypeError, ValueError, KeyError):
                continue
    return out


def _fill_letters(by_year: dict, tl_id: str | None) -> None:
    """A roster-only season (level, no letter) takes the letter of the rating a list dates to that season or before."""
    from engine.build_site import dated_letter
    for y, v in by_year.items():
        if v and v.get("level") is not None and not v.get("rating_type"):
            t = dated_letter(tl_id or "", v["level"], y)
            if t:
                by_year[y] = dict(v, rating_type=t.upper())


def _self_rate_after_gap(by_year: dict) -> None:
    """Mark a roster-only season (level, no letter) as S when the two seasons
    before it are blank and she played some season before those."""
    ys = sorted(by_year)
    for y in ys:
        v = by_year[y]
        if v.get("level") is None or v.get("rating_type"):
            continue
        if any((by_year.get(y - k) or {}).get("level") is not None for k in (1, 2)):
            continue
        if y - 1 not in by_year or y - 2 not in by_year:
            continue
        if any((by_year.get(e) or {}).get("level") is not None for e in ys if e < y - 2):
            by_year[y] = dict(v, rating_type="S")


def link_years(rows_from: list[dict], rows_to: list[dict]) -> dict[int, dict]:
    """Map index in rows_from -> the same player's row in rows_to (name+city, then name)."""
    by_nc: dict[tuple, list[dict]] = defaultdict(list)
    by_n: dict[str, list[dict]] = defaultdict(list)
    for r in rows_to:
        by_nc[(match_key(r["name"]), (r.get("city") or "").lower(), r.get("gender"))].append(r)
        by_n[match_key(r["name"]) + "|" + (r.get("gender") or "")].append(r)
    from_n: dict[str, int] = defaultdict(int)
    for r in rows_from:
        from_n[match_key(r["name"]) + "|" + (r.get("gender") or "")] += 1
    out = {}
    for i, r in enumerate(rows_from):
        c = by_nc.get((match_key(r["name"]), (r.get("city") or "").lower(), r.get("gender")), [])
        if len(c) == 1:
            out[i] = c[0]
            continue
        nk = match_key(r["name"]) + "|" + (r.get("gender") or "")
        c = by_n.get(nk, [])
        if len(c) == 1 and from_n[nk] == 1:
            out[i] = c[0]
    return out


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------

def _year(date: str) -> str:
    m = re.search(r"(\d{4})\s*$", date or "")
    return m.group(1) if m else ""


def _is_singles(line: str) -> bool:
    return "singles" in (line or "").lower()


def compute_records(history: list[dict]) -> dict:
    """W-L splits from a player's history. Defaults (walkovers) are not counted."""
    def wl():
        return [0, 0]
    rec = {"overall": wl(), "by_year": defaultdict(wl), "by_div": defaultdict(wl),
           "by_div_type": defaultdict(wl), "singles": wl(), "doubles": wl(),
           "singles_by_div": defaultdict(wl), "doubles_by_div": defaultdict(wl)}
    for r in history:
        if r.get("wko") or r.get("void"):
            continue
        i = 0 if r["won"] else 1
        div = r["div"]
        kind = "singles" if _is_singles(r["line"]) else "doubles"
        rec["overall"][i] += 1
        rec["by_year"][_year(r["date"])][i] += 1
        rec["by_div"][div][i] += 1
        rec["by_div_type"][(div, kind)][i] += 1
        rec[kind][i] += 1
        rec[f"{kind}_by_div"][div][i] += 1
    return rec


def rec_years(code: str = STATE) -> list[int]:
    """Seasons the directory's Record column can switch to (Shirin, 2026-12-07): Nevada back to 2024 (its crawls
    start then), other states only the current season."""
    from engine.crawl_events import crawl_dir
    # a season after YEAR_FROM joins once the area's own results pull has played matches
    later = [y for y in _later_seasons() if (crawl_dir(y) / f"{code.lower()}.json").exists()]
    return (list(range(CRAWL_FIRST_YEAR, YEAR_FROM + 1)) if code.upper() == STATE else [YEAR_FROM]) + later


@functools.lru_cache(maxsize=1)
def _later_seasons() -> list[int]:
    """Seasons under way after YEAR_FROM, the newest complete one: in January 2027's winter leagues have results
    while the site's ratings lists, directory and Bump calls still sit on 2026 and the 2027 year-end list."""
    from engine.crawl_events import seasons_since
    return seasons_since(YEAR_FROM)


def record_by_year(history: list[dict], years: list[int]) -> list | None:
    """[wins, losses] for each of `years` (None when no lines that year) from a player page's history, counted
    like the page itself: calendar year of the match date, defaults and DQs left out. None when no lines at all."""
    # [wins, losses, mixed wins, mixed losses]: the mixed part feeds the "Mixed only" / "No mixed" picks (Shirin, 2026-12-11)
    out = {y: [0, 0, 0, 0] for y in years}
    for r in history or []:
        if r.get("wko") or r.get("void"):
            continue
        y = _year(r.get("date") or "")
        if y.isdigit() and int(y) in out:
            i = 0 if r.get("won") else 1
            out[int(y)][i] += 1
            if _row_mixed(r):
                out[int(y)][2 + i] += 1
    rec = [v if v[0] or v[1] else None for v in (out[y] for y in years)]
    return rec if any(rec) else None


def add_records(rows: list[list], pages: dict, code: str = STATE) -> None:
    """Append each directory row's W-L by season (index 10), matched to its player page by link."""
    ys = rec_years(code)
    by_href = {_page_href(pid): record_by_year(v.get("hist"), ys) for pid, v in pages.items()}
    for r in rows:
        del r[10:]
        r.append(by_href.get(r[3]) if r[3] else None)


def _wl(pair) -> str:
    return f"{pair[0]}–{pair[1]}"


# ---------------------------------------------------------------------------
# Shared CSS
# ---------------------------------------------------------------------------

_BASE_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
       color: #222; background: #fafafa; padding: 1.5rem 16px 3rem; }
a { color: #1a5fb4; text-decoration: none; }
a:hover { text-decoration: underline; }
.wrap { max-width: 1100px; margin: 0 auto; }
.crumbs { font-size: 13px; margin-bottom: .8rem; color: #666; }
.navbtns { float: right; display: inline-flex; gap: 6px; }
.navbtns button { font: inherit; font-size: 12px; color: #555; background: #fff; border: 1px solid #ddd;
                  border-radius: 12px; padding: 1px 9px; cursor: pointer; }
.navbtns button:hover { border-color: #bbb; color: #222; }
h1 { font-size: 1.5rem; margin-bottom: .2rem; }
.sub { color: #666; font-size: .92rem; margin-bottom: 1.2rem; }
.line-pill { display: inline-block; padding: 1px 6px; border-radius: 8px;
             font-size: 10px; font-weight: 700; margin-right: 3px; letter-spacing: .02em; }
.pill-s1 { background: #FDEBD0; color: #A04000; }
.pill-s2 { background: #FAD7A0; color: #784212; }
.pill-s3 { background: #F9E79F; color: #7D6608; }
.pill-d1 { background: #D6EAF8; color: #1A5276; }
.pill-d2 { background: #D5F5E3; color: #1E8449; }
.pill-d3 { background: #E8DAEF; color: #6C3483; }
.dp { display: inline-block; padding: 1px 7px; border-radius: 8px; font-size: 11px; font-weight: 700; }
.dp30 { background: #ddeeff; color: #1a5a9a; }
.dp35 { background: #fff0d8; color: #8a5200; }
.dp25 { background: #e6f4ea; color: #2d6a3e; }
.dp40 { background: #fde4e4; color: #9a2a2a; }
.dp45 { background: #efe3f7; color: #5e3485; }
.dp60, .dp70, .dp80, .dp90 { background: #ececec; color: #444; }
.up { color: #1e8449; font-weight: 700; }
.down { color: #b03a2e; font-weight: 700; }
.muted { color: #999; }
"""


# ---------------------------------------------------------------------------
# Directory page
# ---------------------------------------------------------------------------

_DH = ('<svg viewBox="0 0 12 11" width="10" height="9" fill="none" stroke="currentColor" stroke-width="1.4" '
       'stroke-linejoin="round" aria-hidden="true" style="vertical-align:-1px">'
       '<polygon points="1,10 6,1.5 11,10"/></svg>')
# Bump header: the Δ triangle with a small filled dot inside.
_BH = _DH.replace('</svg>', '<circle cx="6" cy="7.2" r="1.25" fill="currentColor" stroke="none"/></svg>')


_CHEV = '<svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="#A84C1C" stroke-width="1.5" fill="none"/></svg>'


DIR_LINES = 3  # rated lines before a singles rating, or a doubles rating beside one, shows
_DIR_IQ = 'sh<span class="iq">I</span>Q'
_DIR_PAIR = {"q": "qs", "qs": "q", "wd": "ws", "ws": "wd"}  # D and S columns under one title, picked as one

DIR_CHUNK = 2500  # rows inline in the page; the rest load right after in sitedata/<st>/dir-<n>.js


def _directory_html(rows: list[list], placeholder: bool, n_linked: int, code: str = STATE,
                    state_name: str = "Nevada", states: list | None = None) -> str:
    from engine.site_pages import icons_html, header_html, asset_v, canonical_html
    from engine.build_site import AREA_SECTION as _AREA_SECTION
    years = list(DIR_YEARS)
    # Leave off trailing years nobody has a rating for yet (e.g. 2027 before year-end
    # ratings come out); the year and its change column come back once data exists.
    while len(years) > 1 and not any(r[4][len(years) - 1] is not None for r in rows):
        years.pop()
    # and leading years with no data at all (other states' lists start in 2026)
    lo = 0
    while lo < len(years) - 1 and years[lo] < YEAR_FROM and not any(r[4][lo] is not None for r in rows):
        lo += 1
    hi = len(years)
    years = years[lo:]
    n = len(years)
    src_rows = rows
    rows = [r[:4] + [r[4][lo:hi], r[5][lo:hi]] + r[6:9] + [r[9][lo:hi]] + (r[10:11] or [None]) + [_mxq_now(r[3])]
            for r in rows]
    # r[12]: the singles rating, for people with 3+ rated singles lines; someone with under 3 doubles lines shows only that
    # one, as on rosters (Shirin, 2026-12-25: directory option 2A)
    for r in rows:
        sg, dn = _singles_now(r[3])
        r.append(sg)
        if sg is not None and dn < DIR_LINES:
            r[2] = None
    if _areas_cached(code.upper()):  # NorCal, VA, MD rows carry their areas for the area picker (Shirin, 2026-12-17)
        rows = [r + [_AREA_ROW.get(id(src)) or ""] for r, src in zip(rows, src_rows)]
    ryears = rec_years(code)
    # Rows sorted by name, so the rows in the page are the first ones the default sort shows.
    # A big state (Colorado: 13,603) loads the rest in chunks after the first paint (Shirin, 2026-12-02);
    # every state uses the same loader, Nevada just fits in one chunk.
    rows.sort(key=lambda r: (r[0].casefold(), r[0]))
    chunk_dir = Path("sitedata") / code.lower()
    for old in chunk_dir.glob("dir-*.js"):
        old.unlink()
    more = []
    for k, i in enumerate(range(DIR_CHUNK, len(rows), DIR_CHUNK), start=1):
        chunk_dir.mkdir(parents=True, exist_ok=True)
        body = "TMDIR(" + json.dumps(rows[i:i + DIR_CHUNK], separators=(",", ":"), ensure_ascii=False) + ");\n"
        f = chunk_dir / f"dir-{k}.js"
        f.write_text(body, encoding="utf-8")
        more.append(f"{f.as_posix()}?v={hashlib.sha1(body.encode()).hexdigest()[:10]}")
    total = len(rows)
    rows = rows[:DIR_CHUNK]
    data = json.dumps(rows, separators=(",", ":"), ensure_ascii=False)
    states = states or [(STATE, "Nevada")]
    states_js = json.dumps([[c, nm] for c, nm in states])
    types_json = json.dumps(RATING_TYPES)
    i_from = years.index(YEAR_FROM)
    # Column keys: s (sex), y<i> (year i), d<i> (change from year i-1 to year i), q (shIQ),
    # g1-g3 (spacer columns between sections).
    # Option B (Shirin, 2026-12-01): Sex, Name, the latest year and its change lead; then
    # "Rating history" newest first (each caret is the change into the year on its left);
    # then "Win power" (shIQ, WTN singles / doubles); then "Bump".
    L = n - 1
    sec = {"s": "", "n": ""}
    cols = [("s", "Sex"), ("y%d" % L, str(years[L]))]
    if L:
        cols.append((f"d{L}", f"Δ {years[L-1]}–{str(years[L])[-2:]}"))
    cols += [("g1", ""), ("p1a", "")]
    for i in range(L - 1, -1, -1):
        cols.append((f"y{i}", str(years[i])))
        sec[f"y{i}"] = "h"
        if i:
            cols.append((f"d{i}", f"Δ {years[i-1]}–{str(years[i])[-2:]}"))
            sec[f"d{i}"] = "h"
    cols += [("p1b", ""), ("g2", ""), ("p2a", ""), ("q", "shIQ"), ("qs", "shIQ"), ("mx", "mxQ"), ("wd", "WTN"), ("ws", "WTN"), ("r", "W–L"), ("rp", "Win %"), ("p2b", "")]
    # Record (W-L) sits in Win power, one plain right-aligned column; "All time" picker over "Record" (Shirin, 2026-12-07)
    # the Bump group is always in the Columns menu, off by default; off-season (engine/season.py) it's only there for
    # people who go looking (Shirin, 2026-12-28: "a hidden column, so it's still available to them")
    cols += [("g3", ""), ("p3a", ""), ("b", "Forecast"), ("e", "EoY"), ("p3b", "")]
    sec.update({"q": "w", "qs": "w", "mx": "w", "ws": "w", "wd": "w", "b": "b", "e": "b", "g1": "g1", "g2": "g2", "g3": "g3",
                "r": "w", "rp": "w",
                "p1a": "h", "p1b": "h", "p2a": "w", "p2b": "w", "p3a": "b", "p3b": "b",
                "y%d" % L: "", f"d{L}": ""})
    SECS = {"h": "Rating history", "w": "Win power", "b": "Bump"}
    # g = white gaps between sections; p = 10px shaded padding at each end of a section's band
    gaps = ("g1", "g2", "g3", "p1a", "p1b", "p2a", "p2b", "p3a", "p3b")
    # past years are one Columns row now, so they're all on or all off: on for desktop, off on phones (set in the
    # page, like Sex); past changes off (Shirin, 2026-12-08)
    default_on = {k: 1 for k, _ in cols
                  if not ((k[0] == "y" and int(k[1:]) < L) or (k[0] == "d" and int(k[1:]) < L) or k in ("b", "e", "s", "rp", "wd", "ws"))}  # WTN only when picked (Shirin, 2026-12-25)
    # Bump is off by default now that year-end ratings are out (Shirin, 2026-11-30)
    ckeys = [k for k, _ in cols if k not in gaps]
    _ks = ["s", "n"] + [k for k, _ in cols if k not in ("s", "n")]  # pads count: the hover strip's ends are the row's ends
    ends_css = ("\n".join(f"#tbl.fc-{k} tbody tr:hover td.c-{k} {{ border-radius: 8px 0 0 8px; }}" for k in _ks) + "\n"
                + "\n".join(f"#tbl.lc-{k} tbody tr:hover td.c-{k} {{ border-radius: 0 8px 8px 0; }}" for k in _ks))
    hide_css = "\n".join(f"table.h-{k} .c-{k} {{ display: none; }}" for k, _ in cols)
    # Every data section is one shaded band through the titles and all rows (Shirin, 2026-12-01)
    band = [k for k, _ in cols if sec.get(k) in ("h", "w", "b")]
    band_css = (", ".join(f"#tbl td.c-{k}" for k in band) + " { background: var(--band); }\n"
                # hover: one continuous strip, the hover color mixed under the band tint
                + ", ".join(f"#tbl tbody tr:hover td.c-{k}" for k in band)
                + " { background: linear-gradient(var(--band), var(--band)), #F3EFE4; }\n"
                + ", ".join(f"#tbl thead tr.ch th.c-{k}" for k in band)
                # !important: the shared pinned-header rule clears header backgrounds until the titles stick (Shirin 2026-12-02: the band runs up around the titles)
                + " { background: linear-gradient(var(--band), var(--band)), #FFFFFF !important; }\n"
                # if the titles are pinned (stuck), the bands carry on over the pinned surface
                + "#tbl.stuck thead tr.gh th.lb { background: linear-gradient(var(--band-top), var(--band)), var(--pinbg, #FFFFFF) !important; }\n"
                + ", ".join(f"#tbl.stuck thead tr.ch th.c-{k}" for k in band)
                + " { background: linear-gradient(var(--band), var(--band)), var(--pinbg, #FFFFFF) !important; }\n"
                # stuck titles paint their own backing (::before, for Safari) over the cell: it carries the band too,
                # or a band shows only on its pads (Shirin 2026-12-02: Rating as the only shaded group)
                + ", ".join(f"#tbl.stuck thead tr.ch th.c-{k}::before" for k in band)
                + " { background: linear-gradient(var(--band), var(--band)), var(--pinbg, #FFFFFF) !important; }\n"
                # the last visible title's backing reaches over the card's padding: the band stops at its own edge
                + ", ".join(f"#tbl.stuck thead tr.ch th.c-{k}.pin-l::before" for k in band)
                + " { background: linear-gradient(90deg, transparent calc(100% - var(--cardpad, 12px)), var(--pinbg, #FFFFFF) 0), linear-gradient(var(--band), var(--band)), var(--pinbg, #FFFFFF) !important; }\n"
                + "#tbl.stuck thead tr.gh th.lb::before { background: linear-gradient(var(--band-top), var(--band)), var(--pinbg, #FFFFFF) !important; border-radius: 10px 10px 0 0; }")
    heads = ['<th data-k="s" class="c-s sex">Sex</th>', '<th data-k="n" class="c-n">Name</th>']
    for k, lbl in cols:
        if k == "s":
            pass
        elif k in gaps:
            heads.append(f'<th class="c-{k} {"gap" if k[0] == "g" else "pad pa" if k[-1] == "a" else "pad pb"}" aria-hidden="true"></th>')
        elif k[0] == "d":
            i = int(k[1:])
            heads.append(f'<th data-k="{k}" class="c-{k} delta" '
                         f'aria-label="Change from {years[i-1]} to {years[i]}">{_DH}</th>')
        elif k[0] == "y":
            # history years read 'yy everywhere (desktop clipped the full years); the latest year-end column
            # keeps its full year (Shirin, 2026-12-02)
            yl = "NTRP" if k == "y%d" % L else f'’{lbl[-2:]}'  # the latest column is NTRP, backfilled (2026-12-10)
            heads.append(f'<th data-k="{k}" class="c-{k} num yr">{yl}</th>')
        elif k == "r":
            # "All time" season picker (placed by JS over the column) above "Record", which sorts (Shirin, 2026-12-07)
            pick = ('<button type="button" class="rsw" id="rsw" aria-haspopup="listbox" aria-controls="rmenu" aria-label="Record season">'
                    '<span id="rlab">All time</span><svg width="9" height="6" viewBox="0 0 10 6" aria-hidden="true">'
                    '<path d="M1 1l4 4 4-4" stroke="currentColor" stroke-width="1.6" fill="none"/></svg></button>')
            heads.append(f'<th data-k="r" class="c-r num rec">{pick}W–L</th>')
        elif k == "rp":
            # Win % for the same season pick; off by default (Shirin, 2026-12-08)
            heads.append('<th data-k="rp" class="c-rp num">Win %</th>')
        elif k in _DIR_PAIR:
            # shIQ and WTN each sit over a D and an S column that sort on their own (Shirin, 2026-12-25). The shared title
            # hangs from the S cell, which paints over the D one; tapping it sorts by D.
            top = f'<span class="qt">{_DIR_IQ if k == "qs" else "WTN"}</span>' if k in ("qs", "ws") else ""
            what = ("shIQ" if k[0] == "q" else "World Tennis Number") + (" singles" if top else " doubles")
            heads.append(f'<th data-k="{k}" class="c-{k} num" aria-label="{what}">{top}{"S" if top else "D"}</th>')
        else:
            heads.append('<th data-k="mx" class="c-mx num">mxQ</th>' if k == "mx" else
                         '<th data-k="e" class="c-e num">EoY</th>' if k == "e" else
                         '<th data-k="b" class="c-b bump">forecast</th>')
    # Columns menu grouped by section: USTA (Sex), Rating history (every year and change,
    # newest first, though the latest year sits by Name in the table), Win power, Bump
    # the latest year-end level and its change are USTA's own numbers: listed there as NTRP and Δ NTRP (Shirin, 2026-12-08)
    msec = dict(sec, s="u", **{"y%d" % L: "u", f"d{L}": "u"})
    MSECS = dict(SECS, u="USTA")
    morder = [c for c in cols if msec.get(c[0]) == "u"] + [c for c in cols if msec.get(c[0]) == "h"] \
        + [c for c in cols if msec.get(c[0]) not in ("u", "h")]
    menu, last = [], None
    # Every past year is one row, and every past change one row; the latest year and its change keep their own
    # rows (Shirin, 2026-12-08)
    hist_y = [f"y{i}" for i in range(L - 1, -1, -1)]
    hist_d = [f"d{i}" for i in range(L - 1, 0, -1)]
    span = f"{years[0]}–{str(years[L - 1])[-2:]}" if L > 1 else (str(years[0]) if L else "")
    grouped = False
    for k, lbl in morder:
        if k in gaps:
            continue
        if k in hist_y or k in hist_d:
            if grouped:
                continue
            grouped = True
            if last != "h":
                menu.append(f'<div class="mh">{MSECS["h"]}</div>')
                last = "h"
            menu.append(f'<label><input type="checkbox" class="vh" data-c="{",".join(hist_y)}"><span class="cl">{span}</span>'
                        '<span class="ck" aria-hidden="true">✓</span></label>')
            if hist_d:
                menu.append(f'<label><input type="checkbox" class="vh" data-c="{",".join(hist_d)}"><span class="cl">'
                            '<span class="dtri" aria-label="Change"><svg width="9" height="8" viewBox="0 0 8 7" aria-hidden="true"><path d="M4 0.5L7.5 6.5H0.5Z" fill="currentColor"/></svg></span> '
                            f'{span}</span><span class="ck" aria-hidden="true">✓</span></label>')
            continue
        if k in ("qs", "ws"):
            continue  # on the row of their D column: one shIQ pick and one WTN pick (Shirin, 2026-12-25)
        s = msec.get(k, "")
        if s != last and s in MSECS:
            menu.append(f'<div class="mh">{MSECS[s]}</div>')
        last = s
        # Δ rows use the site's small triangle, in muted ink (Shirin, 2026-12-02)
        if k == "y%d" % L:
            lbl = "NTRP"
        elif k == f"d{L}":
            lbl = "Δ NTRP"
        _lab = (_DIR_IQ if k == "q" else '<span class="mq q-x">mxQ</span>' if k == "mx" else
                ('<span class="dtri" aria-label="Change"><svg width="9" height="8" viewBox="0 0 8 7" aria-hidden="true"><path d="M4 0.5L7.5 6.5H0.5Z" fill="currentColor"/></svg></span> '
                 + _esc(lbl[2:]) if lbl.startswith("Δ ") else _esc(lbl)))
        menu.append(f'<label><input type="checkbox" class="vh" data-c="{k + "," + _DIR_PAIR[k] if k in _DIR_PAIR else k}"><span class="cl">'
                    + _lab + '</span><span class="ck" aria-hidden="true">✓</span></label>')
    menu = "".join(menu)
    note = ("<p class='note'>Showing our own Nevada players until the full USTA 2026 "
            "list is loaded.</p>" if placeholder else "")
    return f"""<!DOCTYPE html>
<html lang="en" data-st="{code.lower()}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="format-detection" content="telephone=no, date=no, address=no, email=no">
<title>{_esc(state_name)} players · Tennis Menace</title>
{canonical_html(f"{code.lower()}_directory.html")}
{icons_html("")}
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;family=IBM+Plex+Sans:wght@400;600&amp;display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/site.css{asset_v("site.css")}">
<style>
.dir {{ padding: 24px 24px 40px; }}
.dir-top {{ display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }}
.dir-top h1 {{ font-size: 30px; font-weight: 600; margin: 0; }}
.dir-top .count {{ font-size: 14px; color: var(--muted); }}
.controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 16px; position: relative; z-index: 30; }}
.dpill {{ position: relative; display: inline-flex; align-items: center; }}
.dpill select {{ appearance: none; -webkit-appearance: none; border: 0; border-radius: 999px; font: inherit; font-size: 14px; color: var(--ink2); cursor: pointer;
  padding: 6px 30px 6px 12px; background: var(--pill-off); box-shadow: 0 1px 2px rgba(50,45,30,.08); }}
.dpill select.on {{ background: var(--pill-on); color: #FFFFFF; }}
.dpill svg {{ position: absolute; right: 12px; pointer-events: none; }}
th.rec .rsw {{ position: absolute; top: 4px; right: 10px; border: 0; background: none; font: inherit; font-size: 12px; color: var(--muted); padding: 0; cursor: pointer;
  display: inline-flex; align-items: center; justify-content: center; gap: 3px; white-space: nowrap; }}
th.rec .rsw svg {{ flex: none; }}
/* years are labels, not math: the regular font, not the fixed-width number font (Shirin, 2026-12-08) */
#tbl th.yr, #rlab, .rmenu button {{ font-family: Inter, system-ui, -apple-system, sans-serif; font-variant-numeric: normal; font-feature-settings: normal; }}
#tbl thead tr.ch th.rec {{ padding-top: 22px; }}
/* phones: more room between the "All time" picker and "Record" (sort) so taps don't hit the wrong one (Shirin, 2026-12-08) */
@media (max-width: 760px) {{ th.rec .rsw {{ top: 8px; right: 6px; padding: 4px 0 2px; }} #tbl thead tr.ch th.rec {{ padding-top: 33px; }} }}
#tbl th.c-r, #tbl td.c-r, #tbl th.c-rp, #tbl td.c-rp {{ text-align: right; font-variant-numeric: tabular-nums; }}

.rmenu {{ z-index: 60; }}
.dmenu .mgh {{ display: block; padding: 8px 10px 2px; font-size: 12px; color: var(--muted); }}
/* Special: compact rows so the whole list fits on one screen, a check on the chosen one */
.dmenu.dsp {{ padding: 4px; }}
.dmenu.dsp .mgh {{ padding: 5px 8px 1px; font-size: 11px; }}
.dmenu.dsp .mgh ~ button {{ padding-left: 20px; }}  /* values indented under their NTRP / Bump sub-header (Shirin, 2026-12-02) */
.dmenu.dsp button {{ min-height: 23px; padding: 1px 8px; line-height: 1.3; gap: 14px; justify-content: flex-start; }}
.dmenu.dsp button svg {{ display: block; position: static; }}  /* not the pill chevron rule */
.dmenu.dsp button img.lefty {{ display: block; height: 17px; width: auto; }}
.dmenu.dsp .lfgap {{ display: block; height: 6px; }}
.dpill.lf::before {{ content: ''; position: absolute; right: 27px; top: 50%; width: 12px; height: 17px; margin-top: -9px; background: url(assets/lefty.png) center / contain no-repeat; pointer-events: none; z-index: 1; }}
.dmenu.dsp button::after {{ content: ''; width: 8px; height: 4px; margin: 0 2px -1px auto; flex: none; }}
.dmenu.dsp button.on::after {{ border-left: 2px solid var(--ink2); border-bottom: 2px solid var(--ink2); transform: translateY(-2px) rotate(-45deg); }}
.dpill select.on + svg path {{ stroke: #FFFFFF; }}
.dpill select:hover {{ filter: brightness(1.04); }}
.dmenu button:focus-visible {{ background: #F1ECE0; outline: none; }}
.qwrap {{ position: relative; display: flex; align-items: center; gap: 8px; padding: 6px 14px; border-radius: 999px; background: #FFFFFF; box-shadow: inset 0 0 0 1px #E4DFD2; flex: 0 1 240px; min-width: 0; }}
.qwrap input {{ border: 0; outline: none; background: transparent; font: inherit; font-size: 14px; color: var(--ink); min-width: 0; width: 100%; }}
.qwrap input::-webkit-search-cancel-button {{ -webkit-appearance: none; display: none; }}
.qx {{ width: 18px; height: 18px; border: 0; border-radius: 50%; background-color: #ECE8DC; color: #66706A; font-size: 0; line-height: 18px; padding: 0; cursor: pointer; flex: none; }}
.qx:hover {{ background-color: #E0DACB; color: var(--ink); }}
.qx[hidden] {{ display: none; }}
.colwrap {{ position: relative; display: inline-flex; margin-left: 4px; }}
/* Columns only changes what's shown about the same players: a text link right of the search box,
   not a filter pill (Shirin, 2026-12-01) */
.colbtn {{ border: 0; background: none; font: inherit; font-size: 13px; color: #A84C1C; cursor: pointer; padding: 2px 4px; border-radius: 6px; }}
.colbtn:hover {{ background: #F1ECE0; }}
.colmenu {{ position: absolute; right: 0; left: auto; top: calc(100% + 6px); z-index: 25; background: #FFFDF8; border-radius: 12px; padding: 6px; width: max-content;
  box-shadow: 0 10px 30px rgba(50,45,30,.18); }}
.colmenu[hidden] {{ display: none; }}
.colmenu {{ overflow-y: auto; overscroll-behavior: contain; -webkit-overflow-scrolling: touch; }}
.colmenu label {{ display: flex; gap: 16px; justify-content: space-between; align-items: center; box-sizing: border-box; min-height: 30px; padding: 0 8px; line-height: 1.3; border-radius: 8px; font-size: 14px; cursor: pointer; white-space: nowrap; }}
/* rows like the player page Columns menu: label left, ✓ right, plain UI font (Shirin, 2026-12-02) */
@media (hover: hover) {{ .colmenu label:hover {{ background: #F3EFE4; }} }}
.colmenu label:focus-within {{ background: #F3EFE4; }}
.colmenu .vh {{ position: absolute; opacity: 0; width: 1px; height: 1px; margin: 0; pointer-events: none; }}
.colmenu .cl {{ font-family: Inter, sans-serif; font-weight: 400; letter-spacing: 0; font-variant-numeric: normal; font-feature-settings: normal; font-size: 14px; color: var(--ink); }}
/* every row in body ink (grey would read as disabled); the orange check alone shows what's on; change rows indented (Shirin, 2026-12-02) */
.colmenu label {{ padding-left: 18px; }}  /* every item sits a little in under its group heading (Shirin, 2026-12-02) */
.colmenu .dtri {{ color: var(--label); display: inline-flex; vertical-align: 1px; }}
/* pinned titles: the card-edge fill of an end pad sits outside the band, never over it */
#tbl.stuck thead tr th.pad.pin-l::before {{ left: 100%; }}
#tbl.stuck thead tr th.pad.pin-f::before {{ right: 100%; }}
/* the label row reaches the card's edges too, so the pinned bar is one full-width surface */
#tbl.stuck thead tr.gh th:first-child::before, #tbl.stuck thead tr.gh th:last-child::after {{ content: ""; position: absolute; top: 0; bottom: 0; width: var(--cardpad, 12px); background: var(--pinbg, #FFFFFF); pointer-events: none; }}
#tbl.stuck thead tr.gh th:first-child::before {{ right: 100%; }}
#tbl.stuck thead tr.gh th:last-child::after {{ left: 100%; }}
.colmenu .ck {{ visibility: hidden; color: var(--accent); font-size: 13px; }}
.colmenu input:checked ~ .ck {{ visibility: visible; }}
.colmenu .reset {{ color: var(--accent); font-size: 13px; padding: 4px 8px; cursor: pointer; }}
.dir-card {{ display: inline-flex; flex-direction: column; max-width: 100%; padding: 14px 12px 10px; border-radius: 16px;
  background: linear-gradient(180deg, #FFFFFF 0%, #FAF7EF 100%); box-shadow: 0 1px 2px rgba(50,45,30,.06), 0 8px 24px rgba(50,45,30,.07); }}
.tbl-wrap {{ overflow-x: auto; }}
#tbl {{ border-collapse: separate; border-spacing: 0; font-size: 14px; line-height: 1.35; }}
#tbl th, #tbl td {{ padding: 0 10px; text-align: left; white-space: nowrap; }}
#tbl td {{ height: 30px; vertical-align: middle; }}
#tbl th {{ font-size: 13px; font-weight: 400; color: var(--muted); padding-bottom: 16px; cursor: pointer; user-select: none; vertical-align: bottom; line-height: 1.25;
  background: #FFFFFF; }}
#tbl th:hover {{ color: var(--ink); }}
.tq {{ text-decoration: underline dotted #A7AFA3; text-decoration-thickness: 1px; text-underline-offset: 3px; }}
/* bands: a warm apricot tint, deeper at the label (sage stays only in the top bar, Shirin 2026-12-02) */
#tbl {{ --band: rgba(214,150,96,.09); --band-top: rgba(214,150,96,.15); }}
#tbl th.gap, #tbl td.gap {{ width: 16px; min-width: 16px; padding: 0; cursor: default; }}
#tbl th.pad, #tbl td.pad {{ width: 10px; min-width: 10px; padding: 0; cursor: default; }}
#tb tr:last-child td.pa {{ border-bottom-left-radius: 10px; }}
#tb tr:last-child td.pb {{ border-bottom-right-radius: 10px; }}
{band_css}
#tbl thead tr.gh th {{ font-size: 12px; color: #9A9F95; text-align: center; padding: 0; height: 41px; cursor: default; vertical-align: bottom; }}  /* 14px from the band top to its label, 12px above the titles */
/* a section label is centered over its section's visible columns and may spill evenly into the gaps (Shirin, 2026-12-01) */
#tbl thead tr.gh th.lb {{ z-index: 4; background: linear-gradient(var(--band-top), var(--band)), #FFFFFF !important; border-radius: 10px 10px 0 0; box-shadow: inset 0 1px 0 rgba(255,255,255,.6); }}
#tbl.stuck thead tr.gh th {{ box-shadow: none; }}
#tbl thead tr.gh th .gl {{ position: absolute; left: 50%; bottom: 12px; transform: translateX(-50%); white-space: nowrap; }}
#tbl thead tr.ch th {{ top: calc(var(--pin-top, 0px) + var(--gh, 0px)); }}
#tbl.pin-js thead tr th {{ top: auto; }}
.colmenu .mh {{ font-size: 12px; color: var(--label); padding: 10px 8px 4px; }}
.colmenu .mh:first-child {{ padding-top: 4px; }}
#tbl.stuck thead th {{ box-shadow: 0 1px 0 #E4DFD2; }}
#tbl td.c-n a {{ color: var(--ink); }}
#tbl td.c-n a:hover {{ color: var(--accent); }}
#tbl td.c-n span.nolink {{ color: var(--muted); }}
#tbl tbody tr td {{ transition: background .1s; }}
#tbl tbody tr:hover td {{ background: #F3EFE4; }}
#tb tr.rowlink {{ cursor: pointer; }}  /* the whole row opens the player's page */
/* round the first / last VISIBLE cells (hidden columns are still :first/:last-child); ends() marks them */
{ends_css}
th .hl {{ position: relative; }}
th.sorted {{ z-index: 4; color: var(--ink) !important; }}
th.sorted .hl::after {{ content: "▲"; font-size: 8px; position: absolute; left: 100%; margin-left: 2px; top: 50%; transform: translateY(-50%); color: var(--ink); }}
th.sorted.desc .hl::after {{ content: "▼"; }}
/* Δ headers are narrow: room on both sides so the sort arrow never covers the next year (Shirin, 2026-12-02) */
#tbl th[data-k^="d"] {{ padding-left: 11px !important; padding-right: 11px !important; }}
th.num.sorted .hl {{ left: -9px; }}
th.sex.sorted .hl, th.bump.sorted .hl {{ left: -5px; }}
th.delta.sorted .hl {{ left: calc(var(--dx, 0px) - 5px); }}
th.sex, td.sex {{ text-align: center; color: var(--muted); }}
#tbl th.sex, #tbl td.sex {{ text-align: center; }}  /* #tbl th/td left-align was winning */
th.bump, td.bump {{ text-align: center; cursor: default; padding-left: 4px; padding-right: 4px; }}
.bu {{ color: #27500A; }} .blu {{ color: #8FB36C; }} .bd {{ color: #791F1F; }} .bld {{ color: #C98B86; }} .bh {{ color: var(--label); }}
.mv-up {{ color: #27500A; }} .mv-down {{ color: #791F1F; }}
#tbl th.delta, #tbl td.delta {{ text-align: center; padding-left: 4px; padding-right: 4px; }}  /* #tbl: the table's 10px cell padding was winning */
th.delta .hl {{ left: var(--dx, 0); }}
thead th.delta {{ z-index: 4; }}
td.num, th.num {{ text-align: right; }}
th.c-e .hl {{ display: inline-block; text-align: right; }}
td.ctr, th.ctr {{ text-align: center; }}
/* Win power numbers sit centered in their columns, digits all one width so decimals line up; the
   #tbl prefix beats the table's own left alignment, which was winning (Shirin, 2026-12-02) */
#tbl th.c-q, #tbl td.c-q, #tbl th.c-mx, #tbl td.c-mx, #tbl th.c-qs, #tbl td.c-qs, #tbl th.c-ws, #tbl td.c-ws, #tbl th.c-wd, #tbl td.c-wd {{ text-align: center; }}
#tbl td.c-q, #tbl td.c-mx, #tbl td.c-qs, #tbl td.c-ws, #tbl td.c-wd {{ font-variant-numeric: tabular-nums; }}
th.c-q.sorted .hl, th.c-qs.sorted .hl, th.c-mx.sorted .hl, th.c-wd.sorted .hl, th.c-ws.sorted .hl {{ left: -5px; }}
#tbl td.c-mx {{ color: #7646BE; }}
/* one title over a D and an S column of the same width, level with "All time" */
#tbl thead tr.ch th.c-qs, #tbl thead tr.ch th.c-ws {{ padding-top: 22px; z-index: 5; }}
table.pin-copy thead tr.ch th.c-qs, table.pin-copy thead tr.ch th.c-ws {{ position: relative !important; }}  /* the phone's pinned copy: its titles hang from their own cells too */
.qt {{ position: absolute; top: 3px; right: 0; width: calc(100% + var(--dw, 100%)); text-align: center; color: var(--muted); font-weight: 400; }}
@media (max-width: 760px) {{ .qt {{ top: 11px; }} #tbl thead tr.ch th.c-qs, #tbl thead tr.ch th.c-ws {{ padding-top: 33px; }} }}
th.ctr.sorted .hl {{ left: -5px; }}
.lt {{ color: inherit; text-transform: lowercase; cursor: help; }}
td.num .lt {{ display: inline-block; width: 1.4em; text-align: left; }}
#tbl th.yr, #tbl td[class^="c-y"] {{ padding-left: 2px; padding-right: 2px; }}
th.yr {{ text-align: center; }}
th.yr .hl {{ left: var(--cx, 0); }}
th.yr.sorted .hl {{ left: calc(var(--cx, 0px) - 5px); }}
.ap {{ margin-left: 1px; font-size: 11px; }}
.apc {{ color: #b26a00; }}
.caret {{ vertical-align: middle; position: relative; }}
.caret.down {{ transform: scaleY(-1); }}
.up {{ color: #27500A; }} .down {{ color: #791F1F; }} .caret.hold {{ color: #8E978B; }}
.ech {{ margin-right: 4px; vertical-align: 1px; }}
.more {{ margin: 12px 0 0; }}
#more[hidden] {{ display: none; }}  /* the site's .more style was beating [hidden]: no Show more once every row is listed */
.note {{ background: #fff8e1; border-radius: 10px; padding: .5rem .8rem; font-size: 13px; margin-bottom: .8rem; }}
{hide_css}
@media (max-width: 760px) {{ table:not(.show-s) .c-s {{ display: none; }} .dir {{ padding: 16px 16px 32px; }} .qwrap {{ flex: 1 1 220px; order: 9; }} .controls .colwrap {{ order: 10; margin-left: 6px; }} .dir-card {{ display: flex; padding: 10px 4px 8px; }} #tbl th, #tbl td {{ padding-left: 6px; padding-right: 6px; }} }}
/* Phones (Shirin, 2026-12-02): 'yy history years, a tight change column and section gaps so more
   columns fit next to the name, and the Name column frozen while the table scrolls sideways. */
@media (max-width: 760px) {{
  #tbl th.delta, #tbl td.delta, #tbl th[data-k^="d"] {{ padding-left: 0 !important; padding-right: 0 !important; width: 10px; min-width: 10px; max-width: 10px; }}
  /* D, S, mxQ, and W–L sit close, so all of them fit beside the name (Shirin, 2026-12-25: mxQ stays on phones) */
  #tbl th.c-q, #tbl td.c-q, #tbl th.c-qs, #tbl td.c-qs, #tbl th.c-mx, #tbl td.c-mx, #tbl th.c-wd, #tbl td.c-wd, #tbl th.c-ws, #tbl td.c-ws {{ padding-left: 1px; padding-right: 1px; }}
  #tbl th.c-wd, #tbl td.c-wd {{ padding-left: 6px; }}
  #tbl th.c-r, #tbl td.c-r {{ padding-left: 2px; padding-right: 1px; }} #tbl th.rec .rsw {{ right: 1px; }} .lr {{ letter-spacing: -.8px; }}  /* 100+ wins and losses squeeze a little, so they don't widen the column for everyone */
  /* history-year carets get 2px on each side; the {years[L]} change column stays tight (Shirin, 2026-12-02) */
  #tbl td.delta:not(.c-d{L}), #tbl th[data-k^="d"]:not([data-k="d{L}"]) {{ padding-left: 2px !important; padding-right: 2px !important; box-sizing: border-box; width: 14px; min-width: 14px; max-width: 14px; }}  /* 10px of room for the Δ title, so it never spills out of its column (Shirin, 2026-12-08) */
  #tbl td.delta:not(.c-d{L}) svg.caret {{ margin-left: -2px; margin-right: -2px; }}  /* the 14px caret box centers in that 10px, under its title */
  /* the letter slot after each rating only needs room for one narrow letter */
  td.num .lt {{ width: .75em; }}
  /* ...unless it also holds an appeal arrow: room for the arrow; the cell's own 2px padding is the gap before the change caret */
  #tbl td.num:not(.c-y{L}) .lt.la {{ width: auto; }}  /* history years only: the {years[L]} cell already fits its arrow */
  #tbl th.gap, #tbl td.gap {{ width: 6px !important; min-width: 6px !important; padding: 0 !important; }}
  #tbl th.pad, #tbl td.pad {{ width: 4px !important; min-width: 4px !important; padding: 0 !important; }}
  #tbl th.c-n, #tbl td.c-n {{ position: sticky; left: 0; z-index: 3; background: #FFFFFF; }}
  /* narrow bands: section titles wrap onto two lines instead of running into the next band */
  #tbl thead tr.gh th .gl {{ left: 0; right: 0; bottom: 6px; transform: none; line-height: 1.15; }}
  /* only a title too wide for its band wraps ("Win power" never does), inside the same 41px shade, bottom-aligned (Shirin, 2026-12-08) */
  #tbl thead tr.gh th .gl.wr {{ white-space: normal; box-sizing: border-box; padding: 0 6px; }}  /* a wrapped title keeps 6px from its band's edges */
  table.pin-copy thead tr.gh th {{ padding-bottom: 6px !important; }}
  table.pin-copy thead tr.gh th .gl.wr {{ display: block; width: auto; }}
  #tbl thead th {{ z-index: 5; }} #tbl thead th.c-n {{ z-index: 6; }}  /* titles stay above the frozen names */
  #tbl tbody tr:hover td.c-n {{ background: #F3EFE4; }}
  .tbl-wrap.xs #tbl td.c-n {{ box-shadow: 1px 0 0 #E4DFD2; }}
  /* the frozen Name title also covers the section-title row above it, so bands slide under it cleanly */
  #tbl thead tr.ch th.c-n {{ background: #FFFFFF !important; box-shadow: 0 -20px 0 #FFFFFF, 0 -41px 0 #FFFFFF; }}
  .tbl-wrap.xs #tbl thead tr.ch th.c-n {{ box-shadow: 0 -20px 0 #FFFFFF, 0 -41px 0 #FFFFFF, 1px 0 0 #E4DFD2; }}
  #tbl.stuck thead tr.ch th.c-n {{ background: var(--pinbg) !important; box-shadow: 0 -20px 0 var(--pinbg), 0 -41px 0 var(--pinbg); }}
}}
</style></head><body data-page="static">{header_html("", "players", states=states, state_name=state_name, section=_AREA_SECTION.get(code, "Intermountain"))}<main class="dir">
<div class="dir-top"><span class="pill on xp-vp" data-menu="1" role="button" tabindex="0" aria-haspopup="true">All players <svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="#FFFFFF" stroke-width="1.5" fill="none"/></svg><span class="menu" hidden><a class="on" href="{code.lower()}_directory.html"><span>All players</span></a><a href="explorer.html?st={code.lower()}#v=sg"><span>Singles</span></a><a href="explorer.html?st={code.lower()}#v=db"><span>Doubles</span></a></span></span><span class="tabs ptabs dir-tabs"><a class="xtb on" href="{code.lower()}_directory.html">All<span class="xtb-pl"> players</span></a><a class="xtb" href="explorer.html?st={code.lower()}#v=sg">Singles</a><a class="xtb" href="explorer.html?st={code.lower()}#v=db">Doubles</a></span><span class="count" id="count"></span></div>
{note}
<div class="controls pinrow">
  <span class="dpill"><select id="fgs" aria-label="Gender"><option value="">Gender</option><option value="M">Men</option><option value="F">Women</option></select>{_CHEV}</span>
  <span class="dpill"><select id="fr" aria-label="Rating"><option value="">Rating</option></select>{_CHEV}</span>
  <span class="dpill"><select id="fsp" aria-label="Special"><option value="">Special</option></select>{_CHEV}</span>
  <span class="qwrap"><svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#8E978B" stroke-width="2" fill="none"/><path d="M16.5 16.5L21 21" stroke="#8E978B" stroke-width="2"/></svg><input type="search" id="q" placeholder="Filter players" aria-label="Filter players"><button type="button" id="qx" class="qx" aria-label="Clear search" hidden>×</button></span>
  <span class="colwrap"><button class="colbtn" id="colbtn" type="button" aria-haspopup="true" aria-expanded="false">Columns ▾</button>
  <div class="colmenu" id="colmenu" hidden>{menu}<div class="reset" id="colreset">Reset</div></div></span>
</div>
<div class="dir-card">
<div class="tbl-wrap"><table id="tbl" class="pinhead">
<thead><tr class="gh" id="gh"></tr><tr class="ch">{"".join(heads)}</tr></thead><tbody id="tb"></tbody></table></div>
<script>
// Hide the columns that aren't chosen right away, before the page's data and main script arrive, so the first paint
// already shows the right titles and no column flashes (Shirin, 2026-12-08). The main script re-applies the same choice.
(function() {{
  var t = document.getElementById('tbl'), C = {json.dumps(ckeys)}, D = {json.dumps(default_on)}, L = {L}, on = null;
  if (window.matchMedia('(min-width: 761px)').matches) {{ D.s = 1; C.forEach(function(k) {{ if (k[0] === 'y' && +k.slice(1) < L) D[k] = 1; }}); }}
  try {{ on = JSON.parse(localStorage.getItem('{code.lower()}DirCols8')); }} catch (e) {{}}
  if (!on || typeof on !== 'object') on = D;
  C.forEach(function(k) {{ t.classList.toggle('h-' + k, !(k in on ? on[k] : D[k])); }});
  t.classList.toggle('show-s', !!on.s);
}})();
</script>
</div>
<div><button class="more" id="more" type="button" hidden>Show more</button></div>
</main>
<script>
// rows: [name, gender, shiq, link, [level per year], [letter per year], bump, wtn]; YEARS gives the year order.
var ROWS = {data};
{_area_js(code)}
var DIRMORE = {json.dumps(more)}, DIRTOTAL = {total}, DIRGOT = 0;
var YEARS = {json.dumps(years)};
// lefties (Shirin, 2026-12-09): no column, only a secret choice at the bottom of Special
var LEFTY = {json.dumps({x: 1 for x in _lefty_pages()})};
var IFROM = {i_from};
var TYPES = {types_json};
var COLS = {json.dumps(ckeys)};
var ORDER = {json.dumps([k for k, _ in cols])};
var SEC = {json.dumps(sec)};
var SECN = {json.dumps(SECS)};
var DEF = {json.dumps(default_on)}, PAIR = {json.dumps(_DIR_PAIR)};
var RYEARS = {json.dumps(ryears)}, recY = '';  // Record column: '' = all time, else one season
var PAGE = 300, shown = PAGE, sortK = 'n', sortDir = 1, view = [], on;
var sex = '';
var LAST = YEARS.length - 1;
// The latest column is the NTRP column: a player with no rating for the newest year shows their last official
// one (USTA lists it the same way, with its date); Δ still compares real year-end ratings (Shirin, 2026-12-10)
function bf(r, i) {{ if (i !== LAST || r[4][i] != null) return i; for (var j = i - 1; j >= 0; j--) if (r[4][j] != null) return j; return i; }}
function cur(r) {{ return r[4][bf(r, LAST)]; }}
// Stacked carets (like a fast-forward icon turned up/down): one per 0.5 level.
function caret(up, n) {{
  var shapes = n >= 2 ? '<polyline points="2.5,12.5 7,8.5 11.5,12.5"/><polyline points="2.5,7 7,3 11.5,7"/>'
                      : '<polyline points="2.5,10 7,6 11.5,10"/>';
  var label = (up ? 'Up ' : 'Down ') + (n >= 2 ? 'two levels' : 'one level');
  return '<svg class="caret ' + (up ? 'up' : 'down') + '" viewBox="0 0 14 15" width="14" height="15" role="img" aria-label="'
    + label + '"><title>' + label + '</title><g fill="none" stroke="currentColor" stroke-width="2.4" '
    + 'stroke-linecap="round" stroke-linejoin="round">' + shapes + '</g></svg>';
}}
// The change carets show the COMPUTER's move (Shirin, 2026-12-02): the value shows where the
// player ended up, the a↑/a↓ arrow how the player moved it. An appeal down means the computer
// had them 0.5 higher, an appeal up 0.5 lower, so undo it to get the computer's level.
function comp(r, i) {{
  var v = r[4][i], ap = r[9] && r[9][i];
  if (v == null) return null;
  return ap && ap[0] === '↓' ? v + 0.5 : ap && ap[0] === '↑' ? v - 0.5 : v;
}}
// computer change into year i, measured from last year's SHOWN level: a past appeal counts as the
// real rating from then on (Shirin, 2026-12-02)
function delta(r, i) {{ var a = r[4][i - 1], b = comp(r, i); return (a != null && b != null) ? Math.round((b - a) * 10) / 10 : 0; }}
// shown change from year i-1 to year i (the Δ sort still groups by this until Shirin's new rules)
function sdelta(r, i) {{ var a = r[4][i - 1], b = r[4][i]; return (a != null && b != null) ? Math.round((b - a) * 10) / 10 : 0; }}
// the shown level changed (with no computer change, only an appeal moved it)
function moved(r, i) {{ var a = r[4][i - 1], b = r[4][i]; return a != null && b != null && Math.round((b - a) * 10) !== 0; }}
// a computer hold that still changed the rating (the appeal moved it): a flat bar (Shirin's option A, 2026-12-03)
function holdMark() {{
  var label = 'Computer hold; the appeal moved the rating';
  return '<svg class="caret hold" viewBox="0 0 14 15" width="14" height="15" role="img" aria-label="' + label + '"><title>'
    + label + '</title><line x1="2.5" y1="7.5" x2="11.5" y2="7.5" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>';
}}
function fmt(l) {{ return l == null ? '' : l.toFixed(1); }}
function ntrp(l, t, cls, ap) {{
  if (l == null) return '';
  var tip = TYPES[t] || t;
  if (ap) tip += '. ' + ap[2];
  var s = '<span class="nv">' + fmt(l) + '</span>' + (t ? '<span class="lt' + (ap ? ' la' : '') + '">' + t
    + (ap ? '<span class="ap' + (ap[1] ? ' apc' : '') + '">' + ap[0] + '</span>' : '') + '</span>'
    : '<span class="lt"></span>');
  return '<span class="nw' + (cls ? ' ' + cls : '') + '">' + s + '</span>';
}}
// Record: r[10] = [wins, losses, mixed wins, mixed losses] per season in RYEARS (null: no lines); all time adds them up.
// recY: '' all time, a season, 'mx' all time mixed only, 'nx' all time without mixed (Shirin, 2026-12-11)
function rec(r) {{
  var a = r[10]; if (!a) return null;
  if (recY && recY !== 'mx' && recY !== 'nx') {{ var x = a[RYEARS.indexOf(+recY)]; return x && (x[0] || x[1]) ? [x[0], x[1]] : null; }}
  var w = 0, l = 0; a.forEach(function(x) {{ if (x) {{
    if (recY === 'mx') {{ w += x[2]; l += x[3]; }} else if (recY === 'nx') {{ w += x[0] - x[2]; l += x[1] - x[3]; }} else {{ w += x[0]; l += x[1]; }}
  }} }});
  return (w || l) ? [w, l] : null;
}}
// WTN columns: r[7] = [singles NTRP, WTN, confidence, doubles NTRP, WTN, confidence]
function wtnCell(r, o, k, f) {{
  var w = r[7];
  if (!w || w[o] == null) return '<td class="c-' + k + ' num ctr"></td>';
  return '<td class="c-' + k + ' num ctr">' + w[o].toFixed(2) + '</td>';
}}
function qg(r) {{ return r[1] === 'M' ? 'q-m' : 'q-w'; }}  // men blue, women pink
function ECH(c) {{
  var up = c === 'bu' || c === 'blu', dn = c === 'bd' || c === 'bld';
  if (!up && !dn) return '';
  return '<svg class="ech" width="10" height="8" viewBox="0 0 11 9" aria-hidden="true"><path d="' + (up ? 'M1.5 7l4-4 4 4' : 'M1.5 2l4 4 4-4') + '" stroke="currentColor" stroke-width="2.2" fill="none"/></svg>';
}}
function esc(s) {{ return String(s).replace(/[&<>"]/g, function(c) {{ return {{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]; }}); }}
function fillSelect(id, vals, label) {{
  var el = document.getElementById(id);
  vals.forEach(function(v) {{ var o = document.createElement('option'); o.value = v; o.textContent = label(v); el.appendChild(o); }});
}}
function uniq(f) {{ var s = {{}}; ROWS.forEach(function(r) {{ var v = f(r); if (v != null && v !== '') s[v] = 1; }}); return Object.keys(s).sort(); }}
// no level (stored as 0) is not a choice; those players show under All
function fillLevels() {{
  var el = document.getElementById('fr'), keep = el.value;
  while (el.options.length > 1) el.remove(1);
  fillSelect('fr', uniq(function(r) {{ return !cur(r) ? null : fmt(cur(r)); }}).sort(function(a, b) {{ return a - b; }}), function(v) {{ return v; }});
  el.value = keep;
}}
fillLevels();
// Special cases (Shirin, 2026-12-02): the current year-end column's rating letter, or its change
// caret (the computer's move, with \u2299 for a hold the appeal still moved). One list, two groups.
function spLetter(r, i) {{
  i = bf(r, i);
  var t = r[5][i];
  if (r[4][i] == null || !t) return null;
  return t;  // one A for every appeal (Shirin, 2026-12-02)
}}
// A↑ / A↓ pick appeals by direction; plain A is any appeal (Shirin, 2026-12-02)
function spMatch(r, i, x) {{
  var l = spLetter(r, i);
  if (x.length === 2 && x[0] === 'A') {{ var ap = r[9] && r[9][i]; return l === 'A' && !!ap && ap[0] === x[1]; }}
  return l === x;
}}
function spBump(r, i) {{
  if (!i || r[4][i] == null || r[4][i - 1] == null) return null;
  var d = delta(r, i), n = Math.round(Math.abs(d) / 0.5);
  return n ? String(d > 0 ? Math.min(n, 2) : -Math.min(n, 2)) : moved(r, i) ? '0' : null;
}}
// a choice matches when ANY year column in view shows it: letters in the rating columns, marks in
// the change columns; turning a year on or off in Columns re-filters (Shirin, 2026-12-02)
var spYs = [], spDs = [];
function spVis() {{
  spYs = []; spDs = [];
  YEARS.forEach(function(y, i) {{
    var ty = document.querySelector('#tbl th.c-y' + i), td = document.querySelector('#tbl th.c-d' + i);
    if (ty && getComputedStyle(ty).display !== 'none') spYs.push(i);
    if (td && getComputedStyle(td).display !== 'none') spDs.push(i);
  }});
}}
// Special is multi-select (Shirin, 2026-12-09): the value is the picks joined by commas. Picks in
// one group (NTRP letters, Bump marks) mean either one; groups narrow each other (SP_ALL)
var SP_ALL = true;
function spOf(r, v) {{
  var g = {{}};
  v.split(',').forEach(function(x) {{ if (x) (g[x[0]] = g[x[0]] || []).push(x); }});
  var ks = Object.keys(g), one = function(k) {{ return g[k].some(function(x) {{ return sp1(r, x); }}); }};
  return SP_ALL ? ks.every(one) : ks.some(one);
}}
function sp1(r, v) {{
  if (v === 'X:L') return !!LEFTY[r[3]];
  var x = v.slice(2);
  return v[0] === 'L' ? spYs.some(function(i) {{ return spMatch(r, i, x); }})
                      : spDs.some(function(i) {{ return spBump(r, i) === x; }});
}}
var fillSpecial, setSp;
(function() {{
  var el = document.getElementById('fsp'), have = {{}};
  // re-run once every chunk of rows is in
  fillSpecial = function() {{
  var keep = el.value; have = {{}};
  Array.prototype.forEach.call(el.querySelectorAll('optgroup'), function(g) {{ g.remove(); }});
  ROWS.forEach(function(r) {{ YEARS.forEach(function(y, i) {{ var l = spLetter(r, i), b = spBump(r, i); if (l) have['L:' + l] = 1; if (b != null) have['B:' + b] = 1; }}); }});
  // NTRP letters in a fixed order, all listed even when none have one this year (D is given during
  // the season, so a year-end list rarely has one); E and any others only when they appear
  var lord = ['D', 'M', 'A', 'A\u2191', 'A\u2193', 'C', 'S', 'T'];
  var extra = Object.keys(have).filter(function(k) {{ return k[0] === 'L' && lord.indexOf(k.slice(2)) < 0; }}).map(function(k) {{ return k.slice(2); }}).sort();
  // Bump marks as the table's own symbols; words only for screen readers. A native picker can't
  // draw the carets, so its text uses the nearest characters
  var BL = [['2', '\ufe3d', 'Double up'], ['1', '\ufe3f', 'Up'], ['0', '\u2299', 'Hold'], ['-1', '\ufe40', 'Down'], ['-2', '\ufe3e', 'Double down']];
  function grp(name, items) {{
    if (!items.length) return;
    var g = document.createElement('optgroup'); g.label = name;
    items.forEach(function(x) {{ var o = document.createElement('option'); o.value = x[0]; o.textContent = x[1]; if (x[2]) o.setAttribute('aria-label', x[2]); g.appendChild(o); }});
    el.appendChild(g);
  }}
  grp('NTRP', lord.concat(extra).filter(function(l) {{ return lord.indexOf(l) >= 0 || have['L:' + l]; }}).map(function(l) {{ return ['L:' + l, l]; }}));
  grp('Bump', BL.filter(function(b) {{ return have['B:' + b[0]]; }}).map(function(b) {{ return ['B:' + b[0], b[1], b[2]]; }}));
  Array.prototype.forEach.call(el.querySelectorAll('option[value="X:L"]'), function(o) {{ o.remove(); }});
  if (ROWS.some(function(r) {{ return LEFTY[r[3]]; }})) {{
    var lo = document.createElement('option'); lo.value = 'X:L'; lo.textContent = '\u2003'; lo.setAttribute('aria-label', 'Lefty'); el.appendChild(lo);
  }}
  setSp(keep);
  }};
  // the picks live in one extra option whose value lists them all; its text is what the pill shows
  // (the lefty hand is drawn over the em space the pill keeps for it)
  setSp = function(v) {{
    Array.prototype.forEach.call(el.querySelectorAll('option[data-multi]'), function(o) {{ o.remove(); }});
    var ps = String(v || '').split(',').filter(function(x) {{ return x && el.querySelector('option[value="' + x + '"]'); }});
    if (ps.length > 1) {{
      var o = document.createElement('option'); o.dataset.multi = '1'; o.hidden = true; o.value = ps.join(',');
      o.textContent = ps.map(function(x) {{ return x === 'X:L' ? '\u2003' : el.querySelector('option[value="' + x + '"]').textContent; }}).join(' ');
      el.appendChild(o);
    }}
    el.value = ps.join(',');
    if (el.fit) el.fit();
    if (typeof lfPill === 'function') lfPill();
  }};
  fillSpecial();
  // a select is as wide as its longest option; size this pill to what it shows instead
  el.fit = function() {{
    var cs = getComputedStyle(el), c = el.fitc || (el.fitc = document.createElement('canvas').getContext('2d'));
    c.font = cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
    var o = el.options[el.selectedIndex] || el.options[0];
    el.style.width = Math.ceil(c.measureText(o.textContent).width + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight) + 2) + 'px';
  }};
  el.fit();
  el.addEventListener('change', function() {{ el.fit(); }});
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function() {{ el.fit(); }});
}})();
// The empty choice reads "All" in the open list, and the pill's name when closed
// Gender works exactly like Rating: unfilled "Gender" until a choice is made, "All" resets it (Shirin, 2026-12-01)
(window.matchMedia('(pointer: fine)').matches ? [] : ['fgs', 'fr']).forEach(function(id) {{
  var el = document.getElementById(id), o = el.options[0], name = o.textContent;
  // hold the pill's width while the label reads All, so the row doesn't shift
  function open() {{ if (!el.value) el.style.width = el.getBoundingClientRect().width + 'px'; o.textContent = 'All'; }}
  function shut() {{ o.textContent = name; el.style.width = ''; if (el.fit) el.fit(); }}
  el.addEventListener('mousedown', open); el.addEventListener('focus', open);
  el.addEventListener('change', function() {{ shut(); el.blur(); }}); el.addEventListener('blur', shut);
  // a picker dismissed with nothing picked leaves the select focused on some phones: let go of it
  document.addEventListener('touchstart', function(e) {{ if (document.activeElement === el && e.target !== el) {{ el.blur(); shut(); }} }}, {{ passive: true }});
}});
// Mouse and trackpad: the pills open the site's own menu right under the pill instead of the
// browser's native list, which covers the pill on a Mac (Shirin, 2026-12-01), and on phones too.
// Special uses this menu on phones too: the native picker's rows are far too tall (Shirin, 2026-12-02)
Array.prototype.filter.call(document.querySelectorAll('.dpill select'), function(el) {{
  return true;  // Gender and Rating too: the phone's own picker covered the pill and ran too wide (Shirin, 2026-12-08)
}}).forEach(function(el) {{
  var wrap = el.parentNode, menu = document.createElement('span');
  menu.className = 'menu dmenu dsp'; menu.hidden = true; menu.setAttribute('role', 'listbox');
  // touch: keep the native picker from opening; a tap on the pill opens this menu instead
  if (!window.matchMedia('(pointer: fine)').matches) {{
    el.style.pointerEvents = 'none';
    wrap.addEventListener('click', function(e) {{ if (menu.contains(e.target)) return; e.stopPropagation(); if (menu.hidden) open(); else close(); }});
  }}
  wrap.appendChild(menu);
  // after a pick or a dismissal the pill reads its value (or its name when All) with no ring left;
  // only keyboard use hands focus back to the pill
  function close(focus) {{ menu.hidden = true; if (focus) el.focus(); else el.blur(); }}
  function open() {{
    document.querySelectorAll('.menu').forEach(function(m) {{ if (m !== menu) m.hidden = true; }});
    menu.innerHTML = Array.prototype.map.call(el.options, function(o, i) {{
      if (o.hidden) return '';
      var lab = o.value === '' && el.options.length > 1 ? 'All' : o.textContent;
      var picks = el.value.split(',');
      var on = el.id === 'fsp' ? (o.value ? picks.indexOf(o.value) >= 0 : !el.value) : el.selectedIndex === i, g = o.parentNode;
      var hd = g.tagName === 'OPTGROUP' && g.firstElementChild === o ? '<span class="mgh">' + esc(g.label) + '</span>' : '';
      var bv = /^B:(-?\\d)$/.exec(o.value), ic = bv ? (bv[1] === '0' ? holdMark() : caret(+bv[1] > 0, Math.abs(+bv[1]))) : '';
      var al = o.getAttribute('aria-label');
      if (o.value === 'X:L') {{ ic = '<img class="lefty" src="assets/lefty.png" alt="Lefty" width="12" height="17">'; al = 'Lefty'; hd = '<span class="lfgap"></span>'; }}
      return hd + '<button type="button" role="option" data-i="' + i + '"' + (al ? ' aria-label="' + esc(al) + '"' : '') + (on ? ' class="on" aria-selected="true"' : '') + '><span>' + (ic || esc(lab)) + '</span></button>';
    }}).join('');
    menu.hidden = false;
    if (window.TM && TM.fitMenu) TM.fitMenu(menu);
    (menu.querySelector('button.on') || menu.querySelector('button')).focus();
  }}
  el.addEventListener('mousedown', function(e) {{ e.preventDefault(); }});
  el.addEventListener('click', function(e) {{ e.stopPropagation(); if (menu.hidden) open(); else close(); }});
  el.addEventListener('keydown', function(e) {{
    if (e.key === 'Enter' || e.key === ' ' || e.key === 'ArrowDown' || e.key === 'ArrowUp') {{ e.preventDefault(); open(); }}
  }});
  menu.addEventListener('click', function(e) {{
    e.stopPropagation();
    var b = e.target.closest('button[data-i]'); if (!b) return;
    var ov = el.options[+b.dataset.i].value;
    if (el.id === 'fsp' && ov) {{  // Special: each pick toggles, and the menu stays open for more
      var ps = el.value ? el.value.split(',') : [], k = ps.indexOf(ov);
      if (k >= 0) ps.splice(k, 1); else ps.push(ov);
      var order = Array.prototype.map.call(el.options, function(o) {{ return o.value; }});
      ps.sort(function(a, c) {{ return order.indexOf(a) - order.indexOf(c); }});
      setSp(ps.join(',')); el.dispatchEvent(new Event('change', {{ bubbles: true }}));
      var fi = +b.dataset.i; open();
      var nb = menu.querySelector('button[data-i="' + fi + '"]'); if (nb) nb.focus();
      return;
    }}
    if (el.id === 'fsp') {{ setSp(''); el.dispatchEvent(new Event('change', {{ bubbles: true }})); close(e.detail === 0); return; }}
    if (el.selectedIndex !== +b.dataset.i) {{ el.selectedIndex = +b.dataset.i; el.dispatchEvent(new Event('change', {{ bubbles: true }})); }}
    close(e.detail === 0);  // Enter/Space on an item is a click with detail 0
  }});
  menu.addEventListener('keydown', function(e) {{
    var bs = Array.prototype.slice.call(menu.querySelectorAll('button')), i = bs.indexOf(document.activeElement);
    if (e.key === 'ArrowDown') {{ e.preventDefault(); bs[Math.min(bs.length - 1, i + 1)].focus(); }}
    else if (e.key === 'ArrowUp') {{ e.preventDefault(); bs[Math.max(0, i - 1)].focus(); }}
    else if (e.key === 'Escape') {{ e.preventDefault(); close(true); }}
    else if (e.key === 'Tab') close();
  }});
  document.addEventListener('click', function(e) {{ if (!menu.hidden && !wrap.contains(e.target)) close(); }});
  document.addEventListener('keydown', function(e) {{ if (e.key === 'Escape' && !menu.hidden) close(true); }});
}});
// Clicking anywhere on a row opens that player's page (Shirin, 2026-12-02). Cmd/Ctrl-click and
// middle-click open a new tab; selecting text doesn't navigate; rows without a page do nothing.
(function() {{
  var tb = document.getElementById('tb');
  function go(e, tab) {{
    if (e.target.closest('a, button, input, select, label')) return;
    if (window.getSelection && String(window.getSelection())) return;
    var tr = e.target.closest('tr'), a = tr && tr.querySelector('td.c-n a');
    if (!a) return;
    if (tab) window.open(a.href, '_blank', 'noopener'); else location.href = a.href;
  }}
  tb.addEventListener('click', function(e) {{ if (e.button === 0) go(e, e.metaKey || e.ctrlKey); }});
  tb.addEventListener('auxclick', function(e) {{ if (e.button === 1) go(e, true); }});
}})();
function val(r, k) {{
  if (k === 'n') return r[0];
  if (k === 's') return r[1];
  if (k === 'q') return r[2];
  if (k === 'mx') return r[11];
  if (k === 'qs') return r[12];
  if (k === 'b') return r[6] ? r[6][2] : null;
  if (k === 'e') return r[8] ? r[8][0] : null;
  if (k === 'r') {{ var w = rec(r); return w ? w[0] * 10000 - w[1] : null; }}  // most wins, then fewest losses (Shirin, 2026-12-07)
  if (k === 'rp') {{ var p = rec(r); return p ? p[0] / (p[0] + p[1]) + p[0] / 1e7 : null; }}  // win %, then most wins (Shirin, 2026-12-08)
  if (k === 'ws') return r[7] ? r[7][0] : null;
  if (k === 'wd') return r[7] ? r[7][3] : null;
  if (k[0] === 'y') {{
    // Level first, then the rating letter within a level: D > M > A↓ > C > A↑ > A > S (others after S)
    var i = bf(r, +k.slice(1)), v = r[4][i];
    // An appeal down ranks just above C, an appeal up just below C.
    var t = r[5][i], ap = r[9] && r[9][i];
    if (t === 'A' && ap && ap[0] !== '?') t = ap[0] === '↓' ? 'A↓' : 'A↑';
    return v == null ? null : v + (LETTER_RANK[t] || 0) / 100;
  }}
  return null;
}}
// Δ sort groups by the SYMBOL in the cell (Shirin, 2026-12-02): double up, up, hold bar with an appeal
// up, hold bar with an appeal down, down, double down, then everyone else (no symbol: no change or no
// new level), which always sorts last
var BLAST = 6;
function bgrp(r, i) {{
  if (r[4][i] == null || r[4][i - 1] == null) return BLAST;
  var d = delta(r, i), n = Math.round(Math.abs(d) / 0.5);
  if (n) return d > 0 ? (n >= 2 ? 0 : 1) : (n >= 2 ? 5 : 4);
  if (!moved(r, i)) return BLAST;
  var ap = r[9] && r[9][i];
  return ap && ap[0] === '↓' ? 3 : 2;
}}
var LETTER_RANK = {{ D: 5, M: 4, 'A↓': 3.5, C: 3, 'A↑': 2.5, A: 2, S: 1 }};
// a new sort keeps the previous column as its tiebreaker (Shirin, 2026-12-09)
var sortK2 = null, sortDir2 = 1;
function cmp(a, b) {{
  return cmpK(a, b, sortK, sortDir) || (sortK2 && sortK2 !== sortK ? cmpK(a, b, sortK2, sortDir2) : 0);
}}
function cmpK(a, b, sortK, sortDir) {{
  var x, y;
  if (sortK[0] === 'd') {{ var i = +sortK.slice(1);
    // Within a group: the new rating high to low by the rating column's own order (level, then letter:
    // D > M > A↓ > C > A↑ > A > S), then shIQ high to low. Tapping again flips the group order only;
    // everyone else stays last.
    var gx = bgrp(a, i), gy = bgrp(b, i);
    if (gx !== gy) {{ if (gx === BLAST || gy === BLAST) return gx - gy; return sortDir < 0 ? gx - gy : gy - gx; }}
    return ((val(b, 'y' + i) || 0) - (val(a, 'y' + i) || 0)) || ((b[2] || 0) - (a[2] || 0));
  }} else {{ x = val(a, sortK); y = val(b, sortK); }}
  if (x == null && y == null) return 0;
  if (x == null) return 1;
  if (y == null) return -1;
  if (typeof x === 'string') return sortDir * x.localeCompare(y);
  return sortDir * (x - y);
}}
function apply() {{
  var q = document.getElementById('q').value.trim().toLowerCase();
  var lv = document.getElementById('fr').value, sp = document.getElementById('fsp').value;
  if (sp) spVis();
  view = ROWS.filter(function(r) {{
    if (q && r[0].toLowerCase().indexOf(q) === -1) return false;
    if (sex && sex !== 'A' && r[1] !== sex) return false;
    if (lv && fmt(cur(r)) !== lv) return false;
    if (sp && !spOf(r, sp)) return false;
    return true;
  }});
  view.sort(cmp);
  shown = PAGE; render();
}}
function render() {{
  var out = [], spv = (document.getElementById('fsp') || {{}}).value || '', spLs = spv.split(',').filter(function(x) {{ return x[0] === 'L'; }}).map(function(x) {{ return x.slice(2); }});
  view.slice(0, shown).forEach(function(r) {{
    var full = esc(r[0]), sn = esc(shortName(r));
    // full name in our tooltip only when it's shortened (Shirin, 2026-12-02)
    var tip = sn !== full ? ' data-tip="' + full + '" aria-label="' + full + '"' : '';
    var nm = r[3] ? '<a href="' + r[3] + '"' + tip + '>' + sn + '</a>' : '<span class="nolink"' + tip + '>' + sn + '</span>';
    var h = '<tr><td class="c-s sex">' + (r[1] || '') + '</td><td class="c-n">' + nm + '</td>';
    ORDER.forEach(function(k) {{
      if (k === 's') return;
      if (k[0] === 'g') {{ h += '<td class="c-' + k + ' gap"></td>'; return; }}
      if (k[0] === 'p') {{ h += '<td class="c-' + k + ' pad ' + (k.slice(-1) === 'a' ? 'pa' : 'pb') + '"></td>'; return; }}
      var i = +k.slice(1);
      if (k[0] === 'd') {{
        // one caret per 0.5 level moved
        var d = delta(r, i), n = Math.round(Math.abs(d) / 0.5);
        h += '<td class="c-d' + i + ' delta">' + (n ? caret(d > 0, n) : moved(r, i) ? holdMark() : '') + '</td>';
      }} else if (k[0] === 'y') {{
        // only the latest rating is colored by its change, and only when its Δ column is showing
        var dd = i ? delta(r, i) : 0;
        var cls = (i === LAST && i && on['d' + i]) ? (dd > 0 ? 'mv-up' : dd < 0 ? 'mv-down' : '') : '';
        // an NTRP letter picked in Special marks every rating with that letter, like the player page's search hits (Shirin, 2026-12-02)
        var bi = bf(r, i), cell = ntrp(r[4][bi], r[5][bi], bi === i ? cls : '', r[9] && r[9][bi]);
        if (spLs.length && spLs.some(function(l) {{ return spMatch(r, i, l); }})) cell = '<mark class="hit">' + cell + '</mark>';
        h += '<td class="c-y' + i + ' num">' + cell + '</td>';
      }} else if (k === 'q') {{
        h += '<td class="c-q num">' + (r[2] == null ? '' : '<span class="mq ' + qg(r) + '">' + r[2].toFixed(2) + '</span>') + '</td>';
      }} else if (k === 'qs') {{
        h += '<td class="c-qs num">' + (r[12] == null ? '' : '<span class="mq rs ' + qg(r) + '">' + r[12].toFixed(2) + '</span>') + '</td>';
      }} else if (k === 'mx') {{
        h += '<td class="c-mx num">' + (r[11] == null ? '' : r[11].toFixed(2)) + '</td>';
      }} else if (k === 'r') {{ var w = rec(r);
        h += '<td class="c-r num">' + (!w ? '' : w[0] > 99 && w[1] > 99 ? '<span class="lr">' + w[0] + '–' + w[1] + '</span>' : w[0] + '–' + w[1]) + '</td>';
      }} else if (k === 'rp') {{ var wp = rec(r);
        h += '<td class="c-rp num">' + (wp ? Math.round(100 * wp[0] / (wp[0] + wp[1])) + '%' : '') + '</td>';
      }} else if (k === 'ws') {{ h += wtnCell(r, 0, 'ws', 'singles');
      }} else if (k === 'wd') {{ h += wtnCell(r, 3, 'wd', 'doubles');
      }} else if (k === 'b') {{
        var b = r[6];
        h += '<td class="c-b bump">'
          + (b && b[0] ? '<span class="' + b[1] + '">' + b[0] + '</span>' : '') + '</td>';
      }} else if (k === 'e') {{
        var e = r[8], b2 = r[6];
        h += '<td class="c-e num">'
          + (e ? '<span class="' + e[1] + '">' + ECH(e[1]) + e[0].toFixed(2) + '</span>' : '') + '</td>';
      }}
    }});
    h += '</tr>';
    out.push(h);
  }});
  document.getElementById('tb').innerHTML = out.join('');
  Array.prototype.forEach.call(document.querySelectorAll('#tb td.c-n a'), function(x) {{ x.closest('tr').classList.add('rowlink'); }});
  // names cut by the cell's ellipsis get the full-name tooltip too
  Array.prototype.forEach.call(document.querySelectorAll('#tb td.c-n'), function(td) {{
    var el = td.firstChild;
    if (!el) return;
    if (!el.hasAttribute('data-tip') && td.scrollWidth > td.clientWidth + 1) {{
      el.setAttribute('data-tip', el.textContent); el.setAttribute('aria-label', el.textContent);
    }}
  }});
  Array.prototype.forEach.call(document.querySelectorAll('#tb td.c-n a'), function(x) {{ x.closest('tr').classList.add('rowlink'); }});
  document.getElementById('count').textContent = view.length === ROWS.length
    ? ROWS.length.toLocaleString() + ' in ' + PLACE
    : view.length.toLocaleString() + ' of ' + ROWS.length.toLocaleString() + ' in ' + PLACE;
  document.getElementById('more').hidden = shown >= view.length;
  centerCarets();
}}
// Each Δ caret sits midway between where the number on its left ends (letters
// ignored) and where the number on its right starts. Year cells are right-aligned
// and often wider than their values, so centering in the Δ cell alone looks lopsided.
// Right edge of the visible text in a rating cell: the number, plus the letter
// and appeal arrow if there are any (the letter slot itself is fixed-width)
function inkRight(nw) {{
  var nv = nw.querySelector('.nv'), lt = nw.querySelector('.lt'), r = nv.getBoundingClientRect().right;
  if (!nv.getBoundingClientRect().width) return 0;
  if (lt && lt.textContent.trim()) {{
    var rg = document.createRange(); rg.selectNodeContents(lt);
    r = Math.max(r, rg.getBoundingClientRect().right);
  }}
  return r;
}}
function centerCarets(again) {{
  // Even gaps (Shirin): center each Δ column's carets between the visible old rating (number +
  // letter) and the new number, using the column's median so carets still line up row to row.
  var moves = [], per = {{}}, need = {{}};
  // room added below for appeal arrows is worked out afresh for each view
  var grow = document.getElementById('dgrow');
  if (!grow) {{ grow = document.createElement('style'); grow.id = 'dgrow'; document.head.appendChild(grow); }}
  if (again !== true) {{
    grow.textContent = '';
    // start each view from scratch: offsets left over from another column choice put carets and Δ titles
    // under the wrong column (Shirin, 2026-12-08: only the Δ columns picked)
    document.querySelectorAll('#tb td.delta svg').forEach(function(svg) {{ svg.style.left = ''; }});
    document.querySelectorAll('#tbl th.delta').forEach(function(th) {{ th.style.removeProperty('--dx'); }});
    document.querySelectorAll('#tbl th.yr').forEach(function(th) {{ th.style.removeProperty('--cx'); }});
  }}
  document.querySelectorAll('#tb td.delta svg').forEach(function(svg) {{
    var td = svg.parentNode, a = td.previousElementSibling, b = td.nextElementSibling;
    var an = a && a.querySelector('.nw'), bn = b && b.querySelector('.nv');
    if (!an || !td.offsetParent) return;
    var ar = inkRight(an), sr = svg.getBoundingClientRect(), cur = parseFloat(svg.style.left) || 0;
    if (!ar) return;
    // nothing to center against (the newest year): only clear an appeal arrow, by 2px
    if (!bn || !bn.getBoundingClientRect().width) {{
      if (!an.querySelector('.ap')) return;
      var p = Math.max(0, ar + 0.7 - (sr.left - cur)), k0 = td.className.split(' ')[0];
      svg.style.left = p.toFixed(1) + 'px';
      // and widen the column by the slide, so the caret still ends where the others do
      if (p > 0.05) need[k0] = Math.max(need[k0] || 0, p);
      return;
    }}
    var br = bn.getBoundingClientRect(), k = td.className.split(' ')[0];
    (per[k] = per[k] || []).push(cur + (ar + br.left) / 2 - (sr.left + sr.right) / 2);
    moves.push([svg, k, ar - (sr.left - cur), br.left - (sr.left - cur), sr.width]);
  }});
  var med = {{}};
  Object.keys(per).forEach(function(k) {{ var v = per[k].sort(function(x, y) {{ return x - y; }}); med[k] = v[v.length >> 1]; }});
  // ...but never closer than 2px to an appeal arrow on its left: the caret's ink starts 1.3px
  // into its box, so slide just that row's caret right (Shirin, 2026-12-02)
  moves = moves.map(function(m) {{
    var x = Math.max(med[m[1]], m[2] + 2 - 1.3), gap = m[3] - (x + m[4] - 1.3);
    if (gap < 2) need[m[1]] = Math.max(need[m[1]] || 0, 2 - gap);  // and 2px before the next number
    return [m[0], x];
  }});
  // Center each year title over what its cells actually show (number + letter),
  // not over the cell, whose reserved letter slot is often empty
  document.querySelectorAll('#tbl th.yr').forEach(function(th) {{
    if (!th.offsetParent) return;
    var cs = [];
    document.querySelectorAll('#tb td.c-' + th.dataset.k + ' .nw').forEach(function(nw) {{
      var l = nw.querySelector('.nv').getBoundingClientRect().left, r = inkRight(nw);
      if (r) cs.push((l + r) / 2);
    }});
    if (!cs.length) return;
    cs.sort(function(x, y) {{ return x - y; }});
    var hl = th.querySelector('.hl') || th, hr = hl.getBoundingClientRect();
    var cur = parseFloat(th.style.getPropertyValue('--cx')) || 0;
    th.style.setProperty('--cx', (cur + cs[cs.length >> 1] - (hr.left + hr.right) / 2).toFixed(1) + 'px');
  }});
  moves.forEach(function(m) {{ m[0].style.left = m[1].toFixed(1) + 'px'; }});
  // Move each Δ header's triangle to the same spot, so carets sit under it
  var sum = {{}};
  moves.forEach(function(m) {{ var k = m[0].parentNode.className.split(' ')[0];
    (sum[k] = sum[k] || []).push(m[1]); }});
  document.querySelectorAll('#tbl th.delta').forEach(function(th) {{
    var v = sum['c-' + th.dataset.k];
    if (!v) return;
    v.sort(function(a, b) {{ return a - b; }});
    th.style.setProperty('--dx', v[v.length >> 1].toFixed(1) + 'px');
  }});
  // a slid caret that now crowds the next number widens its change column just enough, once
  if (again !== true) {{
    var css = '';
    Object.keys(need).forEach(function(k) {{
      var td = document.querySelector('#tb td.' + k);
      if (!td || need[k] < 0.05) return;
      var w = (td.getBoundingClientRect().width + need[k]).toFixed(1) + 'px';
      css += '#tbl td.' + k + ', #tbl th[data-k="' + k.slice(2) + '"] {{ box-sizing: border-box !important; width: ' + w + ' !important; min-width: ' + w + ' !important; max-width: ' + w + ' !important; }}\\n';
    }});
    if (css) {{ grow.textContent = css; return centerCarets(true); }}
  }}
  groupHead();
}}
// Section labels over their visible columns, and a 14px spacer before each section that
// has a column showing (Shirin's option B, 2026-12-01). A label hides with all its columns.
function groupHead() {{
  var tbl = document.getElementById('tbl'), gh = document.getElementById('gh');
  function vis(k) {{ var th = tbl.querySelector('tr.ch th.c-' + k); return th && getComputedStyle(th).display !== 'none'; }}
  ['1', '2', '3'].forEach(function(n) {{
    var i = ORDER.indexOf('g' + n), any = false;
    for (var j = i + 1; j < ORDER.length && ORDER[j][0] !== 'g'; j++) if (ORDER[j][0] !== 'p' && vis(ORDER[j])) any = true;
    ['g', 'p', 'p'].forEach(function(x, m) {{ tbl.classList.toggle('h-' + x + n + (m ? 'ab'[m - 1] : ''), !any); }});
    tbl.querySelectorAll('tr.ch th.c-p' + n + 'a, tr.ch th.c-p' + n + 'b').forEach(function(th) {{ th.style.minWidth = th.style.width = ''; }});
  }});
  var runs = [], prev = null;
  ['s', 'n'].concat(ORDER.filter(function(k) {{ return k !== 's'; }})).forEach(function(k) {{
    if (!vis(k)) return;
    var s = SEC[k] || '';
    if (prev && prev.s === s) prev.n++; else runs.push(prev = {{ s: s, n: 1 }});
  }});
  // "Win power" carries the one explanation card for shIQ and WTN; their titles only sort (Shirin, 2026-12-04)
  var WTIP = '<span style="display:flex;flex-direction:column;gap:1px"><b>sh<span class="iq">I</span>Q</b><span>Our rating from every league match, on the NTRP scale.</span></span><span style="display:flex;flex-direction:column;gap:1px;margin-top:4px"><b>WTN</b><span>World Tennis Number from the International Tennis Federation, on a scale of 40 (new player) to 1 (pro), mapped to the NTRP scale.</span></span>';
  gh.innerHTML = runs.map(function(r) {{
    var lb = SECN[r.s];
    if (lb && r.s === 'w') lb = '<span class="tt" tabindex="0" role="button"><span class="tq">' + lb + '</span><span class="ttb" hidden>' + WTIP + '</span></span>';
    return '<th colspan="' + r.n + '"' + (lb ? ' class="lb" data-s="' + r.s + '"><span class="gl">' + lb + '</span>' : '>') + '</th>';
  }}).join('');
  // a band is never narrower than its label + 10px each side (phones: 6px): widen its end pads evenly.
  // Phones: "Win power" always stays on one line; another title wraps only if it can't fit its band on one
  // line, and its band is never narrower than its longest word (Shirin, 2026-12-08)
  var phone = window.matchMedia('(max-width: 760px)').matches;
  gh.querySelectorAll('th.lb').forEach(function(th) {{
    var g = th.querySelector('.gl'), tw = th.getBoundingClientRect().width, need;
    if (phone) {{
      var rg = document.createRange(); rg.selectNodeContents(g.querySelector('.tq') || g);
      var want = rg.getBoundingClientRect().width + 12;
      if (want > tw && th.getAttribute('data-s') !== 'w') {{
        g.classList.add('wr');
        want = Math.max.apply(null, Array.prototype.map.call(rg.getClientRects(), function(r) {{ return r.width; }})) + 12;
      }}
      need = want - tw;
    }} else need = g.getBoundingClientRect().width + 20 - tw;
    if (need <= 0) return;
    var n = {{ h: '1', w: '2', b: '3' }}[th.getAttribute('data-s')];
    tbl.querySelectorAll('tr.ch th.c-p' + n + 'a, tr.ch th.c-p' + n + 'b').forEach(function(p) {{
      var w = (p.getBoundingClientRect().width + need / 2).toFixed(1) + 'px';
      p.style.setProperty('min-width', w, 'important'); p.style.setProperty('width', w, 'important'); }});
  }});
  tbl.style.setProperty('--gh', gh.getBoundingClientRect().height + 'px');
}}
window.addEventListener('resize', centerCarets);
// Columns menu: choice saved per browser (key bumped when the defaults change)
(function() {{
  // Sex shows by default on desktop, hidden by default on phone (Shirin, 2026-12-01)
  if (window.matchMedia('(min-width: 761px)').matches) {{ DEF.s = 1; COLS.forEach(function(k) {{ if (k[0] === 'y' && +k.slice(1) < LAST) DEF[k] = 1; }}); }}
  var KEY = '{code.lower()}DirCols8', tbl = document.getElementById('tbl'), btn = document.getElementById('colbtn'),
      menu = document.getElementById('colmenu');
  try {{ on = JSON.parse(localStorage.getItem(KEY)); }} catch (e) {{ on = null; }}
  if (!on || typeof on !== 'object') on = Object.assign({{}}, DEF);
  COLS.forEach(function(k) {{ if (!(k in on)) on[k] = DEF[k]; }});  // columns added since the choice was saved
  // a Home link that sorts by a column shows that column (?sort=b, q, or d<year>)
  (function() {{ var us = new URLSearchParams(location.search.slice(1) + '&' + location.hash.slice(1)).get('sort') || '', m = /^d(\\d{{4}})$/.exec(us);
    if (m) {{ var th = Array.prototype.find.call(document.querySelectorAll('th.delta'), function(t) {{ return (t.getAttribute('aria-label') || '').slice(-4) === m[1]; }});
      us = th ? th.getAttribute('data-k') : ''; }}
    if (us && COLS.indexOf(us) >= 0) {{ on[us] = 1; if (PAIR[us]) on[PAIR[us]] = 1; }} }})();
  window.applyCols = function() {{
    COLS.forEach(function(k) {{ tbl.classList.toggle('h-' + k, !on[k]); }});
    tbl.classList.toggle('show-s', !!on.s);
    menu.querySelectorAll('input').forEach(function(i) {{ i.checked = i.dataset.c.split(',').every(function(c) {{ return !!on[c]; }}); }});
    ends();
  }};
  // first / last column actually showing (desktop shows them all), for the
  // rounded ends of washed rows
  function ends() {{
    // band pads count, so a band's rounded edge never notches the hover strip
    var ALL = ['s', 'n'].concat(ORDER.filter(function(k) {{ return k !== 's' && k !== 'n'; }}));
    ALL.forEach(function(k) {{ tbl.classList.remove('fc-' + k, 'lc-' + k); }});
    var vis = ALL.filter(function(k) {{ var th = tbl.querySelector('th.c-' + k);
      return th && getComputedStyle(th).display !== 'none'; }});
    if (vis.length) tbl.classList.add('fc-' + vis[0], 'lc-' + vis[vis.length - 1]);
    groupHead();
  }}
  window.addEventListener('resize', ends);
  function save() {{ try {{ localStorage.setItem(KEY, JSON.stringify(on)); }} catch (e) {{}} }}
  function setOpen(v) {{ menu.hidden = !v; btn.setAttribute('aria-expanded', v); if (v && window.TM && TM.fitMenu) TM.fitMenu(menu);
    // a long menu scrolls inside itself instead of running off the screen; scrolling it never moves the page (Shirin, 2026-12-08)
    if (v) menu.style.maxHeight = Math.max(220, window.innerHeight - menu.getBoundingClientRect().top - 12) + 'px'; }}
  btn.onclick = function(e) {{ e.stopPropagation(); setOpen(menu.hidden); openY = window.scrollY; }};
  // closes when the page scrolls, like every other dropdown; the pinned titles would cover it (Shirin, 2026-12-08)
  var openY = 0;
  window.addEventListener('scroll', function() {{ if (!menu.hidden && Math.abs(window.scrollY - openY) > 24) setOpen(false); }}, {{ passive: true }});
  menu.addEventListener('change', function(e) {{ var c = e.target.dataset.c; if (!c) return;
    c.split(',').forEach(function(x) {{ on[x] = e.target.checked ? 1 : 0; }}); if (c === 's') on._s = 1; applyCols(); save(); if (document.getElementById('fsp').value) apply(); else render(); if (lockW) fitWidths(); }});
  document.getElementById('colreset').onclick = function() {{ on = Object.assign({{}}, DEF); applyCols(); if (document.getElementById('fsp').value) apply(); else render(); if (lockW) fitWidths();
    try {{ localStorage.removeItem(KEY); }} catch (e) {{}} }};
  document.addEventListener('click', function(e) {{ if (!menu.hidden && !menu.contains(e.target) && e.target !== btn) setOpen(false); }});
  applyCols();
}})();
document.getElementById('more').onclick = function() {{ shown += PAGE * 3; render(); }};
document.getElementById('q').addEventListener('input', apply);
(function() {{
  var q = document.getElementById('q'), x = document.getElementById('qx');
  function sync() {{ x.hidden = !q.value; }}
  q.addEventListener('input', sync);
  x.onclick = function() {{ q.value = ''; sync(); apply(); if (window.saveView) saveView(); q.blur(); }};
  window.syncQx = sync;
}})();
document.getElementById('fr').addEventListener('change', apply);
document.getElementById('fsp').addEventListener('change', apply);
function pillOn() {{ ['fgs', 'fr', 'fsp'].forEach(function(id) {{ var el = document.getElementById(id); el.classList.toggle('on', !!el.value); }}); }}
// Gender only filters the rows; the Sex column is its own Columns toggle, hidden by default (Shirin, 2026-12-01)
document.getElementById('fgs').addEventListener('change', function() {{ sex = this.value; this.blur(); pillOn(); apply(); if (window.saveView) saveView(); }});
document.getElementById('fr').addEventListener('change', pillOn);
document.getElementById('fsp').addEventListener('change', pillOn);
function lfPill() {{ var f = document.getElementById('fsp'), ps = f.value.split(','); f.parentNode.classList.toggle('lf', ps.indexOf('X:L') >= 0); f.parentNode.classList.toggle('lfo', f.value === 'X:L'); }}
document.getElementById('fsp').addEventListener('change', lfPill);
document.querySelectorAll('th[data-k]').forEach(function(th) {{
  th.onclick = function(e) {{
    if (e && e.target.closest && e.target.closest('.rsw')) return;  // the Record title's season picker
    var k = th.dataset.k;
    if (e && e.target.closest && e.target.closest('.qt')) {{ k = PAIR[k]; th = document.querySelector('th[data-k="' + k + '"]'); }}  // the shared title sorts by D
    if (sortK === k) sortDir = -sortDir; else {{ sortK2 = sortK; sortDir2 = sortDir; sortK = k; sortDir = (k[0] === 'd' || k === 'q' || k === 'mx' || k === 'qs' || k === 'b' || k === 'e' || k[0] === 'w' || k[0] === 'r') ? -1 : 1; }}
    document.querySelectorAll('th').forEach(function(x) {{ x.classList.remove('sorted', 'desc'); }});
    th.classList.add('sorted'); if (sortDir < 0) th.classList.add('desc');
    apply();
  }};
}});
// Record title: tap "All time" (or the season shown) for a menu of All time + each season with data in this
// state; "Record" under it sorts as usual. The pick is remembered per browser.
(function() {{
  var RKEY = '{code.lower()}DirRecY', menu = document.createElement('span');
  menu.className = 'menu dmenu dsp rmenu'; menu.id = 'rmenu'; menu.hidden = true; menu.setAttribute('role', 'listbox');
  // was it open when the tap began? the site's close-other-menus click can hide it before ours runs, so a second tap would reopen it
  var openAtDown = false;
  document.addEventListener('pointerdown', function(e) {{ if (e.target.closest && e.target.closest('#rsw')) openAtDown = !menu.hidden; }}, true);
  document.body.appendChild(menu);
  try {{ var sv = localStorage.getItem(RKEY); if (sv && (RYEARS.indexOf(+sv) >= 0 || sv === 'mx' || sv === 'nx')) recY = sv; }} catch (e) {{}}
  var RLAB = {{ '': 'All time', mx: 'Mixed only', nx: 'No mixed' }};
  function label() {{ var l = document.getElementById('rlab'); if (l) l.textContent = RLAB[recY] || recY; }}
  label();
  function close() {{ menu.hidden = true; }}
  function open(btn) {{
    document.querySelectorAll('.menu').forEach(function(m) {{ if (m !== menu) m.hidden = true; }});
    menu.innerHTML = ['', 'mx', 'nx'].concat(RYEARS.slice().reverse().map(String)).map(function(y) {{
      var on = y === recY;
      return '<button type="button" role="option" data-y="' + y + '"' + (on ? ' class="on" aria-selected="true"' : '') + '><span>' + (RLAB[y] || y) + '</span></button>';
    }}).join('');
    menu.hidden = false;
    var b = btn.getBoundingClientRect();
    menu.style.position = 'fixed'; menu.style.top = (b.bottom + 6) + 'px';
    menu.style.left = Math.max(8, Math.min(b.left, window.innerWidth - menu.offsetWidth - 8)) + 'px';
    (menu.querySelector('button.on') || menu.querySelector('button')).focus({{ preventScroll: true }});
  }}
  document.addEventListener('click', function(e) {{
    var btn = e.target.closest && e.target.closest('#rsw');
    if (btn) {{ e.stopPropagation(); var was = openAtDown || !menu.hidden; openAtDown = false; setTimeout(function() {{ if (was) close(); else open(btn); }}, 0); return; }}  // after the site's close-other-menus click
    var b = e.target.closest && e.target.closest('.rmenu button[data-y]');
    if (b) {{
      recY = b.dataset.y; label(); close();
      try {{ localStorage.setItem(RKEY, recY); }} catch (x) {{}}
      e.stopPropagation();
      if (sortK === 'r' || sortK === 'rp') apply(); else render();
    }}
  }}, true);  // capture: ahead of the site's close-every-menu click (and the title's sort); site.js also closes it on scroll
  document.addEventListener('keydown', function(e) {{ if (e.key === 'Escape' && !menu.hidden) close(); }});
}})();
// Lock column widths: measure every column over ALL rows once (all columns on;
// the sort arrow is drawn outside the layout), then pin those as min-widths so sorting,
// filtering or paging never moves the columns. On a narrow screen the Name
// column is capped to the space left over, and long names get an ellipsis.
var lockW = null;
function fitWidths() {{
  var tbl = document.getElementById('tbl'), ths = tbl.querySelectorAll('th[data-k]');
  if (!lockW) {{
    var keepOn = on, keepCls = tbl.className;
    on = {{}}; COLS.forEach(function(k) {{ on[k] = 1; }});
    tbl.className = 'show-s';
    // a big state measures an even sample of rows: the columns hold fixed-format numbers
    var step = Math.ceil(ROWS.length / 3000);
    view = step > 1 ? ROWS.filter(function(r, i) {{ return i % step === 0; }}) : ROWS.slice(); shown = view.length; render();
    lockW = {{}};
    ths.forEach(function(th) {{ lockW[th.dataset.k] = Math.ceil(th.getBoundingClientRect().width); }});
    ['q', 'wd'].forEach(function(k) {{ tbl.querySelector('th.c-' + PAIR[k]).style.setProperty('--dw', lockW[k] + 'px'); }});  // the shared title centers over D and S
    on = keepOn; tbl.className = keepCls; shown = PAGE;
  }}
  var others = 0;
  ths.forEach(function(th) {{
    th.style.boxSizing = 'border-box';
    if (th.dataset.k !== 'n') {{ th.style.minWidth = lockW[th.dataset.k] + 'px'; if (th.offsetParent) others += lockW[th.dataset.k]; }}
  }});
  var room = tbl.parentNode.clientWidth - others;
  var thn = tbl.querySelector('th[data-k="n"]'), cs = getComputedStyle(thn);
  var pad = parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight);
  // Name column fits the 98th-percentile name, not the longest (Shirin, 2026-12-01);
  // longer names are shortened by shortName() to fit
  var nw = Math.max(110, Math.min(ncap() + pad, room));
  thn.style.minWidth = thn.style.width = thn.style.maxWidth = nw + 'px';
  // then true it up against the real layout (gap/pad columns and the phone's own font metrics aren't in the
  // estimate): any room left in the card goes to names, up to the longest; an overflow takes it back
  // (Shirin, 2026-12-08: Witherspoon cut off with space to spare)
  var diff = Math.floor(tbl.parentNode.clientWidth - tbl.offsetWidth);
  if (diff) {{ nw = Math.max(110, Math.min(nmax() + pad, nw + diff)); thn.style.minWidth = thn.style.width = thn.style.maxWidth = nw + 'px'; }}
  document.getElementById('nmcap').textContent =
    '#tbl td.c-n {{ max-width: ' + nw + 'px; overflow: hidden; text-overflow: ellipsis; }}';
  var fit = Math.floor(nw - pad) - 3;  // a little slack: the canvas measure can run narrower than the page's text
  if (fit !== NFIT) {{ NFIT = fit; render(); }}
  centerCarets();
  if (window.TM && TM.fitPins) TM.fitPins();
}}
// Name widths, measured in the table's own font
var NCTX = null, NFIT = 1e9, NCAP = null;
function nameW(s) {{
  if (!NCTX) {{
    NCTX = document.createElement('canvas').getContext('2d');
    var td = document.querySelector('#tb td.c-n') || document.getElementById('tbl'), cs = getComputedStyle(td);
    NCTX.font = cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
  }}
  return NCTX.measureText(s).width;
}}
// the longest name: the Name column never needs more (a narrow screen measures the column itself squeezed)
var NMAX = null;
function nmax() {{ if (NMAX == null) NMAX = Math.ceil(Math.max.apply(null, ROWS.map(function(r) {{ return nameW(r[0]); }}).concat([0]))); return NMAX; }}
function ncap() {{
  if (NCAP == null) {{
    var w = ROWS.map(function(r) {{ return nameW(r[0]); }}).sort(function(a, b) {{ return a - b; }});
    NCAP = Math.ceil(w[Math.floor(w.length * 0.98)] || 0);
  }}
  return NCAP;
}}
// Names wider than the column: initial the middle names, then the first name too;
// past that the cell's ellipsis takes over. Never wraps; a shortened name shows the full one in our tooltip.
function shortName(r) {{
  var s = r[0];
  if (r._fit === NFIT) return r._sn;
  r._fit = NFIT; r._sn = s;
  if (nameW(s) <= NFIT) return s;
  var p = s.split(/\\s+/);
  // a generational suffix isn't the surname: "Mercedes Renteria IV" -> M. Renteria (Shirin, 2026-12-04)
  while (p.length > 2 && /^(jr|sr|ii|iii|iv|v|vi)\\.?$/i.test(p[p.length - 1])) p.pop();
  if (p.length < 2) return s;
  // surname = last word plus any lowercase particles before it ("van der Enden")
  var k = p.length - 1;
  while (k > 1 && /^(van|von|der|den|de|del|della|di|da|dos|du|la|le|st\\.?)$/i.test(p[k - 1])) k--;
  var last = p.slice(k).join(' '), mid = p.slice(1, k);
  if (mid.length) {{
    var m = [p[0]].concat(mid.map(function(x) {{ return x[0] + '.'; }}), [last]).join(' ');
    if (nameW(m) <= NFIT) return (r._sn = m);
    m = p[0] + ' ' + last;
    if (nameW(m) <= NFIT) return (r._sn = m);
  }}
  return (r._sn = p[0][0] + '. ' + last);
}}
if (document.fonts && document.fonts.ready) document.fonts.ready.then(function() {{ NCTX = null; NCAP = null; NMAX = null; NFIT = -1; ROWS.forEach(function(r) {{ r._fit = null; }}); fitWidths(); }});
document.querySelectorAll('#tbl th[data-k]').forEach(function(th) {{ th.innerHTML = '<span class="hl">' + th.innerHTML + '</span>';
 }});
// the All time picker hangs from the W–L title's top right corner, outside the part that slides over for the sort arrow,
// so sorting never moves it (Shirin, 2026-12-08)
(function() {{ var rs = document.getElementById('rsw'); if (rs && rs.parentNode.classList.contains('hl')) rs.parentNode.parentNode.insertBefore(rs, rs.parentNode);
  // and the shIQ and WTN titles, so they stay centered over D and S
  document.querySelectorAll('#tbl .hl > .qt').forEach(function(q) {{ q.parentNode.parentNode.insertBefore(q, q.parentNode); }}); }})();
var nmcap = document.createElement('style'); nmcap.id = 'nmcap'; document.head.appendChild(nmcap);
fitWidths();
window.addEventListener('resize', fitWidths);
// Remember the view (search, filters, sort, rows shown, scroll) for this tab, so
// coming back from a player page puts you exactly where you were.
var VKEY = '{code.lower()}DirView';
function saveView() {{
  try {{ sessionStorage.setItem(VKEY, JSON.stringify({{ k: sortK, d: sortDir, k2: sortK2, d2: sortDir2, sex: sex,
    q: document.getElementById('q').value, fr: document.getElementById('fr').value, sp: document.getElementById('fsp').value,
    shown: shown, y: window.scrollY }})); }} catch (e) {{}}
}}
(function() {{
  var v = null;
  try {{ v = JSON.parse(sessionStorage.getItem(VKEY)); }} catch (e) {{}}
  // Links from Home: sort=d2027 (change into 2027), q (shIQ), b (EoY Bump); dir=asc|desc; sex=F|M.
  // Read from the hash too (#sort=...), since the staging viewer drops query strings.
  var U = new URLSearchParams(location.search.slice(1) + '&' + location.hash.slice(1)), us = U.get('sort');
  if (us) {{
    var m = /^d(\\d{{4}})$/.exec(us), k = us;
    if (m) {{ var th = Array.prototype.find.call(document.querySelectorAll('th.delta'), function(t) {{ return (t.getAttribute('aria-label') || '').slice(-4) === m[1]; }}); k = th ? th.getAttribute('data-k') : null; }}
    if (k && document.querySelector('th[data-k="' + k + '"]')) {{
      var dd = U.get('dir');
      v = {{ k: k, d: dd === 'asc' ? 1 : dd === 'desc' ? -1 : (k[0] === 'd' || k === 'q' || k === 'mx' || k === 'qs' || k === 'b') ? -1 : 1, sex: /^[FM]$/.test(U.get('sex') || '') ? U.get('sex') : '', q: '', fr: '', shown: 0, y: 0 }};
      if (history.replaceState) history.replaceState(null, '', location.pathname);
    }}
  }}
  var th0 = v && document.querySelector('th[data-k="' + v.k + '"]');
  if (th0) {{
    sortK = v.k; sortDir = v.d === -1 ? -1 : 1; sortK2 = v.k2 || null; sortDir2 = v.d2 === -1 ? -1 : 1; sex = v.sex === 'A' ? '' : (v.sex || '');
    document.getElementById('q').value = v.q || '';
    document.getElementById('fr').value = v.fr || '';
    setSp(v.sp || '');
    document.getElementById('fgs').value = sex; pillOn();
    th0.classList.add('sorted'); if (sortDir < 0) th0.classList.add('desc');
    apply();
    if (v.shown > shown) {{ shown = v.shown; render(); }}
    if (window.syncQx) syncQx();
    window.scrollTo(0, v.y || 0);
  }} else {{
    document.querySelector('th[data-k="n"]').classList.add('sorted');
    apply();
  }}
  window.addEventListener('pagehide', saveView);
  document.getElementById('tb').addEventListener('click', function(e) {{ if (e.target.closest('a')) saveView(); }});
  var st = null;
  window.addEventListener('scroll', function() {{ clearTimeout(st); st = setTimeout(saveView, 200); }}, {{ passive: true }});
  ['q', 'fr', 'fsp'].forEach(function(id) {{ document.getElementById(id).addEventListener('input', saveView); }});
  // the rest of a big state's rows: load in order, then redo the lists, widths and view in place
  if (DIRMORE.length) {{
    window.TMDIR = function(more) {{
      Array.prototype.push.apply(ROWS, more.filter(areaOk));
      if (++DIRGOT < DIRMORE.length) return;
      var keepShown = shown, keepY = window.scrollY;
      fillLevels(); fillSpecial(); NCAP = null; NMAX = null; lockW = null; NFIT = -1;
      fitWidths(); apply();
      var want = Math.max(keepShown, (v && v.shown) || 0);
      if (want > shown) {{ shown = want; render(); }}
      window.scrollTo(0, v && v.y && !keepY ? v.y : keepY);
    }};
    DIRMORE.forEach(function(src) {{ var s = document.createElement('script'); s.src = src + '?t=' + Math.floor(Date.now() / 300000); s.async = false; document.body.appendChild(s); }});
  }}
}})();
// Phones: show the Name column's edge line only once the table has scrolled sideways.
(function() {{
  var w = document.querySelector('.tbl-wrap'); if (!w || !document.getElementById('tbl')) return;
  w.addEventListener('scroll', function() {{ w.classList.toggle('xs', w.scrollLeft > 0); }}, {{ passive: true }});
}})();
// Sticky column titles: the table sits in a sideways-scroll box, which stops CSS sticky
// from following the page, so slide the header cells down as the page scrolls.
(function() {{
  var t = document.querySelector('table.hist'); if (!t) return;
  function stick() {{
    var th = t.tHead; if (!th) return;
    // Titles stick just under the sticky site top bar (its height changes on phone).
    var bar = document.querySelector('.tm-hdr'), top = bar ? Math.max(0, bar.getBoundingClientRect().bottom) : 0;
    var r = t.getBoundingClientRect(), h = th.offsetHeight;
    var off = Math.max(0, Math.min(top - r.top, r.height - h * 2));
    var v = off ? 'translateY(' + off + 'px)' : '';
    t.classList.toggle('stuck', off > 0);
    th.querySelectorAll('th').forEach(function(c) {{ c.style.transform = v; }});
  }}
  window.addEventListener('scroll', stick, {{ passive: true }});
  window.addEventListener('resize', stick);
  stick();
}})();
</script>
<script>window.TM_STATES={states_js};</script>
<script src="assets/site.js{asset_v("site.js")}"></script>
</body></html>
"""


# ---------------------------------------------------------------------------
# Player page
# ---------------------------------------------------------------------------

def _tip(label: str, value: str, tip_rows: list[tuple[str, str]]) -> str:
    rows = "".join(f"<tr><td>{_esc(a)}</td><td>{_esc(b)}</td></tr>" for a, b in tip_rows)
    tip = f'<span class="tipbox"><table>{rows}</table></span>' if tip_rows else ""
    return (f'<span class="stat" tabindex="0"><span class="stat-l">{_esc(label)}</span>'
            f'<span class="stat-v">{_esc(value)}</span>{tip}</span>')


def _record_strip(rec: dict) -> str:
    def wl(pair):  # no matches of that kind: ∅ rather than 0–0
        return "∅" if not (pair[0] or pair[1]) else _wl(pair)
    parts = []
    # No overall pill: the match count line under the strip already gives the W-L.
    for div in sorted(rec["by_div"]):
        parts.append(_tip(div, _wl(rec["by_div"][div]),
                          [("Singles", wl(rec["by_div_type"].get((div, "singles"), [0, 0]))),
                           ("Doubles", wl(rec["by_div_type"].get((div, "doubles"), [0, 0])))]))
    for kind in ("singles", "doubles"):
        parts.append(_tip(kind.title(), wl(rec[kind]),
                          [(d, _wl(v)) for d, v in sorted(rec[f"{kind}_by_div"].items())]))
    return "".join(parts)


def _name_link(name: str, rating: str, link_for, key: str | None = None) -> str:
    href = (link_for(key) if key else None) or link_for(name)
    from engine.normalize import name_case
    name = name_case(name)
    parts = name.split()
    short = f"{parts[0][0]}. {parts[-1]}" if len(parts) > 1 else name
    label = f'<span class="fn">{_esc(name)}</span><span class="sn">{_esc(short)}</span>'
    nm = f'<a href="{_esc(href)}">{label}</a>' if href else label
    r = f' <span class="rt">{_esc(rating or "NR")}</span>' if rating is not None else ""
    return f'<span class="pn">{nm}{r}</span>'


def _score_html(score: str, won: bool) -> str:
    """Show the score from the player's side (her games first), one span per set.
    On a win, the sets she won are green; on a loss, the sets she lost are red.
    Scores are stored winner-first, also when the loser retired while ahead."""
    sets = score.split()
    nums = [tuple(map(int, x.split("-"))) if re.fullmatch(r"\d+-\d+", x) else None for x in sets]
    flip = not won  # stored winner first, even on a retirement ("2-3": the losers led and retired)
    out = []
    for x, n in zip(sets, nums):
        if n is None:
            out.append(f'<span class="set">{_esc(x)}</span>')
            continue
        mine, theirs = (n[1], n[0]) if flip else n
        cls = " sw" if won and mine > theirs else (" sl" if not won and mine < theirs else "")
        out.append(f'<span class="set{cls}">{mine}-{theirs}</span>')
    return " ".join(out)


def _team_td(cls: str, name: str, full: str) -> str:
    from engine.crawl_history import is_renamed
    short = _esc(_abbrev_team(name))
    if full and is_renamed(full) and full != name:
        return (f'<td class="{cls}"><span class="rn" tabindex="0" data-full="{_esc(full)}" '
                f'aria-label="{short}, listed as {_esc(full)}">{short}</span></td>')
    return f'<td class="{cls}" title="{_esc(name)}">{short}</td>'


def _sq_delta(d) -> str:
    """+.04 / −.02 / ±0 for a per-match ShiQ change."""
    if d is None:
        return ""
    r = round(d, 2)
    if r == 0:
        return '<span class="sd0">±0</span>'
    txt = f"{abs(r):.2f}".lstrip("0")
    return f'<span class="{"sd-up" if r > 0 else "sd-down"}">{"+" if r > 0 else "−"}{txt}</span>'


def _mdy(d: str) -> str:
    """'2/11/2026' -> '2/11/26'; anything unparseable is returned unchanged."""
    m = re.match(r"^\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\s*$", d or "")
    if not m:
        return (d or "").strip()
    return f"{int(m.group(1))}/{int(m.group(2))}/{int(m.group(3)) % 100:02d}"


_HIST_COLS = [("sq", "ShiQ"), ("date", "Date"), ("div", "Div"), ("lg", "League"), ("team", "Team"), ("line", "Line"),
              ("score", "Score"), ("partner", "Partner"), ("opp", "Opponents"),
              ("oppteam", "Opp Team")]


# Player pages share one stylesheet and one script (assets/), written by
# write_player_assets(). Inlining them doubled every page's size; with ~56k
# pages for all states that was the difference between ~0.6 and ~1.8 GB.
_PLAYER_CSS = _BASE_CSS + """body { background: #fff; }
.phdr { display: flex; justify-content: flex-start; align-items: center; gap: 20px; row-gap: 10px;
         flex-wrap: wrap; margin-bottom: 1rem; }
/* The name block never shrinks; when the cards don't fit beside it they drop below it together */
.phdr .who { flex: 0 0 auto; max-width: 100%; }
.phdr h1 { font-size: 20px; font-weight: 600; margin-bottom: .15rem; }
.phdr .loc { font-size: 12px; color: #888; }
.bumpl { font-size: 12px; color: #555; margin-top: 2px; }
.cards { display: flex; gap: 8px; flex-wrap: wrap; row-gap: 8px; }
.card.hcard { padding: .5rem .6rem; }
.hcard svg { display: block; margin-top: 2px; }
.hcard .sp-m { display: none; }
.card { text-align: center; background: linear-gradient(180deg,#f8f7f3,#f2f1ec); border-radius: 8px; padding: .6rem .9rem;
        box-shadow: inset 0 1px 0 rgba(255,255,255,.7); }
.card .l { font-size: 11px; color: #888; }
.card .v { font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums; line-height: 1.25; }
.card .s { font-size: 11px; color: #888; }
.lt { font-size: 10px; color: inherit; margin-left: 2px; font-weight: 400; }
.v .lt { font-size: 12px; margin-left: 3px; }
.ap { margin-left: 1px; }
.apc { color: #b26a00; }
.mv-up { color: #27500A; font-weight: 600; }
.mv-down { color: #791F1F; font-weight: 600; }
.recs { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem; margin: .4rem 0 1.1rem; }
.yrs { display: inline-flex; gap: 4px; margin-right: .4rem; }
.yr { border: 1px solid #ccc; border-radius: 20px; background: #fff; padding: 2px 10px; font-size: 11px;
      cursor: pointer; color: #555; font-family: inherit; }
.yr.on { background: linear-gradient(180deg,#f4f4f2,#e4e4e0); color: #222; border-color: #bbb; font-weight: 600; }
.strip { display: flex; flex-wrap: wrap; gap: .4rem; }
.strip[hidden] { display: none; }
.stat { position: relative; border: 1px solid #ccc; border-radius: 20px; background: #fff;
        padding: 2px 10px; font-size: 11px; cursor: default; outline: none; }
.stat-l { color: #888; margin-right: .35rem; }
.stat-v { font-weight: 600; font-variant-numeric: tabular-nums; }
.tipbox { display: none; position: absolute; left: 0; top: calc(100% + 4px); z-index: 5; background: #222;
          color: #fff; border-radius: 6px; padding: .35rem .5rem; font-size: 12px; white-space: nowrap; }
.tipbox td { padding: 1px 6px; }
.tipbox td + td { font-weight: 700; text-align: right; }
.stat:hover .tipbox, .stat:focus .tipbox { display: block; }
.tbl-wrap { overflow-x: auto; }
table.hist { border-collapse: separate; border-spacing: 0; font-size: 12px; }
.hist th, .hist td { padding: .3rem .6rem; text-align: left; vertical-align: middle; white-space: nowrap; }
.hist th:first-child, .hist td:first-child { padding-left: 0; }
.hist th { font-size: 11px; color: #888; font-weight: 600; background: #fff; position: relative; z-index: 3; }
table.hist.stuck thead th { background: linear-gradient(to top, #ddd 1px, #fff 1px); }
.hist .c-date, .hist .c-div, .hist .c-lg, .hist .c-line, .hist .c-score, .hist .c-sq { text-align: center; }
.hist td.c-sq { line-height: 1.2; }
.hist td.c-lg { color: #666; font-size: 11px; }
.hist td.c-lg .lg2 { display: block; color: #999; font-size: 10px; line-height: 1.2; }
.sq-after { display: block; color: #aaa; font-size: 9.5px; font-weight: 400; font-variant-numeric: tabular-nums; }
.hist th.num, .hist td.num { text-align: right; font-variant-numeric: tabular-nums; }
.hist td.num { color: #aaa; }
.hist tbody tr:hover td { background: #faf9f6; }
.hist tr.dq td { opacity: .5; text-decoration: line-through; }
.rn { position: relative; cursor: help; text-decoration: underline dotted #999; text-decoration-thickness: 1.5px;
       text-underline-offset: 3px; outline: none; }
.rn::after { content: attr(data-full); display: none; position: absolute; left: 0; top: calc(100% + 4px); z-index: 6;
       background: #333; color: #fff; font-size: 11px; padding: 3px 7px; border-radius: 5px; white-space: nowrap; }
.rn.open::after { display: block; }
@media (hover: hover) { .rn:hover::after { display: block; } }
.hist tr.post td { background: #f6f4f9; }
/* Postseason runs: one block, 8px past the text on each side (the table wrapper
   reaches 8px into the page gutter and the outer cells get 8px of padding), with
   only the run's outer corners rounded (Shirin, 2026-11-25). */
.hist-wrap { margin: 0 -8px; }
.hist.fc-sq th.c-sq, .hist.fc-sq td.c-sq { padding-left: 8px; }
.hist.lc-sq th.c-sq, .hist.lc-sq td.c-sq { padding-right: 8px; }
.hist.fc-sq tr.po-top td.c-sq { border-top-left-radius: 6px; }
.hist.fc-sq tr.po-bot td.c-sq { border-bottom-left-radius: 6px; }
.hist.lc-sq tr.po-top td.c-sq { border-top-right-radius: 6px; }
.hist.lc-sq tr.po-bot td.c-sq { border-bottom-right-radius: 6px; }
.hist.fc-date th.c-date, .hist.fc-date td.c-date { padding-left: 8px; }
.hist.lc-date th.c-date, .hist.lc-date td.c-date { padding-right: 8px; }
.hist.fc-date tr.po-top td.c-date { border-top-left-radius: 6px; }
.hist.fc-date tr.po-bot td.c-date { border-bottom-left-radius: 6px; }
.hist.lc-date tr.po-top td.c-date { border-top-right-radius: 6px; }
.hist.lc-date tr.po-bot td.c-date { border-bottom-right-radius: 6px; }
.hist.fc-div th.c-div, .hist.fc-div td.c-div { padding-left: 8px; }
.hist.lc-div th.c-div, .hist.lc-div td.c-div { padding-right: 8px; }
.hist.fc-div tr.po-top td.c-div { border-top-left-radius: 6px; }
.hist.fc-div tr.po-bot td.c-div { border-bottom-left-radius: 6px; }
.hist.lc-div tr.po-top td.c-div { border-top-right-radius: 6px; }
.hist.lc-div tr.po-bot td.c-div { border-bottom-right-radius: 6px; }
.hist.fc-lg th.c-lg, .hist.fc-lg td.c-lg { padding-left: 8px; }
.hist.lc-lg th.c-lg, .hist.lc-lg td.c-lg { padding-right: 8px; }
.hist.fc-lg tr.po-top td.c-lg { border-top-left-radius: 6px; }
.hist.fc-lg tr.po-bot td.c-lg { border-bottom-left-radius: 6px; }
.hist.lc-lg tr.po-top td.c-lg { border-top-right-radius: 6px; }
.hist.lc-lg tr.po-bot td.c-lg { border-bottom-right-radius: 6px; }
.hist.fc-team th.c-team, .hist.fc-team td.c-team { padding-left: 8px; }
.hist.lc-team th.c-team, .hist.lc-team td.c-team { padding-right: 8px; }
.hist.fc-team tr.po-top td.c-team { border-top-left-radius: 6px; }
.hist.fc-team tr.po-bot td.c-team { border-bottom-left-radius: 6px; }
.hist.lc-team tr.po-top td.c-team { border-top-right-radius: 6px; }
.hist.lc-team tr.po-bot td.c-team { border-bottom-right-radius: 6px; }
.hist.fc-line th.c-line, .hist.fc-line td.c-line { padding-left: 8px; }
.hist.lc-line th.c-line, .hist.lc-line td.c-line { padding-right: 8px; }
.hist.fc-line tr.po-top td.c-line { border-top-left-radius: 6px; }
.hist.fc-line tr.po-bot td.c-line { border-bottom-left-radius: 6px; }
.hist.lc-line tr.po-top td.c-line { border-top-right-radius: 6px; }
.hist.lc-line tr.po-bot td.c-line { border-bottom-right-radius: 6px; }
.hist.fc-score th.c-score, .hist.fc-score td.c-score { padding-left: 8px; }
.hist.lc-score th.c-score, .hist.lc-score td.c-score { padding-right: 8px; }
.hist.fc-score tr.po-top td.c-score { border-top-left-radius: 6px; }
.hist.fc-score tr.po-bot td.c-score { border-bottom-left-radius: 6px; }
.hist.lc-score tr.po-top td.c-score { border-top-right-radius: 6px; }
.hist.lc-score tr.po-bot td.c-score { border-bottom-right-radius: 6px; }
.hist.fc-partner th.c-partner, .hist.fc-partner td.c-partner { padding-left: 8px; }
.hist.lc-partner th.c-partner, .hist.lc-partner td.c-partner { padding-right: 8px; }
.hist.fc-partner tr.po-top td.c-partner { border-top-left-radius: 6px; }
.hist.fc-partner tr.po-bot td.c-partner { border-bottom-left-radius: 6px; }
.hist.lc-partner tr.po-top td.c-partner { border-top-right-radius: 6px; }
.hist.lc-partner tr.po-bot td.c-partner { border-bottom-right-radius: 6px; }
.hist.fc-opp th.c-opp, .hist.fc-opp td.c-opp { padding-left: 8px; }
.hist.lc-opp th.c-opp, .hist.lc-opp td.c-opp { padding-right: 8px; }
.hist.fc-opp tr.po-top td.c-opp { border-top-left-radius: 6px; }
.hist.fc-opp tr.po-bot td.c-opp { border-bottom-left-radius: 6px; }
.hist.lc-opp tr.po-top td.c-opp { border-top-right-radius: 6px; }
.hist.lc-opp tr.po-bot td.c-opp { border-bottom-right-radius: 6px; }
.hist.fc-oppteam th.c-oppteam, .hist.fc-oppteam td.c-oppteam { padding-left: 8px; }
.hist.lc-oppteam th.c-oppteam, .hist.lc-oppteam td.c-oppteam { padding-right: 8px; }
.hist.fc-oppteam tr.po-top td.c-oppteam { border-top-left-radius: 6px; }
.hist.fc-oppteam tr.po-bot td.c-oppteam { border-bottom-left-radius: 6px; }
.hist.lc-oppteam tr.po-top td.c-oppteam { border-top-right-radius: 6px; }
.hist.lc-oppteam tr.po-bot td.c-oppteam { border-bottom-right-radius: 6px; }
.pn { white-space: nowrap; }
.rt { color: #aaa; font-variant-numeric: tabular-nums; }
.set.sw { color: #27500A; font-weight: 600; }
.sd-up { color: #27500A; font-weight: 600; }
.sd-down { color: #791F1F; font-weight: 600; }
.sd0 { color: #aaa; }
.set.sl { color: #791F1F; font-weight: 600; }
.sn { display: none; }
.colbar { display: none; justify-content: space-between; align-items: center; margin: 4px 0 0; padding: 4px 0;
          position: sticky; top: 0; z-index: 7; background: #fff; }
.colbar .count { font-size: 11px; color: #888; }
.colbtn { padding: 4px 10px; border: 1px solid #ccc; border-radius: 20px; font: inherit; font-size: 11px;
          color: #222; background: #fff; cursor: pointer; }
.colmenu { position: absolute; right: 0; top: 28px; z-index: 6; background: #fff; border-radius: 10px; padding: 4px;
           min-width: 150px; box-shadow: 0 6px 24px rgba(0,0,0,.14), 0 1px 3px rgba(0,0,0,.08); }
.colmenu[hidden] { display: none; }
.colmenu label { display: flex; gap: 8px; align-items: center; padding: 6px 10px; border-radius: 6px;
                 font-size: 12px; cursor: pointer; }
.colmenu label:hover { background: #f3f2ee; }
.colmenu .reset { color: #1a5fb4; font-size: 11px; padding: 6px 10px; cursor: pointer; }
@media (max-width: 500px) {
  .phdr h1 { font-size: 18px; }
  .phdr { gap: 10px 12px; flex-wrap: wrap; }
  .hcard .sp-d { display: none; }
  .hcard .sp-m { display: block; }
  .card { padding: .5rem .6rem; }
  .card .s { white-space: nowrap; }
  .colbar { display: flex; }
  .fn { display: none; }
  .hist tr.cy .yy { display: none; }
  .c-partner .rt { display: block; }
  .c-score .set { display: block; }
  .sn { display: inline; }
  .tbl-wrap { overflow-x: auto; }  /* fallback only: a few very long name pairs exceed 358px */
  table.hist { width: 100%; font-size: 11px; }
  .hist .line-pill, .hist .dp { padding: 1px 5px; }
  .hist th, .hist td { padding: 5px 2px; }
  .hist .c-sq { padding-left: 0; }
  .hist .c-opp, .hist .c-oppteam { padding-right: 0; }
  .hist td.c-partner, .hist td.c-opp { white-space: normal; }
  .hist .pn { white-space: nowrap; }
  .hist th { white-space: nowrap; }
  .hist .c-oppteam { padding-right: 0; }
  .hist.h-date .c-date { display: none; }
  .hist.h-div .c-div { display: none; }
  .hist.h-lg .c-lg { display: none; }
  .hist.h-team .c-team { display: none; }
  .hist.h-line .c-line { display: none; }
  .hist.h-sq .c-sq { display: none; }
  .hist.h-score .c-score { display: none; }
  .hist.h-partner .c-partner { display: none; }
  .hist.h-opp .c-opp { display: none; }
  .hist.h-oppteam .c-oppteam { display: none; }
}
"""

_PLAYER_JS = r"""// Renamed teams: tap shows the full TennisLink name (hover does on desktop)
document.addEventListener('click', function(e) {
  var t = e.target.closest && e.target.closest('.rn');
  document.querySelectorAll('.rn.open').forEach(function(x) { if (x !== t) x.classList.remove('open'); });
  if (t) t.classList.toggle('open');
});
document.querySelectorAll('.yr').forEach(function(b) {
  b.onclick = function() {
    var y = b.dataset.y;
    document.querySelectorAll('.yr').forEach(function(x) { x.classList.toggle('on', x === b); });
    document.querySelectorAll('.strip').forEach(function(s) { s.hidden = s.dataset.y !== y; });
    document.querySelectorAll('.hist tbody tr').forEach(function(tr) {
      tr.hidden = y !== 'all' && tr.dataset.y !== y; });
    runs();
    document.getElementById('cnt').textContent = COUNTS[y] || '';
  };
});
// Consecutive visible postseason rows form one block: mark each run's first and last row
function runs() {
  var vis = [].filter.call(document.querySelectorAll('.hist tbody tr'), function(tr) { return !tr.hidden; });
  vis.forEach(function(tr, i) {
    var p = tr.classList.contains('post');
    tr.classList.toggle('po-top', p && !(vis[i - 1] && vis[i - 1].classList.contains('post')));
    tr.classList.toggle('po-bot', p && !(vis[i + 1] && vis[i + 1].classList.contains('post')));
  });
}
runs();
// Phone drops the year from dates in the current year.
(function() { var cy = String(new Date().getFullYear());
  document.querySelectorAll('.hist tbody tr').forEach(function(tr) { if (tr.dataset.y === cy) tr.classList.add('cy'); }); })();
(function() {
  var ALL = ['sq','date','div','lg','team','line','score','partner','opp','oppteam'];
  var DEF = {sq:1, date:1, div:1, line:1, score:1, partner:1, opp:1};
  var KEY = 'nvPlayerCols4';  // bumped when the defaults changed
  var tbl = document.querySelector('table.hist'), btn = document.getElementById('colbtn'),
      menu = document.getElementById('colmenu'), on;
  try { on = JSON.parse(localStorage.getItem(KEY)); } catch (e) { on = null; }
  if (!on || typeof on !== 'object') on = Object.assign({}, DEF);
  function apply() {
    ALL.forEach(function(k) { tbl.classList.toggle('h-' + k, !on[k]); });
    ends();
    menu.querySelectorAll('input').forEach(function(i) { i.checked = !!on[i.dataset.c]; });
  }
  // first / last column actually showing (desktop shows them all), for the
  // rounded ends of washed rows
  function ends() {
    ALL.forEach(function(k) { tbl.classList.remove('fc-' + k, 'lc-' + k); });
    var vis = ALL.filter(function(k) { var th = tbl.querySelector('th.c-' + k);
      return th && getComputedStyle(th).display !== 'none'; });
    if (vis.length) tbl.classList.add('fc-' + vis[0], 'lc-' + vis[vis.length - 1]);
  }
  window.addEventListener('resize', ends);
  function save() { try { localStorage.setItem(KEY, JSON.stringify(on)); } catch (e) {} }
  function setOpen(v) { menu.hidden = !v; btn.setAttribute('aria-expanded', v); btn.textContent = v ? 'Columns ▴' : 'Columns ▾'; }
  btn.onclick = function(e) { e.stopPropagation(); setOpen(menu.hidden); };
  menu.addEventListener('change', function(e) { var c = e.target.dataset.c; if (!c) return;
    on[c] = e.target.checked ? 1 : 0; apply(); save(); });
  document.getElementById('colreset').onclick = function() { on = Object.assign({}, DEF); apply();
    try { localStorage.removeItem(KEY); } catch (e) {} };
  document.addEventListener('click', function(e) { if (!menu.hidden && !menu.contains(e.target) && e.target !== btn) setOpen(false); });
  apply();
})();
// Back / Forward buttons (the Claude preview has no browser buttons). The
// "Nevada players" link goes back in history when the directory is the page you
// came from, so its search, sort and scroll are just as you left them.
(function() {
  var back = document.getElementById('navback'), fwd = document.getElementById('navfwd'),
      dir = document.getElementById('dirlink');
  if (!back) return;
  if (history.length > 1) back.hidden = false;
  back.onclick = function() { history.back(); };
  fwd.onclick = function() { history.forward(); };
  dir.addEventListener('click', function(e) {
    var ref = document.referrer || '';
    if (/nv_directory\.html|\/index\.html$|\/$/.test(ref.split('?')[0]) && ref.indexOf('/players/') === -1 && history.length > 1) {
      e.preventDefault(); history.back();
    }
  });
})();
// Sticky column titles: the table sits in a sideways-scroll box, which stops CSS sticky
// from following the page, so slide the header cells down as the page scrolls.
(function() {
  var t = document.querySelector('table#tbl, table.hist'); if (!t) return;
  function stick() {
    var th = t.tHead; if (!th) return;
    // The count + Columns bar above the table is CSS-sticky; titles stick just under it.
    var cb = document.querySelector('.colbar'), top = cb ? cb.offsetHeight : 0;
    var r = t.getBoundingClientRect(), h = th.offsetHeight;
    var off = Math.max(0, Math.min(top - r.top, r.height - h * 2));
    var v = off ? 'translateY(' + off + 'px)' : '';
    t.classList.toggle('stuck', off > 0);
    th.querySelectorAll('th').forEach(function(c) { c.style.transform = v; });
  }
  window.addEventListener('scroll', stick, { passive: true });
  window.addEventListener('resize', stick);
  stick();
})();
"""


def write_player_assets() -> None:
    """assets/player.css and assets/player.js, linked from every player page."""
    d = Path("assets")
    d.mkdir(exist_ok=True)
    (d / "player.css").write_text(_PLAYER_CSS, encoding="utf-8")
    (d / "player.js").write_text(_PLAYER_JS, encoding="utf-8")


def _player_html(p: dict, info: dict, history: list[dict], pit, link_for) -> str:
    years = sorted({_year(r["date"]) for r in history if _year(r["date"])})
    strips = {"all": _record_strip(compute_records(history))}
    for y in years:
        strips[y] = _record_strip(compute_records([r for r in history if _year(r["date"]) == y]))
    toggle = "".join(
        f'<button class="yr{" on" if k == "all" else ""}" data-y="{k}">{k}</button>'
        for k in ["all"] + years)
    strip_html = "".join(
        f'<div class="strip" data-y="{k}"{"" if k == "all" else " hidden"}>{v}</div>'
        for k, v in strips.items())

    nk = _nkey(p["name"])

    def _f(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    # ShiQ per match: change = post-match minus pre-match (engine timelines, de-levered).
    # With no post value, fall back to the next match's pre (or the current ShiQ) and
    # leave the "after" line blank.
    # Crawl rows carry their own line's [before, after] ("sq"), so two matches
    # on one day each show their own change.
    pits = [r["sq"][0] if r.get("sq") else _f(pit(nk, r["date"], r["div"].replace(".", "")))
            for r in history]
    shiq_cells = []
    for i, (r, before) in enumerate(zip(history, pits)):
        if r.get("wko") or before is None:
            shiq_cells.append("")
            continue
        if r.get("sq"):
            after = r["sq"][1]
            shiq_cells.append(_sq_delta(after - before) + f'<span class="sq-after">{after:.2f}</span>')
            continue
        post_fn = getattr(pit, "post", None)
        after = post_fn(nk, r["date"], r["div"].replace(".", "")) if post_fn else None
        if after is not None:
            shiq_cells.append(_sq_delta(after - before) + f'<span class="sq-after">{after:.2f}</span>')
        else:
            nxt = next((x for x in pits[i + 1:] if x is not None), _f(p.get("global_rating")))
            shiq_cells.append(_sq_delta(nxt - before) if nxt is not None else "")
    body = []
    for r, sq in zip(history, shiq_cells):
        sfx = r["div"].replace(".", "")
        lbl = _line_label_short(r["line"])
        pill = f'<span class="line-pill {_LINE_PILL_COLORS.get(lbl, "pill-d1")}">{_esc(lbl)}</span>'
        wko = r.get("wko")
        res_tip = (f' title="{"Won" if r["won"] else "Lost"} by default, not counted in records"'
                   if wko else "")
        score = '<em class="muted">default</em>' if wko else _score_html(r.get("score") or "", r["won"])
        partners = "<br>".join(_name_link(n, (r.get("partner_r") or [None] * 9)[i], link_for,
                                          (r.get("partner_ids") or [None] * 9)[i])
                               for i, n in enumerate(r.get("partners") or [])) or "—"
        opps = "<br>".join(_name_link(n, (r.get("opp_r") or [None] * 9)[i], link_for,
                                      (r.get("opp_ids") or [None] * 9)[i])
                           for i, n in enumerate(r.get("opps") or [])) or '<em class="muted">default</em>'
        dq = r.get("dq") or []
        # Mixed doubles: same test as scrape_tl_teams.is_mixed (league or flight name),
        # never the Div pill (6.0-8.0 levels are shared with senior combined leagues).
        # Flagged in the markup but not styled for now (Shirin will pick a marker).
        mix = "MIXED" in f'{r.get("league_full", "")} {r.get("flight", "")}'.upper()
        # Postseason rows get the lavender wash (Shirin, 2026-11-25), since the
        # League column is hidden by default on phones.
        post = r.get("league") in ("Playoff", "Districts", "Regionals", "Sectionals", "Nationals")
        cls = " ".join(c for c, on in (("dq", r.get("void")), ("mix", mix), ("post", post)) if on)
        row_attr = (f' class="{cls}"' if cls else "") + (
            f' title="Invalid match: {_esc(", ".join(dq))} disqualified"' if dq and r.get("void") else "")
        date = _mdy(r["date"])
        md, _, yy = date.rpartition("/")
        date_html = f'{_esc(md)}<span class="yy">/{_esc(yy)}</span>' if md else _esc(date)
        body.append(
            f'<tr data-y="{_year(r["date"])}"{row_attr}><td class="c-sq">{sq}</td><td class="c-date">{date_html}</td>'
            f'<td class="c-div"><span class="dp dp{sfx}">{_esc(r["div"])}</span></td>'
            f'<td class="c-lg" title="{_esc(r.get("league_full", ""))}">{_esc(r.get("league", ""))}'
            + (f'<span class="lg2">{_esc(r["league_sub"])}</span>' if r.get("league_sub") else "") + '</td>'
            f'{_team_td("c-team", r.get("my_team", ""), r.get("my_team_full", ""))}<td class="c-line">{pill}</td>'
            f'<td class="c-score"{res_tip}>{score}</td>'
            f'<td class="c-partner">{partners}</td><td class="c-opp">{opps}</td>'
            f'{_team_td("c-oppteam", r.get("opp_team", ""), r.get("opp_team_full", ""))}</tr>')

    counts = {}
    for k in ["all"] + years:
        rows_k = history if k == "all" else [r for r in history if _year(r["date"]) == k]
        n = len(rows_k)
        counts[k] = f'{n} match{"" if n == 1 else "es"} · {_wl(compute_records(rows_k)["overall"])} overall'

    def _dkey(d):
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d or "")
        return (int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else (0, 0, 0)
    last = max((_dkey(r["date"]) for r in history), default=(0, 0, 0))
    shiq_sub = f"{last[1]}/{last[2]}/{last[0] % 100:02d}" if last[0] else "&nbsp;"

    from engine.home_place import city_state as _city_state
    city_state = _city_state(info, p)
    gender = {"F": "Female", "M": "Male"}.get(info.get("gender") or "F", "")
    lvl, letter = info.get("cur_level", info.get("level")), info.get("cur_type", info.get("rating_type"))
    if lvl is None:
        lvl, letter = parse_ntrp(p.get("ntrp_rating"))
    ap = info.get("appeal") if letter == "A" else None
    ap_html = f'<span class="ap{" apc" if ap[1] else ""}">{ap[0]}</span>' if ap else ""
    letter_tip = (f' title="{_esc(RATING_TYPES.get(letter, "") + (". " + ap[2] if ap else ""))}"' if letter else "")
    usta_v = (f'{float(lvl):.1f}<span class="lt">{_esc(letter or "")}{ap_html}</span>' if lvl is not None else "—")
    dyn = p.get("global_rating")
    wtn_card = _wtn_card(p)
    bump = info.get("bump") or {}
    bcall = bump.get("call")
    if not bump_season():
        bump_line = ""
    elif bcall in _BUMP_MARK or bcall == "hold":
        sym, cls = (_BUMP_MARK2 if bump.get("levels") == 2 and bcall in _BUMP_MARK2 else _BUMP_MARK).get(bcall, ("", ""))
        mark = f'<span class="{cls}">{sym}</span> ' if sym else ""
        bump_line = (f'<div class="bumpl" title="{_esc(_bump_tip(bump))}">{mark}{_esc(bump.get("label", ""))}'
                     f' · year-end est. {bump.get("estimate", 0):.2f}</div>')
    elif bcall == "few_matches":
        bump_line = f'<div class="bumpl">{_esc(bump.get("label", ""))} for a bump estimate</div>'
    else:
        bump_line = ""
    fmt2 = lambda v: f"{float(v):.2f}" if v is not None else "—"  # noqa: E731
    rdate = info.get("cur_date", info.get("rating_date")) or ""
    usta_sub = _esc(_mdy(rdate)) or "&nbsp;"

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="format-detection" content="telephone=no, date=no, address=no, email=no">
<title>{_esc(p["name"])}</title>
<link rel="stylesheet" href="../../assets/player.css">
</head><body><div class="wrap">
<div class="crumbs"><a href="../../index.html">Tennis Dashboard</a> › <a href="../../nv_directory.html" id="dirlink">Nevada players</a>
<span class="navbtns"><button type="button" id="navback" title="Back to the last page you were on" hidden>‹ Back</button><button type="button" id="navfwd" title="Forward">Forward ›</button></span></div>
<div class="phdr">
  <div class="who"><h1>{_esc(p["name"])}</h1>
    <div class="loc">{_esc(city_state)} · {_esc(gender)}</div>{bump_line}</div>
  <div class="cards">
    <div class="card"><div class="l">USTA</div><div class="v"{letter_tip}>{usta_v}</div><div class="s">{usta_sub}</div></div>
    <div class="card"><div class="l">ShiQ</div><div class="v">{fmt2(dyn)}</div><div class="s">{shiq_sub}</div></div>
{_history_card(info)}{wtn_card}  </div>
</div>
<div class="recs"><span class="yrs">{toggle}</span>{strip_html}</div>
<div class="colbar"><span class="count" id="cnt">{_esc(counts["all"])}</span>
<button class="colbtn" id="colbtn" aria-haspopup="true" aria-expanded="false">Columns ▾</button>
<div class="colmenu" id="colmenu" hidden>{"".join(f'<label><input type="checkbox" data-c="{k}"> {lbl}</label>' for k, lbl in _HIST_COLS)}<div class="reset" id="colreset">Reset</div></div></div>
<div class="tbl-wrap hist-wrap"><table class="hist"><thead><tr>
<th class="c-sq" title="ShiQ change from this match, and ShiQ after it">ShiQ</th><th class="c-date">Date</th><th class="c-div">Div</th><th class="c-lg">League</th><th class="c-team">Team</th><th class="c-line">Line</th><th class="c-score">Score</th>
<th class="c-partner">Partner</th><th class="c-opp">Opponents</th><th class="c-oppteam">Opp Team</th></tr></thead>
<tbody>{"".join(reversed(body))}</tbody></table></div>
</div>
<script>var COUNTS = {json.dumps(counts, ensure_ascii=False)};</script>
<script src="../../assets/player.js"></script></body></html>
"""


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _par1(url) -> Optional[str]:
    m = re.search(r"par1=([^&]+)", url or "")
    return urllib.parse.unquote(m.group(1)) if m else None


_TL_YEAR: dict[int, dict] = {}


@functools.lru_cache(maxsize=None)
def _mid_season_c(year: int) -> dict:
    """{TennisLink id: level} for players whose rating on a list of that year is a C dated during the season. Computer ratings are only
    dated 12/31, so USTA's lists show a disqualification this way."""
    return {k: float(r["level"]) for k, r in _mid_season_rows(year).items()}


@functools.lru_cache(maxsize=None)
def _mid_season_rows(year: int) -> dict:
    return {_par1(r.get("history_url")): r for f in DATA_DIR.glob(f"ntrp_*_{year}.json")
            for r in _load(f, []) if r.get("rating_type") == "C" and r.get("level")
            and str(r.get("rating_date") or "").endswith(f"/{year}") and not r["rating_date"].startswith("12/31")}


def _tl_year_levels(year: int) -> dict[str, dict]:
    """{TennisLink par1: {"level", "rating_type"?}} for everyone in that
    year's team crawl (every state: 2026-12-09, Shirin wants each region's rosters filled like Nevada's). The level is the one on her latest roster of the year
    (team rosters list each player's NTRP for that season). When an earlier
    roster that year shows a lower level, she was moved up mid-year: a D
    (disqualification) rating (Shirin, 2026-11-26: Courtney Long 2024 = 3.0 D).
    The current season also needs a (DQ) tag or USTA's list to back it."""
    if year in _TL_YEAR:
        return _TL_YEAR[year]
    from engine.crawl_events import load_crawl
    crawl = load_crawl(year) or {}
    if not crawl.get("people"):
        # years we never crawled match by match (2022, 2023): the team rosters TennisLink kept, with each player's
        # NTRP when the roster formed (Shirin, 2026-12-09: "pull the 2022 and 2023 NTRP list ... follow each player
        # to a roster from that year and grab the rating")
        _TL_YEAR[year] = _roster_year_levels(year)
        return _TL_YEAR[year]
    first: dict[str, tuple] = {}
    # Some sections (Reno, Michigan, Arizona) start a season's leagues in the fall before, when rosters still show the
    # year before's rating: a rise from one of those is the year-end change, not a D (Sheri Feast, 3.5 in Reno in
    # September 2024, then 4.0 for 2025).
    new_ratings = (year - 1, 12, 1)
    for m in crawl.get("matches", {}).values():
        k = _mdy_key(m.get("date"))
        if k:
            for t in m.get("teams", []):
                if t not in first or k < first[t]:
                    first[t] = k
    out = {}
    for person in crawl.get("people", {}).values():
        pid = _par1(person.get("history_url"))
        if not pid:
            continue
        home, away = [], []
        for t in person.get("teams", []):
            if t.startswith("CHAMP") or t not in first:
                continue
            for x in (crawl.get("teams", {}).get(t) or {}).get("roster", []):
                if x.get("name") == person.get("name") and x.get("ntrp"):
                    try:
                        (home if t.split("|", 1)[0] == person.get("area") else away).append((first[t], float(x["ntrp"])))
                    except ValueError:
                        pass
        # teams in other districts only fill a season with none at home; "away" says their earlier seasons may be ones
        # we never crawled, so a first season there isn't a self-rate
        seq = sorted(home or away)
        if not seq:
            continue
        rec = {"level": seq[-1][1]} if home else {"level": seq[-1][1], "away": True}
        now = [lv for k, lv in seq if k >= new_ratings]
        # a rise that only shows once a second record is joined is no proof of a D either (Shirin, 2026-12-28); a
        # real one carries TennisLink's (DQ) tag (_dq_seasons)
        # and in the season the lists cover, a rise alone is mostly an appeal or a new self-rate: a D needs the tag or
        # the list's mid-season computer rating (Shirin, 2026-12-30: a tag plus a supporting fact, or strong facts)
        if now and now[0] < seq[-1][1] \
                and (pid in _dq_rated(year) or not person.get("folded")
                     and (year != YEAR_FROM or pid in _mid_season_c(year))):
            rec["rating_type"] = "D"
        out[pid] = rec
    _TL_YEAR[year] = out
    return out


_NAME_STOP = {"adult", "over", "usta", "league", "ladies", "women", "men", "mixed", "team", "tennis", "club",
              "the", "and", "spring", "fall", "summer", "winter", "weekday", "intermountain"}


def _name_tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", (s or "").lower()) if len(w) > 2 and w not in _NAME_STOP}


@functools.lru_cache(maxsize=1)
def _nv_name_candidates() -> dict[str, dict[str, dict]]:
    """{name key: {par1: {"g", "levels": {year: level}, "teams": set of team-name/captain words, "city"}}} for every
    NV person: the NV year-end lists plus the NV crawls. Other states' crawls are left out (region), so a NorCal
    namesake never takes an NV roster spot."""
    out: dict[str, dict[str, dict]] = defaultdict(dict)

    def cand(name, pid):
        return out[_nkey(name)].setdefault(pid, {"g": None, "levels": {}, "teams": set(), "city": None})
    for f in sorted(DATA_DIR.glob("ntrp_nv_20[0-9][0-9].json")):
        y = int(re.search(r"(\d{4})", f.name).group(1))
        for r in _load(f, []) or []:
            pid = _par1(r.get("history_url"))
            if not (pid and r.get("name")):
                continue
            c = cand(r["name"], pid)
            c["g"] = c["g"] or r.get("gender")
            c["city"] = c["city"] or r.get("city")
            try:
                c["levels"][y] = float(r.get("level"))
            except (TypeError, ValueError):
                pass
    for y in range(CRAWL_FIRST_YEAR, YEAR_FROM + 1):
        cr = _load(DATA_DIR / "crawl" / str(y) / "nv.json", None) or {}
        teams = cr.get("teams") or {}
        for person in (cr.get("people") or {}).values():
            pid = _par1(person.get("history_url"))
            if not (pid and person.get("name")):
                continue
            # the NV crawl also holds every out-of-area playoff opponent: only Nevada people count
            if not person.get("on_nv_list") and (person.get("area") or "NEVADA").upper() != "NEVADA":
                continue
            c = cand(person["name"], pid)
            c["city"] = c["city"] or person.get("city")
            for tid in person.get("teams") or []:
                t = teams.get(tid) or {}
                c["teams"] |= _name_tokens(t.get("name") or tid)
    return out


def _name_overrides(year: int) -> dict[str, dict]:
    """Shirin's picks for same-name roster players the build can't tell apart: data/name_overrides.json
    {"<year>": {"<name key>": {"<roster team key>": [par1, ...]}}}. Several ids = one person with several
    TennisLink ids; [] = none of them (that spot stays unmatched)."""
    return (_load(DATA_DIR / "name_overrides.json", {}) or {}).get(str(year)) or {}


def _roster_gender(flight: str) -> str | None:
    f = (flight or "").upper()
    if "MIXED" in f or "COMBO" in f:
        return None
    return "F" if "WOMEN" in f else "M" if "MEN" in f else None


def resolve_roster_names(year: int, data: dict) -> tuple[dict, dict]:
    """Match the roster names in data/tl_rosters_<year>_nv.json to NV TennisLink ids.
    Returns ({(name key, team key): [par1, ...]}, {name key: [(team key, team, roster row), ...]} left for
    Shirin's review). A name one NV person has maps to them. A shared name is narrowed by, in order: gender (the
    flight), roster level vs the person's earliest known level (within 0.5), then team/captain words shared with
    their crawled teams. Team words alone don't decide, and a name whose rosters are 1.0+ apart (two people) goes
    to review. Shirin's overrides win."""
    cands = _nv_name_candidates()
    over = _name_overrides(year)
    ents: dict[str, list] = defaultdict(list)
    for tk, t in (data.get("teams") or {}).items():
        for x in t.get("roster") or []:
            ents[_nkey(x.get("name") or "")].append((tk, t, x))
    out, review = {}, {}

    def lv_of(x):
        try:
            return float(x.get("ntrp"))
        except (TypeError, ValueError):
            return None
    for k, es in ents.items():
        cs = cands.get(k) or {}
        if not cs:
            continue
        if len(cs) == 1:
            for tk, _, _ in es:
                out[(k, tk)] = list(cs)
            continue
        if k in over:
            for tk, _, _ in es:
                if tk in over[k]:
                    out[(k, tk)] = [p for p in over[k][tk] if p in cs]
            if all((k, tk) in out for tk, _, _ in es):
                continue
        keep, why = list(cs), []
        gs = {_roster_gender(t.get("flight")) for _, t, _ in es} - {None}
        if len(gs) == 1:
            g = next(iter(gs))
            k2 = [p for p in keep if cs[p]["g"] in (g, None)]
            if 0 < len(k2) < len(keep):
                keep, why = k2, why + ["gender"]
        lvs = [lv_of(x) for _, t, x in es if _roster_gender(t.get("flight")) and lv_of(x)]
        if len(gs) > 1 or (lvs and max(lvs) - min(lvs) >= 1.0):
            keep = keep * 2  # looks like two people: review
        elif len(keep) > 1 and lvs:
            lv = max(lvs)
            first = {p: cs[p]["levels"][min(cs[p]["levels"])] for p in keep if cs[p]["levels"]}
            near = [p for p in keep if p in first and abs(first[p] - lv) <= 0.5]
            if 0 < len(near) < len(keep):
                keep, why = near, why + ["rating"]
        if len(keep) > 1 and "rating" not in why and len(set(keep)) == len(keep):
            words = set().union(*(_name_tokens((t.get("name") or "") + " " + (t.get("captain") or ""))
                                  for _, t, _ in es))
            sc = {p: len(words & cs[p]["teams"]) for p in keep}
            best = max(sc.values())
            win = [p for p in keep if sc[p] == best]
            if best > 0 and len(win) == 1:
                # team words alone never decide (DTC is half of Las Vegas): they need gender narrowing first,
                # or the same person to also be the closest rating
                lv = max(lvs) if lvs else None
                dist = {p: abs(cs[p]["levels"][min(cs[p]["levels"])] - lv) for p in keep if lv is not None and cs[p]["levels"]}
                closest = [p for p in dist if dist[p] == min(dist.values())] if dist else []
                if why or closest == win:
                    keep, why = win, why + ["team"]
        if len(keep) == 1:
            for tk, _, _ in es:
                out.setdefault((k, tk), keep)
        else:
            review[k] = [e for e in es if (k, e[0]) not in out]
    return out, review


def _roster_year_levels(year: int) -> dict[str, dict]:
    """{par1: {"level", "rating_type"?}} from data/tl_rosters_<year>_nv.json (every NV team's roster that year,
    each player's NTRP at roster time). Latest roster of the year wins; a lower level on an earlier roster that
    year = moved up mid-year, a D, as in the crawled years."""
    data = _load(DATA_DIR / f"tl_rosters_{year}_nv.json", None)
    if not data:
        return {}
    n2p, _ = resolve_roster_names(year, data)
    seqs: dict[str, list] = defaultdict(list)
    for tk, t in (data.get("teams") or {}).items():
        dates = re.findall(r"(\d+)/(\d+)/(\d{4})", t.get("league_dates") or "")
        end = tuple(int(x) for x in (dates[-1][2], dates[-1][0], dates[-1][1])) if dates else (year, 12, 31)
        for x in t.get("roster") or []:
            try:
                lv = float(x.get("ntrp"))
            except (TypeError, ValueError):
                continue
            if not 1.0 <= lv <= 7.0:
                continue
            for pid in n2p.get((_nkey(x.get("name") or ""), tk), []):
                seqs[pid].append((end, lv))
    out = {}
    for pid, seq in seqs.items():
        seq.sort()
        rec = {"level": seq[-1][1]}
        if any(lv < seq[-1][1] for _, lv in seq[:-1]) and seq[0][1] < seq[-1][1]:
            rec["rating_type"] = "D"
        out[pid] = rec
    return out


def _lefty_pages() -> list:
    return list((_load(DATA_DIR / "lefties.json", {}) or {}).get("pages") or [])


def _mdy_key(s):
    try:
        mo, d, y = (int(x) for x in (s or "").split("/"))
        return (y, mo, d)
    except ValueError:
        return None


def _crawl_team_records(year: int) -> dict[str, tuple[int, int]]:
    """{crawl team id: (wins, losses)} from the year's crawled team matches, for
    teams the site has no standings for (e.g. a team missing from a league's
    standings page)."""
    from engine.build_site import match_result
    from engine.crawl_events import load_crawl
    rec: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for m in ((load_crawl(year) or {}).get("matches") or {}).values():
        teams = m.get("teams") or []
        if m.get("kind") == "champ" or len(teams) != 2:
            continue
        won = match_result(m)[2]
        if not won:
            continue
        w = "ha".index(won)
        rec[teams[w]][0] += 1
        rec[teams[1 - w]][1] += 1
    return {k: (v[0], v[1]) for k, v in rec.items()}


def _usta_rows(year: int, code: str = STATE) -> list[dict]:
    rows = _load(DATA_DIR / f"ntrp_{code.lower()}_{year}.json", [])
    for r in rows:
        r["level"] = float(r["level"]) if r.get("level") else None
        # The USTA list prints a mid-season disqualification as type C with the DQ
        # date. Computer ratings are only ever dated 12/31, so show those as D.
        if r.get("rating_type") == "C" and r.get("rating_date") and not r["rating_date"].startswith("12/31"):
            r["rating_type"] = "D"
    return rows


_BUMP_SORT = {"up": 2, "lean_up": 1, "hold": 0, "lean_down": -1, "down": -2,
              "few_matches": -9, "unknown": -9}
def _chev(up: bool, color: str, label: str, n: int = 1) -> str:
    """S2 chevron (same shape as the Δ column's caret), in a fixed color; n=2 stacks two."""
    if n == 2:
        pts = ["2.5,7.5 7,3.5 11.5,7.5", "2.5,12.5 7,8.5 11.5,12.5"] if up else ["2.5,2.5 7,6.5 11.5,2.5", "2.5,7.5 7,11.5 11.5,7.5"]
    else:
        pts = ["2.5,10 7,6 11.5,10" if up else "2.5,5 7,9 11.5,5"]
    lines = "".join(f'<polyline points="{q}"/>' for q in pts)
    return (f'<svg class="bchev" viewBox="0 0 14 15" width="14" height="15" role="img" aria-label="{label}" '
            f'style="color:{color};vertical-align:middle"><g fill="none" stroke="currentColor" stroke-width="2.4" '
            f'stroke-linecap="round" stroke-linejoin="round">{lines}</g></svg>')


# Two levels (bump["levels"] == 2): double chevron.
_BUMP_MARK2 = {"up": (_chev(True, "#27500A", "Likely up two levels", 2), "bm"),
               "down": (_chev(False, "#791F1F", "Likely down two levels", 2), "bm")}
_BUMP_MARK = {"up": (_chev(True, "#27500A", "Likely up"), "bm"),
              "lean_up": (_chev(True, "#8fb36c", "Leaning up"), "bm"),
              "down": (_chev(False, "#791F1F", "Likely down"), "bm"),
              "lean_down": (_chev(False, "#c98b86", "Leaning down"), "bm")}


# Directory Bump cell: the year-end estimate, colored like the chevrons.
_BUMP_CLS = {"up": "bu", "lean_up": "blu", "lean_down": "bld", "down": "bd", "hold": "bh"}


def _bump_tip(b: dict) -> str:
    call = b.get("call", "unknown")
    if call in _BUMP_MARK or call == "hold":
        tip = f"{b.get('label')}: year-end estimate {b.get('estimate', 0):.2f} after {b.get('matches', 0)} matches"
        if "strikes" in b:
            tip += f", {b['strikes']} strike{'s' if b['strikes'] != 1 else ''}"
        return tip
    return b.get("label") or "No bump estimate"


def _spark_svg(pts: list, years: list[int], w: int, cls: str, letters: dict | None = None) -> str:
    """Step chart: each year's level held until the midpoint to the next year.
    letters: {year: rating type} so each label reads like the Bump card ("3.0s")."""
    letters = letters or {}
    lv = [v for _, v in pts]
    lo, hi = min(lv), max(lv)
    top, bot = 14, 14          # room for the value labels above and the years below
    ph = max(14, (hi - lo) * 20)   # 0.5 of level = 10px
    h = int(top + ph + bot)
    x0, x1 = 8, w - 8
    n = len(years)
    xs = {y: x0 + i * (x1 - x0) / max(1, n - 1) for i, y in enumerate(years)}
    off = (h - top - bot - (hi - lo) * 20) / 2
    yv = lambda v: top + off + (hi - v) * 20
    d, prev = [], None
    for y, v in pts:
        x, yy = xs[y], yv(v)
        if prev and prev[0] == y - 1:
            mx = (xs[prev[0]] + x) / 2
            d.append(f"H{mx:.1f}V{yy:.1f}H{x:.1f}")
        else:
            d.append(f"M{x:.1f},{yy:.1f}")
        prev = (y, v)
    cur = years[-1]
    dots = "".join(
        f'<circle cx="{xs[y]:.1f}" cy="{yv(v):.1f}" r="2.4" fill="{"#222" if y == cur else "#888"}"/>'
        f'<text x="{xs[y]:.1f}" y="{yv(v) - 5:.1f}" font-size="9" text-anchor="middle" fill="#666">{v:.1f}{(letters.get(y) or "").lower()}</text>'
        for y, v in pts)
    yl = "".join(f'<text x="{xs[y]:.1f}" y="{h - 2}" font-size="9.5" text-anchor="middle" fill="#888">’{str(y)[2:]}</text>'
                 for y in years)
    return (f'<svg class="{cls}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="Year-end USTA levels">'
            f'<path d="{"".join(d)}" fill="none" stroke="#888" stroke-width="1.6" stroke-linejoin="round"/>'
            f'{dots}{yl}</svg>')


def _history_card(info: dict) -> str:
    """Third header card: a tiny step chart of year-end USTA levels (design option H-C)."""
    cur = info.get("cur_year")
    known = [(y, float(v)) for y, v, _ in info.get("years") or [] if v is not None and (not cur or y <= cur)]
    if len(known) < 2:
        return ""
    years = list(range(known[0][0], (cur or known[-1][0]) + 1))
    tip = " · ".join(f"{y}: {v:.1f}{(' ' + t) if t else ''}" for y, v, t in info["years"]
                     if v is not None and y in years)
    letters = {y: t for y, v, t in info["years"] if v is not None and t}
    return (f'    <div class="card hcard" title="{_esc(tip)}"><div class="l">History</div>'
            f'{_spark_svg(known, years, 170, "sp-d", letters)}{_spark_svg(known, years, 140, "sp-m", letters)}</div>\n')


def _wtn_card(p: dict) -> str:
    """Player-page cards: WTN singles / doubles converted to NTRP, one card per format."""
    w = p.get("wtn")
    if not w:
        return ""
    out = []
    for f, lbl in (("singles", "Singles"), ("doubles", "Doubles")):
        x = w.get(f)
        if x:
            out.append(f'    <div class="card" title="USTA World Tennis Number ({f}) converted to the NTRP scale; '
                       f'confidence {x["confidence"]}%"><div class="l">{lbl}</div><div class="v">{x["ntrp"]:.2f}</div>'
                       f'<div class="s">WTN {x["wtn"]:.1f}</div></div>\n')
    return "".join(out)


def _wtn_cell_data(p) -> list | None:
    """[singles NTRP, WTN, confidence, doubles NTRP, WTN, confidence] or None."""
    w = (p or {}).get("wtn")
    if not w:
        return None
    out = []
    for f in ("singles", "doubles"):
        x = w.get(f) or {}
        out += [x.get("ntrp"), x.get("wtn"), x.get("confidence")]
    return out


def _bump_cell_data(b):
    """[symbol, css class, sort key, tooltip] for the directory, or None when
    there is no up/down prediction."""
    if not b:
        return None
    call = b.get("call", "unknown")
    if call == "hold":  # empty cell, but hovering shows the year-end estimate; sorts last
        return ["", "", None, _bump_tip(b)]
    if call not in _BUMP_MARK:  # too few matches, unknown: empty cell, no tooltip, sorts last
        return None
    sym, cls = (_BUMP_MARK2 if b.get("levels") == 2 and call in _BUMP_MARK2 else _BUMP_MARK)[call]
    # Category first, then the engine's signed margin past the level edge, so
    # descending runs strongest up -> most extreme down within each category.
    sort = _BUMP_SORT[call] * 10 + float(b.get("margin") or 0)
    return [sym, cls, round(sort, 4), _bump_tip(b)]


def _appeal_cell(a):
    """[arrow, close (0/1), explanation] for one A rating, or None."""
    if not a:
        return None
    return [{"up": "↑", "down": "↓"}.get(a["dir"], "?"), 1 if a["close"] else 0, a["why"]]


def _bump_est_data(b):
    """[year-end estimate, css class] for the directory's estimate column, or None."""
    call = (b or {}).get("call")
    if call not in _BUMP_CLS or b.get("estimate") is None:
        return None
    return [round(float(b["estimate"]), 2), _BUMP_CLS[call]]


def _appeal_dirs(by_year: dict, tl_id: str | None) -> dict[int, list]:
    """{year: [arrow, close, why]} for a player's appeals outside Nevada (Shirin, 2026-12-30: every appeal shows its
    direction). engine.appeals.appeal_guess decides; a manual fix wins."""
    out = {}
    for y, v in by_year.items():
        if v.get("rating_type") != "A" or v.get("level") is None:
            continue
        d = str(v.get("rating_date") or "")
        py = int(d[-4:]) if d[-4:].isdigit() else y - 1
        if v.get("appeal"):
            a = {"dir": v["appeal"], "close": False, "why": v.get("why", "")}
        else:
            prior = next((by_year[yy]["level"] for yy in sorted(by_year, reverse=True)
                          if yy <= py and by_year[yy].get("level") is not None), None)
            a = appeal_guess(v["level"], prior, py, tl_id)
        if a:
            out[y] = _appeal_cell(a)
    return out


def _with_appeals(info: dict, by_year: dict, tl_id: str | None) -> None:
    """A page's appeal arrows, the same fields Nevada's pages get."""
    aps = _appeal_dirs(by_year, tl_id)
    info["ap"] = {y: "u" if a[0] == "↑" else "d" for y, a in aps.items()}
    if info.get("cur_year") in aps:
        info["appeal"] = aps[info["cur_year"]]


def _appeal_row(lv: list, lt: list, dates: dict, tl_id: str | None) -> list:
    """A directory row's appeal cells, one per DIR_YEARS. ``dates``: {year: rating date} where a list gives one."""
    fix = _overrides_by_id().get(tl_id) or {}
    aps = _appeal_dirs({y: fix.get(str(y)) or {"level": lv[i], "rating_type": lt[i], "rating_date": dates.get(y)}
                        for i, y in enumerate(DIR_YEARS)}, tl_id) if "A" in lt else {}
    return [aps.get(y) for y in DIR_YEARS]


def _nv_bumps(players: list[dict], links: dict, usta: list[dict]) -> tuple[dict, dict]:
    """Bump calls for our NV players, using the USTA 2026 level when players.json has none,
    and {crawl person id: call} for crawled Nevada people outside players.json
    (men and everyone else on the NV list). Empty if engine.bump isn't available."""
    try:
        from engine.bump import compute_bumps
        from engine import ratings as R
    except ImportError:
        return {}, {}
    try:
        from engine.bump import CURRENT_RATING_YEAR as by
    except ImportError:
        by = YEAR_FROM
    # Bump starts from the level on the list of the year it forecasts (2027: the year-end 2026 list)
    rows = usta if by == YEAR_FROM else _usta_rows(by)
    by_par1 = {_par1(r.get("history_url")): r for r in rows if r.get("history_url")}
    level_by_id = {}
    for i, p in links.items():
        r = usta[i] if rows is usta else by_par1.get(_par1(usta[i].get("history_url")))
        if r and r.get("level") is not None:
            level_by_id[p["id"]] = format_ntrp(r.get("level"), r.get("rating_type"))
    copies = []
    for p in players:
        q = dict(p)
        if p.get("state") == STATE and p.get("id") in level_by_id:
            q["ntrp_rating"] = level_by_id[p["id"]]
        copies.append(q)
    calls = compute_bumps(copies, include_crawl=True)
    pbn = R._build_players_by_name(copies)
    core = {q["id"]: calls.get(k) for k, q in pbn.items() if q.get("id") in level_by_id}
    crawl = {k[4:]: c for k, c in calls.items() if k.startswith("tl::")}
    return core, crawl


_CRAWL: dict = {}
# crawl people not in YEAR_FROM's crawl: {cpid: (the newest other season they're in, person)}
_PAST_PEOPLE: dict[str, tuple] = {}
_LIST_PEOPLE: dict = {}  # TennisLink id -> person stub, for list-only pages (no crawled match)

# Player page folders (Shirin, 2026-12-03): Nevada players stay in players/nv/, the other Intermountain
# states get players/<st>/, and everyone else a folder per USTA section. A page id with a folder
# ("co/erin-smith") lives at players/<id>.html; a plain id is a Nevada page.
IM_AREAS = {"NEVADA": "nv", "UTAH": "ut", "IDAHO": "id", "COLORADO": "co", "MONTANA": "mt", "WYOMING": "wy"}
# site areas outside Intermountain whose year-end list (data/ntrp_<code>_<year>.json) places players: list code ->
# (crawl area, page folder). NorCal's list is "sf" and its pages live in players/norcal/ (the section folder).
LIST_AREAS = {"sf": ("NO. CALIFORNIA", "norcal"), "dc": ("WASHINGTON D.C.", "dc"), "md": ("MARYLAND", "md"),
              "va": ("VIRGINIA", "va")}
SECTION_SLUGS = {
    "USTA/CARIBBEAN": "caribbean", "USTA/EASTERN": "eastern", "USTA/FLORIDA": "florida", "USTA/HAWAII": "hawaii",
    "USTA/MID ATLANTIC": "midatlantic", "USTA/MIDDLE STATES": "middlestates", "USTA/MIDWEST": "midwest",
    "USTA/MISSOURI VALLEY": "movalley", "USTA/NEW ENGLAND": "newengland", "USTA/NO. CALIFORNIA": "norcal",
    "USTA/NORTHERN": "northern", "USTA/PACIFIC NW": "pnw", "USTA/SOUTHERN": "southern",
    "USTA/SO. CALIFORNIA": "socal", "USTA/SOUTHWEST": "southwest", "USTA/TEXAS": "texas",
}
# areas whose people the crawl only saw at playoffs (no league matches to read a section from)
AREA_SECTION_FIXED = {"FLORIDA": "florida", "HAWAII": "hawaii", "NORTHERN CONNECTICUT": "newengland"}
# Nationals team names start with the section (SoCal/Roberts/55&Over7.0W)
TEAM_PREFIX_FOLDER = {
    "southern": "southern", "norcal": "norcal", "eastern": "eastern", "socal": "socal", "midwest": "midwest",
    "pacificnorthwest": "pnw", "mid-atlantic": "midatlantic", "newengland": "newengland", "caribbean": "caribbean",
    "movalley": "movalley", "southwest": "southwest", "northern": "northern", "middlestates": "middlestates",
    "texas": "texas", "florida": "florida", "hawaii": "hawaii", "hawaiipacific": "hawaii",
    "utah": "ut", "colorado": "co", "idaho": "id", "nevada": "nv", "montana": "mt", "wyoming": "wy",
}


# Nationals team names the map above misses, by the spelling TennisLink printed ("MidAtlantic/Mitrovic/18&Over3.5W").
# Kept apart because they only place people who otherwise have no page (_section_of).
TEAM_PREFIX_LATE = {"midatlantic": "midatlantic", "pnw": "pnw", "pacificnorthest": "pnw"}


def _page_href(pid: str) -> str:
    """Site-root path of a player page id."""
    return f"players/{pid}.html" if "/" in pid else f"{PLAYER_DIR.as_posix()}/{pid}.html"


def _folder_planner(crawl: dict):
    """Returns folder(cpid) -> folder name, or None when we can't place the person (no page)."""
    from collections import Counter
    people, matches = crawl.get("people") or {}, crawl.get("matches") or {}
    by_area: dict[str, Counter] = defaultdict(Counter)
    for person in people.values():
        for mm in person.get("matches") or []:
            m = matches.get(mm[0])
            if m and m.get("kind") != "champ" and m.get("section"):
                by_area[person.get("area") or ""][m["section"]] += 1
    area_folder = dict(AREA_SECTION_FIXED)
    for area, c in by_area.items():
        if area in IM_AREAS or area in area_folder:
            continue
        sec = area if area in SECTION_SLUGS else c.most_common(1)[0][0]
        if sec in SECTION_SLUGS:
            area_folder[area] = SECTION_SLUGS[sec]
    for sec, slug in SECTION_SLUGS.items():
        area_folder.setdefault(sec, slug)
    # a TennisLink year-end list (an Intermountain state's, then NorCal's) wins over the crawl's area
    # Someone on two of DC's, Maryland's and Virginia's lists (teams cross the river) gets the page of the state they
    # live in, when that list has them; else the first list's.
    list_state: dict[str, str] = {}
    for code in list(IM_AREAS.values()) + list(LIST_AREAS):
        for f in sorted(DATA_DIR.glob(f"ntrp_{code}_*.json")):
            if re.match(r"ntrp_[a-z]{2}_\d{4}\.json$", f.name):
                for r in _load(f, []):
                    k = _par1(r.get("history_url"))
                    if k and code in LIST_AREAS and (r.get("state") or "").lower() == code \
                            and list_state.get(k) not in IM_AREAS.values():
                        list_state[k] = LIST_AREAS[code][1]
                    elif k and code in LIST_AREAS:
                        list_state.setdefault(k, LIST_AREAS[code][1])  # an Intermountain list wins
                    elif k:
                        list_state[k] = code

    def folder(cpid: str):
        person = people.get(cpid) or {}
        k = person.get("tl_pid") or _par1(person.get("history_url"))
        if k and k in list_state:
            return list_state[k]
        area = person.get("area") or ""
        if area in IM_AREAS:
            return IM_AREAS[area]
        if area in area_folder:
            return area_folder[area]
        votes: Counter = Counter()
        for mm in person.get("matches") or []:
            m = matches.get(mm[0]) or {}
            pre = re.sub(r"[^a-z\-]", "", str(m.get(mm[2]) or "").split("/")[0].lower()).replace("wildcard", "")
            f = TEAM_PREFIX_FOLDER.get(pre) or next((v for k2, v in TEAM_PREFIX_FOLDER.items()
                                                     if k2 in ("utah", "colorado", "idaho", "montana", "wyoming", "nevada") and pre.startswith(k2[:4])), None)
            if f:
                votes[f] += 1
        return votes.most_common(1)[0][0] if votes else None
    return folder


def _section_of(person: dict, matches: dict):
    """The section folder of someone _folder_planner can't place, from the teams they played for (Shirin,
    2026-12-23: Mesanie Lee, only ever seen at 2024 Nationals, had no page, so odds with her couldn't open
    Matchups). A section championship's area is that section; at Nationals the team's name starts with it.
    None when the team only says Intermountain (no one state) or is named some other way."""
    from collections import Counter
    slug = SECTION_SLUGS.get(f"USTA/{person.get('area') or ''}")
    if slug:
        return slug
    votes: Counter = Counter()
    for mm in person.get("matches") or []:
        pre = str((matches.get(mm[0]) or {}).get(mm[2]) or "").split("/")[0].strip().lower()
        if pre in TEAM_PREFIX_LATE:
            votes[TEAM_PREFIX_LATE[pre]] += 1
    return votes.most_common(1)[0][0] if votes else None


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _guess_gender(hist: list[dict]):
    """F/M from the player's women's or men's leagues; None when they only play mixed (no guess)."""
    txt = " ".join(r.get("league_full", "") + " " + r.get("flight", "") for r in hist).upper()
    w = len(re.findall(r"WOMEN|LADIES|\d\.\dW\b|- W\d", txt))
    m = len(re.findall(r"(?<!WO)MEN\b|\d\.\dM\b|- M\d", txt))
    return "F" if w > m else "M" if m > w else None


def _people_near_state(crawl: dict, year: int, code: str = "nv") -> set:
    """Crawl people who get a page in this state's directory: everyone in the
    state's own crawl file for the year (its players, their teammates and
    everyone in those teams' matches), or everyone when the year has no
    per-state files. Other states' whole leagues (Utah, Idaho, ...) stay out:
    a page for each of those would push the site past GitHub Pages' 1 GB limit."""
    from engine.crawl_events import crawl_dir
    f = crawl_dir(year) / f"{code}.json"
    if not f.exists():
        return set((crawl.get("people") or {}))
    return set(json.loads(f.read_text()).get("people") or {})


def _plan_pages(players: list[dict], db: list[dict], histories: dict, pit):
    """Which player pages to write and where each history comes from.
    Returns ({page id: {p, hist, pit, info?}}, {crawl person id: page id}).

    With the TennisLink team crawl on disk (data/tl_team_matches_<year>.json),
    every person in Nevada's crawl file with at least one match gets a page
    built from the crawl (other states' crawl files add opponents' data, not pages).
    Core players keep their players.json id; others get a name slug (plus the
    area outside Nevada). Core players the crawl doesn't cover keep their
    standings history."""
    global _CRAWL
    from engine.crawl_events import load_crawl
    from engine.crawl_history import TimelinePit, crawl_histories, load_timelines, person_player_keys
    _CRAWL = load_crawl(YEAR_FROM) or {}
    _PAST_PEOPLE.clear()
    planners: dict[int, object] = {}
    crawls = {YEAR_FROM: _CRAWL}
    pages: dict[str, dict] = {}
    pid_page: dict[str, str] = {}
    c_hist, c_tl, core_of = {}, {}, {}
    if _CRAWL:
        c_tl = load_timelines(players, _CRAWL)
        c_hist = crawl_histories(_CRAWL, c_tl, _with_mxq(_line_timelines(players, YEAR_FROM, _CRAWL)),
                                 _line_timelines(players, YEAR_FROM, _CRAWL, singles=True))
        # Earlier seasons' crawls add those years' matches to the same people
        # (TennisLink person ids are stable across years), so a page shows
        # every crawled season and the Year filter appears (Shirin, 2026-11-30).
        # A season after YEAR_FROM goes first, so someone who sat out YEAR_FROM is placed by their newest season.
        for y in _later_seasons() + list(range(YEAR_FROM - 1, CRAWL_FIRST_YEAR - 1, -1)):
            old_c = load_crawl(y)
            if not old_c:
                continue
            crawls[y] = old_c
            o_tl = load_timelines(players, old_c)
            o_hist = crawl_histories(old_c, o_tl, _with_mxq(_line_timelines(players, y, old_c)),
                                     _line_timelines(players, y, old_c, singles=True))
            planners[y] = _folder_planner(old_c)
            for cpid, rows in o_hist.items():
                if cpid not in c_hist:
                    # Played in an earlier season but not this one: still gets a page
                    # and a search entry from the newest season she played (Shirin,
                    # 2026-12-03: "If we have someone at all they need to be searchable
                    # with a page"; Tamara Vargas played 2024-25, not 2026).
                    if cpid in (old_c.get("people") or {}):
                        c_hist[cpid] = list(rows)
                        if cpid in o_tl:
                            c_tl[cpid] = o_tl[cpid]
                        _PAST_PEOPLE[cpid] = (y, old_c["people"][cpid])
                    continue
                seen = {(r["mid"], r["line"]) for r in c_hist[cpid]}
                more = [r for r in rows if (r["mid"], r["line"]) not in seen]
                c_hist[cpid] = c_hist[cpid] + more if y > YEAR_FROM else more + c_hist[cpid]  # oldest first
                if cpid in o_tl:
                    c_tl[cpid] = {**o_tl[cpid], **(c_tl.get(cpid) or {})}
        core = person_player_keys(players, _CRAWL)
        for y in _later_seasons():  # core players who sat out YEAR_FROM and are back
            core.update({c: p for c, p in person_player_keys(players, crawls[y]).items()
                         if c not in core and c not in (_CRAWL.get("people") or {})})
        for cpid, p in core.items():
            if p.get("state") == STATE and p.get("id") and cpid in c_hist:
                # same-name people can map to one core player: keep the busiest
                cur = core_of.get(p["id"])
                if not cur or len(c_hist[cpid]) > len(c_hist[cur]):
                    core_of[p["id"]] = cpid
    for p in db:
        cpid = core_of.get(p["id"])
        if cpid:
            pages[p["id"]] = {"p": p, "hist": c_hist[cpid], "pit": TimelinePit(c_tl.get(cpid))}
            pid_page[cpid] = p["id"]
        elif histories.get(_nkey(p["name"])):
            pages[p["id"]] = {"p": p, "hist": histories[_nkey(p["name"])], "pit": pit}
    shiq = display_crawl_people(load_crawl_people(DATA_DIR))
    # Out-of-state players.json players (Utah, Idaho, Colorado) get a name-slug page here, so their
    # shIQ comes from players.json, not the crawl-only file (Shirin, 2026-12-02: Jen Solomon had none)
    core_by_cpid = person_player_keys(players, _CRAWL) if _CRAWL else {}
    newest = _newest_lists()
    # Every crawled person gets a page (all supported states, plus the
    # out-of-state teams they met). The site is served from Cloudflare R2, which
    # has no size or file-count cap. Without ALL_STATES only Nevada's crawl
    # gets pages, to fit GitHub Pages' 1 GB limit.
    folder_of = _folder_planner(_CRAWL)
    near = set(c_hist) if ALL_STATES else _people_near_state(_CRAWL, YEAR_FROM, STATE.lower())
    if not ALL_STATES:
        near |= {c for c, (y, _) in _PAST_PEOPLE.items() if planners[y](c) == STATE.lower()}
    unplaced = []

    def add_page(cpid: str, person: dict, fold: str) -> None:
        area = person.get("area") or ""
        base = _slug(person["name"]) if fold == STATE.lower() else f"{fold}/{_slug(person['name'])}"
        pg, k = base, 2
        while pg in pages:
            pg, k = f"{base}-{k}", k + 1
        sq = shiq.get(cpid) or {}
        if sq.get("shiq") is None and cpid in core_by_cpid:
            cp = core_by_cpid[cpid]
            sq = {"shiq": cp.get("global_rating"), "shiq_singles": cp.get("shiq_singles") if cp.get("shiq_singles_matches") else None}
        nm = person["name"]
        nl0 = newest.get(person.get("tl_pid") or cpid) or {}
        if nm.isupper() and nl0.get("name"):
            nm = nl0["name"]  # some crawled rosters are in capitals: take the year-end list's spelling
        p = {"name": nm, "id": pg, "global_rating": sq.get("shiq"),
             "shiq_singles": sq.get("shiq_singles"), "ntrp_rating": person.get("level")}
        info = {"city": (person.get("city") or "").title() or None,
                "state": "NV" if area == "NEVADA" else area.title(),
                "gender": _guess_gender(c_hist[cpid]),
                "tl_pid": person.get("tl_pid") or _par1(person.get("history_url"))}
        lv = re.match(r"(\d\.\d)\s*([A-Z])?", person.get("level") or "")
        if lv:
            info.update(level=lv.group(1), rating_type=lv.group(2))
        # the newest year-end list of the player's state wins over the level the crawl saw
        # (Shirin, 2026-12-02: Jen Solomon showed 2.5 C, her 2027 list level is 3.0 C)
        nl = newest.get(person.get("tl_pid") or cpid)
        if nl:
            info.update(level=nl["level"], rating_type=nl.get("rating_type"), rating_date=nl.get("rating_date"))
            if nl.get("gender") in ("F", "M"):
                info["gender"] = nl["gender"]  # the year-end list knows; team names only hint (Tim Bavaro, mixed-only, showed Woman)
        by_year = _crawl_page_years(_par1(person.get("history_url")) or person.get("tl_pid"), nl, nm,
                                    _area_first_year(area))
        if any(v.get("level") is not None for v in by_year.values()):
            info["years"] = [(y, by_year[y].get("level"), by_year[y].get("rating_type")) for y in DIR_YEARS]
            info["dq"] = _mid_steps(by_year, _par1(person.get("history_url")) or person.get("tl_pid"), _area_first_year(area))
            info["cur_year"] = max(y for y, v in by_year.items() if v.get("level") is not None)
            _with_appeals(info, by_year, _par1(person.get("history_url")) or person.get("tl_pid"))
        pages[pg] = {"p": p, "hist": c_hist[cpid], "pit": TimelinePit(c_tl.get(cpid)), "info": info}
        pid_page[cpid] = pg

    for cpid in sorted(c_hist):
        if cpid in pid_page or cpid not in near:
            continue
        if cpid in _PAST_PEOPLE:
            py, person = _PAST_PEOPLE[cpid]
            fold = planners[py](cpid)
        else:
            py, person, fold = YEAR_FROM, _CRAWL["people"][cpid], folder_of(cpid)
        if fold:
            add_page(cpid, person, fold)
        else:
            unplaced.append((cpid, py, person))
    _plan_list_pages(db, pages, pid_page, newest, shiq)
    if ALL_STATES:
        # Then the people the crawl's area can't place, by the section their team played for (_section_of).
        # Last, so no page already planned changes its address, and never someone who is really a player with a
        # page under another crawl id (those fold into that page). The NV-only build leaves them out, for size.
        page_cpid = {pg: c for c, pg in pid_page.items()}
        folded = _crawl_aliases(crawls, pages, page_cpid, _people_genders(crawls))
        n = 0
        for cpid, py, person in sorted(unplaced, key=lambda u: (-len(c_hist[u[0]]), u[0])):
            fold = None if cpid in folded else _section_of(person, crawls[py].get("matches") or {})
            # Not placed, or the section already has a page under that name (most often the same person under another
            # crawl id, but a name alone doesn't prove it): no page, the name stays plain text (Shirin, 2026-12-03)
            if fold and f"{fold}/{_slug(person['name'])}" not in pages:
                add_page(cpid, person, fold)
                n += 1
        print(f"  [pages] {n} players placed by their team's section; {len(unplaced) - n} still without a page")
    return pages, pid_page


def _plan_list_pages(db: list, pages: dict, pid_page: dict, newest: dict, shiq: dict) -> None:
    """Pages for people on a state's year-end list who never played a crawled match, e.g. a new self-rate
    registering for 2027 (Shirin, 2026-12-16: Prakash Holalkere showed a bare "4.0" with no page on Whitney's
    2027 roster; "If we have someone at all they need to be searchable with a page", 2026-12-03). The page id is
    keyed by the TennisLink id, which is what a crawl person id is, so registration rosters link to it too.
    Nevada always; the other Intermountain states in the all-states build."""
    from engine.crawl_history import TimelinePit
    _LIST_PEOPLE.clear()
    have = set(pid_page)
    for p in db:
        if p.get("id") in pages:
            k = _par1(p.get("history_url"))
            if k:
                have.add(k)
    codes = [c for c in list(IM_AREAS.values()) + list(LIST_AREAS) if ALL_STATES or c == STATE.lower()]
    area_of = {c: a for a, c in IM_AREAS.items()} | {c: v[0] for c, v in LIST_AREAS.items()}
    lists = {c: {y: {_par1(r.get("history_url")): r for r in _load(DATA_DIR / f"ntrp_{c}_{y}.json", [])}
                 for y in (YEAR_FROM, YEAR_TO)} for c in codes}
    n = 0
    for code in codes:
        seen: set = set()
        for year in (YEAR_TO, YEAR_FROM):
            for r in _load(DATA_DIR / f"ntrp_{code}_{year}.json", []):
                k = _par1(r.get("history_url"))
                if not k or k in have or k in seen or not r.get("name"):
                    continue
                seen.add(k)
                nl = newest.get(k) or r
                if not nl.get("level"):
                    continue  # on the list with no level: nothing to show yet
                base = _slug(r["name"]) if code == STATE.lower() else f"{LIST_AREAS.get(code, ('', code))[1]}/{_slug(r['name'])}"
                pg, i = base, 2
                while pg in pages:
                    pg, i = f"{base}-{i}", i + 1
                sq = shiq.get(k) or {}
                p = {"name": _nc(r["name"]), "id": pg, "global_rating": sq.get("shiq"),
                     "shiq_singles": sq.get("shiq_singles"),
                     "ntrp_rating": f"{nl['level']} {nl.get('rating_type') or ''}".strip(),
                     "history_url": r.get("history_url")}
                info = {"city": (r.get("city") or "").title() or None, "state": code.upper(),
                        "gender": nl.get("gender") if nl.get("gender") in ("F", "M") else (r.get("gender") or "F"),
                        "level": nl["level"], "rating_type": nl.get("rating_type"),
                        "rating_date": nl.get("rating_date")}
                by_year = _crawl_page_years(k, nl, r["name"], _area_first_year(
                    area_of.get(code, "")))
                # every year-end list they're on is that year's level (Prakash: S 5/13/2025, on the 2027 list)
                for ly in (YEAR_FROM, YEAR_TO):
                    lr = lists[code][ly].get(k)
                    if lr and lr.get("level"):
                        by_year[ly] = {"level": lr["level"], "rating_type": lr.get("rating_type"), "rating_date": lr.get("rating_date")}
                if any(v.get("level") is not None for v in by_year.values()):
                    info["years"] = [(y, by_year[y].get("level"), by_year[y].get("rating_type")) for y in DIR_YEARS]
                    info["dq"] = _mid_steps(by_year, k, _area_first_year(area_of.get(code, "")))
                    info["cur_year"] = max(y for y, v in by_year.items() if v.get("level") is not None)
                    _with_appeals(info, by_year, k)
                pages[pg] = {"p": p, "hist": [], "pit": TimelinePit(None), "info": info}
                pid_page[k] = pg
                _LIST_PEOPLE[k] = {"name": r["name"], "tl_pid": k, "history_url": r.get("history_url"),
                                   "area": area_of.get(code, "")}
                have.add(k)
                n += 1
    print(f"  [pages] {n} list-only players (on a year-end list, no crawled match) get a page")


@functools.lru_cache(maxsize=None)
def _manual_history() -> dict:
    """Season levels Shirin looked up by hand, keyed by TennisLink player id (data/manual_rating_history.json)."""
    return {k: v for k, v in _load(DATA_DIR / "manual_rating_history.json", {}).items() if not k.startswith("_")}


@functools.lru_cache(maxsize=None)
def _overrides_by_id() -> dict:
    return _load(DATA_DIR / "rating_overrides.json", {}).get("_by_id") or {}


def _dq_not_rating(year: int) -> set:
    """TennisLink ids whose (DQ) that season wasn't about their rating, so it makes no D (Shirin, 2026-12-29: Kelly
    Wilcox played on two teams in one league)."""
    return {k for k, v in (_load(DATA_DIR / "rating_overrides.json", {}).get("_dq_not_rating") or {}).items()
            if str(year) in v}


@functools.lru_cache(maxsize=None)
def _as_rated(year: int) -> dict[str, dict]:
    """{TennisLink id: list row} for players whose rating that season, on its list or the next one's, is an appeal or a
    self-rate. The next list has it when they got no year-end rating, or when it's the only one we have (Virginia)."""
    out = {}
    for y in (year + 1, year):
        for f in sorted(DATA_DIR.glob(f"ntrp_*_{y}.json")):
            rows = _load(f, [])
            for r in rows if isinstance(rows, list) else []:  # ntrp_shifted_<year>.json is a summary, not a list
                d = str(r.get("rating_date") or "")
                if d == f"12/31/{year}" or y > year and not d.endswith(f"/{year}"):
                    continue  # next season's rating: NorCal's and the Mid-Atlantic's lists were read after year-end
                if r.get("rating_type") in ("A", "S") and r.get("level") and (k := _par1(r.get("history_url"))):
                    out[k] = r
    return out


def _dq_rated(year: int) -> set:
    """TennisLink ids whose (DQ) that season makes a D. Someone USTA's list still shows as an S or A wasn't moved up by
    it: they had re-rated and were marked on a team that was now too low (Shirin, 2026-12-30: Adam Walter)."""
    return _dq_marked(year) - _dq_not_rating(year) - (set(_as_rated(year)) if year == YEAR_FROM else set())


def _dq_steps(by_year: dict) -> dict[int, list]:
    """{year: [level, letter, how far into the year]} for a season with a confirmed mid-season disqualification: the
    rating before the D and when it came ("from" and "changed" in data/rating_overrides.json). The ratings chart shows
    both, 2.5s then 3.0d (Shirin, 2026-12-28). Matches keep the D all year: it applies retroactively. A presumed D
    without "from" gets no step, since some are appeals. A fix can give an S or A a "from" too."""
    out = {}
    for y, v in by_year.items():
        f = v.get("from") or {}
        if v.get("rating_type") not in ("D", "S", "A") or f.get("level") is None:
            continue
        md = re.match(r"(\d{1,2})/(?:(\d{1,2})/)?\d{4}$", str(v.get("changed") or ""))
        at = (int(md.group(1)) - 1 + (int(md.group(2)) / 31 if md.group(2) else .5)) / 12 if md else .5
        out[y] = [float(f["level"]), f.get("rating_type") or "", round(at, 2)]
    return out


def _flight_limit(m: dict) -> tuple[str, float] | None:
    """("pair", 6.0) when a flight caps two partners' ratings together (mixed, Combo, 55+), ("player", 3.0) when it caps
    each one's; None when it names no single level or lets higher players in ("2.5+", "5.0 & above", Flex, Tri-Level)."""
    fl, lg = str(m.get("flight") or ""), str(m.get("league") or "")
    if re.search(r"\d\.[05]\s*(?:wo)?(?:men)?'?s?\s*\+|\d\.[05]\s*(?:& above|plus)|flex|tri-?level|does not affect", f"{lg} {fl}", re.I):
        return None
    for txt in (fl, lg):
        lv = {float(x) for x in re.findall(r"(?<![\d.])(10\.0|[1-9]\.[05])(?!\d)", txt)}
        if len(lv) == 1:
            x = lv.pop()
            both = x >= 5.5 or x == 5.0 and re.search(r"mix|combo|mx|\b[cm][mw]\d|\bx\b", f"{fl} {lg}", re.I)
            return ("pair" if both else "player"), x
        if lv:
            return None
    return None


@functools.lru_cache(maxsize=None)
def _proven_lower(year: int) -> dict[str, tuple[float, tuple]]:
    """{TennisLink id: (level, date of the last match that needs it)}: see _limit_proofs."""
    return _limit_proofs(year)[0]


@functools.lru_cache(maxsize=None)
def _limit_proofs(year: int) -> tuple[dict, dict]:
    """({TennisLink id: (level, date of the last match that needs it)}, {id: date of the first match their roster's
    level was too high for}) for players on that season's lists as an A or S. The first dict is those who
    played matches their listed rating would have made illegal: on a team below it, or with a partner who put the pair
    over the flight's limit. TennisLink marks those, so an unmarked one means the player still held the lower rating
    (Shirin, 2027-01-01: Freddie Provenzano, a 3.0 S, played 6.0 mixed with a 3.5 C all spring, so he was a 2.5 then).
    The partner must hold a computer rating from before the season, which can't have moved. TennisLink does miss a
    match now and then, so one match alone counts only when a roster shows the lower level too. The second dict is
    players whose roster keeps a higher level than the list: they'd been lowered by that match (Joseph Hicks, 3.5 on
    the roster of a 5.5 mixed team, played with a 2.5)."""
    from engine.crawl_events import load_crawl
    from engine.crawl_history import norm_name
    crawl = load_crawl(year) or {}
    ms, teams, people = crawl.get("matches") or {}, crawl.get("teams") or {}, crawl.get("people") or {}
    rated = _as_rated(year)
    moved = set(rated) | _dq_marked(year) | set(_mid_season_rows(year)) | {
        k for k, v in _overrides_by_id().items() if str(year) in v}
    pid = {c: p.get("tl_pid") or _par1(p.get("history_url")) or c for c, p in people.items() if not p.get("folded")}
    need = {mid for c, k in pid.items() if k in rated for mid, _, _ in people[c].get("matches") or []}
    on: dict = {}
    for c, k in pid.items():
        for mid, line, side in people[c].get("matches") or []:
            if mid in need:
                on.setdefault((mid, line, side), {})[k] = norm_name(people[c].get("name"))
    rosters: dict = {}

    def roster_level(m, side, name):
        t = next((t for t in m.get("teams") or [] if (teams.get(t) or {}).get("name") == m.get(side)), None)
        if t and t not in rosters:
            rosters[t] = {norm_name(r.get("name")): r.get("ntrp") for r in teams[t].get("roster") or []}
        try:
            return float((rosters.get(t) or {}).get(name) or 0)
        except ValueError:
            return 0.0

    hits: dict = {}
    dropped: dict = {}
    for (mid, line, side), ps in on.items():
        m = ms.get(mid) or {}
        d, lim = _mdy_key(m.get("date")), _flight_limit(m)
        if not d or d[0] != year or not lim or any(ln.get("marks") for ln in m.get("lines") or [] if ln.get("line") == line):
            continue
        for k, nm in ps.items():
            if k not in rated:
                continue
            top, own = lim[1], roster_level(m, side, nm)
            if own > float(rated[k]["level"]):
                mates = [roster_level(m, side, n) for q, n in ps.items() if q != k] if lim[0] == "pair" else []
                if own + sum(mates) > top and (lim[0] == "player" or len(mates) == 1 and mates[0]):
                    dropped[k] = min(dropped.get(k, d), d)
            if lim[0] == "pair":
                mate = [(q, n) for q, n in ps.items() if q != k]
                lv = roster_level(m, side, mate[0][1]) if len(mate) == 1 and mate[0][0] not in moved else 0
                if not lv:
                    continue
                top -= lv
            if 2.0 <= top < float(rated[k]["level"]):
                hits.setdefault(k, []).append((d, top, 0 < own <= top))
    return {k: (min(h[1] for h in hs), max(h[0] for h in hs)) for k, hs in hits.items()
            if len({h[0] for h in hs}) > 1 or hs[0][2]}, dropped


@functools.lru_cache(maxsize=None)
def _as_steps(year: int) -> dict[str, list]:
    """{TennisLink id: [level before, "S" or "", how far into the year, level after, "A" or "S"]}: _as_changes for the
    ratings chart."""
    return {k: [lv, lt, round((d[1] - 1 + d[2] / 31) / 12, 2), new, t] for k, (lv, lt, d, _, new, t) in _as_changes(year).items()}


@functools.lru_cache(maxsize=None)
def _as_changes(year: int) -> dict[str, tuple]:
    """{TennisLink id: (level before, "S" or "", date of the change, whether they still held the old level that day,
    level after, "A" or "S")} for players whose list rating is an appeal or a self-rate and who played matches that
    season at another level first (Shirin, 2026-12-30: show it on the ratings chart). A roster keeps the level a player
    joined it with, and for computer ratings it always equals the list's, so another level is one they really held. For
    someone marked (DQ), the rating's date is the change: they were still on a roster they had joined at the old level.
    For others, the change shows at a rating date inside their season, else at their first match on a roster with the
    new level, else after their last match at the old one. Rosters read later can show only the new level, and the
    list's date can be the first self-rate's, so matches that only the lower rating allows count too, and the change
    never comes before the last of them (_limit_proofs). A roster level above the list's is a rating that was lowered:
    that came by the first match it was too high for, even before they played (Shirin, 2027-01-01: Joseph Hicks had "no
    sign on his profile page of having been a 3.5")."""
    from engine.crawl_events import load_crawl
    crawl = load_crawl(year) or {}
    ms, teams = crawl.get("matches") or {}, crawl.get("teams") or {}
    rated, tagged, (proven, dropped) = _as_rated(year), _dq_marked(year), _limit_proofs(year)
    out = {}
    for p in (crawl.get("people") or {}).values():
        k = p.get("tl_pid") or _par1(p.get("history_url"))
        r = rated.get(k)
        if not r or p.get("folded"):
            continue
        new, old, now = float(r["level"]), [], []
        for mid, _, side in p.get("matches") or []:
            m = ms.get(mid) or {}
            d = _mdy_key(m.get("date"))
            t = next((teams[t] for t in m.get("teams") or [] if (teams.get(t) or {}).get("name") == m.get(side)), None)
            if not d or d[0] != year or not t:
                continue
            try:
                lv = next((float(x.get("ntrp") or 0) for x in t.get("roster") or [] if x.get("name") == p.get("name")), 0)
            except ValueError:
                continue
            if lv:
                (now if lv == new else old).append((d, lv))
        low, until = proven.get(k) or (None, None)
        rd = _mdy_key(r.get("rating_date"))
        rd = rd if rd and rd[0] == year else None
        # only a self-rated player can self-rate again mid-season, so an S was an S before it too
        before = "S" if r["rating_type"] == "S" else ""
        if not old and low:  # no roster shows the old level
            late = rd and rd > until
            out[k] = (low, before, rd if late else until, not late, new, r["rating_type"])
        if not old:
            continue
        old.sort()
        d0, last, first = old[0][0], old[-1][0], min(now)[0] if now else None
        high = old[0][1] > new
        if first and first <= d0 and not low and not (high and rd):
            continue  # already at the new level when the older roster played
        still = False  # the old level counts on the day of the change itself
        if rd and (k in tagged or d0 < rd and (not first or rd <= first)):
            at = rd
        elif first:
            at = first
        elif rd and not low and not high:
            continue  # the new rating came before they played
        else:
            at, still = last, True
        if until and k not in tagged and until >= at:
            at, still = until, True
        by = (first if first and first <= d0 else dropped.get(k)) if high else None
        if by and by <= at:
            at, still = (rd if rd and rd <= by else by), False
        out[k] = (old[0][1], before, at, still, new, r["rating_type"])
    return out


@functools.lru_cache(maxsize=None)
def _held_changes(year: int) -> dict[str, tuple]:
    """_as_changes, with the hand-written S and A fixes in place of ours ("changed" is their last match at the old
    level). D's aren't here: a D counts all year."""
    out = dict(_as_changes(year)) if year == YEAR_FROM else {}
    for k, ys in _overrides_by_id().items():
        if not (v := ys.get(str(year))):
            continue
        out.pop(k, None)
        d, f = _mdy_key(v.get("changed")), v.get("from") or {}
        if v.get("rating_type") in ("S", "A") and d and f.get("level") is not None:
            out[k] = (float(f["level"]), f.get("rating_type") or "", d, True, float(v["level"]), v["rating_type"])
    return out


def rating_held(tl_id: str | None, day: str, year: int) -> str:
    """"2.5s": the rating an appealed or self-rated player held on a match's date, when it changed that season; "" for
    everyone else. Match rows show it (Shirin, 2027-01-01: Leigh Capshaw was a 2.5 in the matches we showed as 3.0)."""
    c, d = _held_changes(year).get(tl_id or ""), _mdy_key(day)
    if not c or not d:
        return ""
    lv, lt, at, still, new, t = c
    return f"{lv:.1f}{lt.lower()}" if d < at or still and d == at else f"{new:.1f}{t.lower()}"


def _mid_steps(by_year: dict, tl_id: str | None, first_year: int = YEAR_FROM + 1) -> dict[int, list]:
    """The mid-season changes the ratings chart shows: appeals and self-rates (_as_steps), then D's (_dq_steps)."""
    fixed = _overrides_by_id().get(tl_id) or {}
    st = _as_steps(YEAR_FROM).get(tl_id)
    v = by_year.get(YEAR_FROM) or {}
    out = {YEAR_FROM: st} if st and v.get("level") is not None and v.get("rating_type") != "D" \
        and str(YEAR_FROM) not in fixed else {}
    for y in by_year:
        if d := _d_start(y, by_year[y], tl_id):
            # no rating in the earlier seasons we cover: they had self-rated (Shirin, 2026-12-30)
            new = first_year < y and all((by_year[p] or {}).get("level") is None for p in by_year if p < y)
            out[y] = [d[0], "S" if new else "", d[2]]
    return {**out, **_dq_steps(by_year)}


@functools.lru_cache(maxsize=None)
def _dq_before(year: int) -> dict[str, tuple[list, float, float | None]]:
    """{TennisLink id: (their roster levels that season in match order, the lowest single-level flight they were
    tagged (DQ) on or else played, how far into the year the rating changed)} for that season's rating D's: a (DQ) tag
    or a computer rating dated mid-season."""
    from engine.crawl_events import dq_names, load_crawl
    from engine.crawl_history import norm_name
    dated, out = _mid_season_c(year), {}
    ids = (_dq_rated(year)) | set(dated)
    crawl = (load_crawl(year) or {}) if ids else {}
    ms, teams, rows = crawl.get("matches") or {}, crawl.get("teams") or {}, {}
    for p in (crawl.get("people") or {}).values():
        k = p.get("tl_pid") or _par1(p.get("history_url"))
        if k not in ids:
            continue
        nm = norm_name(p.get("name"))
        for mid, line, side in p.get("matches") or []:
            m = ms.get(mid) or {}
            d = _mdy_key(m.get("date"))
            if not d or d[0] != year:
                continue
            t = next((teams[t] for t in m.get("teams") or [] if (teams.get(t) or {}).get("name") == m.get(side)), {})
            try:
                lv = next((float(x.get("ntrp") or 0) for x in t.get("roster") or [] if norm_name(x.get("name")) == nm), 0)
            except ValueError:
                lv = 0
            fl = m.get("flight") or ""
            one = re.findall(r"\b[1-7]\.[05](?!\d)", fl)
            one = float(one[0]) if len(one) == 1 and not re.search(r"mixed|combo|tri-?level", f"{m.get('league')} {fl}", re.I) else 0
            tag = any(nm in map(norm_name, dq_names(ln)) for ln in m.get("lines") or [] if ln.get("line") == line)
            rows.setdefault(k, []).append((d, lv, one, tag))
    when = {k: _mdy_key(r["rating_date"]) for k, r in _mid_season_rows(year).items()}
    for k, rs in rows.items():
        rs.sort()
        tags = [r for r in rs if r[3]]
        d = when.get(k) or (tags[-1][0] if tags else None)
        fl = [r[2] for r in tags or rs if r[2]]
        out[k] = ([r[1] for r in rs if r[1]], min(fl, default=0.0), round((d[1] - 1 + d[2] / 31) / 12, 2) if d else None)
    return out


def _d_start(year: int, v: dict, tl_id: str | None) -> list | None:
    """[level before, "", how far into the year] for a D with no hand-written "from" (Shirin, 2026-12-30: "Somebody
    should always have their starting point before the D"). The level before is the first lower one a roster of that
    season shows; rosters read after the DQ may only show the new one, and then it's the level of the team they were
    disqualified from. TennisLink doesn't keep the letter, so it is blank here. A presumed D (no tag, no date) has no step."""
    if v.get("rating_type") != "D" or v.get("level") is None or not CRAWL_FIRST_YEAR <= year <= YEAR_FROM or not tl_id:
        return None
    rosters, flight, at = _dq_before(year).get(tl_id) or ([], 0.0, None)
    was = next((x for x in rosters if x < float(v["level"])), 0) or (flight if flight < float(v["level"]) else 0)
    return [was, "", at if at is not None else .5] if was else None


def _fill_manual(by_year: dict, tl_id: str | None) -> None:
    """Blank seasons take the hand-looked-up level (no letter); seasons we already know keep theirs."""
    for ys, lvl in ((_manual_history().get(tl_id) or {}).get("years") or {}).items():
        y = int(ys)
        if y in by_year and (by_year[y] or {}).get("level") is None and lvl is not None:
            by_year[y] = {"level": str(lvl)}


@functools.lru_cache(maxsize=None)
def _dq_marked(year: int) -> frozenset:
    """TennisLink ids of the players a scorecard of that season marks (DQ) or (DQ)*. A bare * is not a DQ."""
    from engine.crawl_events import dq_names, load_crawl
    from engine.crawl_history import norm_name
    crawl = load_crawl(year) or {}
    on = {(mid, ln.get("line")): {norm_name(n) for n in names} for mid, m in (crawl.get("matches") or {}).items()
          for ln in m.get("lines") or [] if (names := dq_names(ln))}
    return frozenset(pid for p in (crawl.get("people") or {}).values() if on
                     for mid, line, _ in p.get("matches") or [] if norm_name(p.get("name")) in on.get((mid, line), ())
                     if (pid := p.get("tl_pid") or _par1(p.get("history_url"))))


@functools.lru_cache(maxsize=None)
def _dq_team_level(year: int) -> dict[str, tuple[float, float]]:
    """{TennisLink id: (the highest single-level flight the player was tagged (DQ) on that season, their highest
    level on any of that season's rosters)}. Mixed, combo and Tri-Level flights say nothing about one player's
    level, so they are left out."""
    from engine.crawl_events import dq_names, load_crawl
    from engine.crawl_history import norm_name
    crawl, out = load_crawl(year) or {}, {}
    marked, ms = _dq_marked(year), crawl.get("matches") or {}
    for p in (crawl.get("people") or {}).values() if marked else ():
        pid = p.get("tl_pid") or _par1(p.get("history_url"))
        if pid not in marked:
            continue
        for mid, line, _ in p.get("matches") or []:
            m = ms.get(mid) or {}
            fl = m.get("flight") or ""
            lv = re.findall(r"\b[1-7]\.[05](?!\d)", fl)
            if len(lv) == 1 and not re.search(r"mixed|combo|tri-?level", f"{m.get('league')} {fl}", re.I) and any(
                    norm_name(p.get("name")) in map(norm_name, dq_names(ln))
                    for ln in m.get("lines") or [] if ln.get("line") == line):
                out[pid] = (max(out.get(pid, (0.0,))[0], float(lv[0])), 0.0)
        if pid in out:
            nm = norm_name(p.get("name"))
            out[pid] = (out[pid][0], max((float(r["ntrp"]) for t in p.get("teams") or []
                                          for r in ((crawl.get("teams") or {}).get(t) or {}).get("roster") or []
                                          if r.get("ntrp") and norm_name(r.get("name")) == nm), default=0.0))
    return out


def _dq_seasons(tl_id: str | None, level) -> dict[int, float]:
    """{year: level} for the seasons a (DQ) tag makes a D (Shirin, 2026-12-28: "When somebody gets the DQ tag, that
    means they are a D"): the level a later roster, or else the season's own list, shows above the team they were
    tagged on; failing both, the next season's when that is higher, since they were moved up. level(year) gives a
    season's level or None."""
    out = {}
    for y in DIR_YEARS:
        if tl_id and y >= CRAWL_FIRST_YEAR and y <= YEAR_FROM and level(y) is not None and tl_id in _dq_rated(y):
            nxt = level(y + 1) if y + 1 in DIR_YEARS else None
            own = float(level(y))
            team, roster = _dq_team_level(y).get(tl_id, (9.0, 0.0))
            seen = roster if roster > team else own   # 3.5 on a 3.0 team: the DQ's level, whatever came next
            out[y] = seen if seen > team else max(own, float(nxt) if nxt is not None else 0.0)
    return out


def _override_cells(lv: list, lt: list, tl_id: str | None) -> None:
    """The same DQ rule and id-keyed fixes on a directory row's level and letter lists, so it matches the player page."""
    for y, l_ in _dq_seasons(tl_id, lambda y: lv[DIR_YEARS.index(y)]).items():
        lv[DIR_YEARS.index(y)], lt[DIR_YEARS.index(y)] = l_, "D"
    for ys, fix in (_overrides_by_id().get(tl_id) or {}).items():
        if int(ys) in DIR_YEARS:
            j = DIR_YEARS.index(int(ys))
            lv[j], lt[j] = fix.get("level"), fix.get("rating_type")


def _apply_id_overrides(by_year: dict, tl_id: str | None) -> None:
    for y, l_ in _dq_seasons(tl_id, lambda y: (by_year.get(y) or {}).get("level")).items():
        if by_year[y].get("rating_type") != "D" or float(by_year[y]["level"]) != l_:
            by_year[y] = {"level": l_, "rating_type": "D"}
    for ys, fix in (_overrides_by_id().get(tl_id) or {}).items():
        if int(ys) in by_year:
            by_year[int(ys)] = dict(fix)


@functools.lru_cache(maxsize=None)
def _area_first_year(area: str) -> int:
    """First season our crawls cover for a player's home area (Nevada 2024; most other areas only the
    current season). Unknown areas: none, so a first season there is never assumed to be a self-rate."""
    from engine.build_site import STATE_NAMES, AREA_DISTRICT
    from engine.crawl_events import crawl_dir
    a = (area or "").upper()
    codes = {c for c, n in STATE_NAMES.items() if n.upper() == a} | {c for c, d in AREA_DISTRICT.items() if d.upper() == a}
    ys = [y for y in range(CRAWL_FIRST_YEAR, YEAR_FROM + 1) for c in codes if (crawl_dir(y) / f"{c.lower()}.json").exists()]
    return min(ys) if ys else YEAR_FROM + 1


def _crawl_page_years(tl_pid: str | None, nl: dict | None, name: str, first_year: int = CRAWL_FIRST_YEAR) -> dict[int, dict]:
    """Year rows for a player who has a crawl page but isn't on this year's list, the same way the
    directory builds them (Shirin, 2026-12-03: Tamara Vargas showed one '26 dot):
    - each past season's level from that year's TennisLink rosters (a mid-year move up = D);
    - the newest list row at the season it rates: a 12/31/Y rating is season Y+1's level (the per-year
      list files hold players' CURRENT ratings), any other date rates its own season; the same level
      on later rosters carries its letter;
    - first season (with an earlier covered season) = S, two blank seasons = S; manual fixes win."""
    by_year: dict[int, dict] = {y: {} for y in DIR_YEARS}
    for y in DIR_YEARS:
        if y < YEAR_FROM + 1 and tl_pid:
            lv = _tl_year_levels(y).get(tl_pid)
            if lv:
                by_year[y] = dict(lv)
    if nl and nl.get("level"):
        d = str(nl.get("rating_date") or "")
        dy = int(d[-4:]) if d[-4:].isdigit() else None
        if dy:
            ry = dy + 1 if d.startswith("12/31") else dy
            row = {"level": nl["level"], "rating_type": nl.get("rating_type"), "rating_date": d}
            if ry in by_year:
                by_year[ry] = row
            for y in DIR_YEARS:
                v = by_year[y]
                if y > ry and v.get("level") is not None and not v.get("rating_type") \
                        and float(v["level"]) == float(nl["level"]):
                    by_year[y] = dict(v, rating_type=nl.get("rating_type"))
    # a computer rating dated mid-season is a D, tag or not, unless a fix in data/rating_overrides.json has evidence to
    # the contrary (Shirin, 2026-12-30: Manuela Dos Santos played Nationals at the old level after it)
    if YEAR_FROM in by_year and (l_ := _mid_season_c(YEAR_FROM).get(tl_pid)) is not None:
        by_year[YEAR_FROM] = {"level": l_, "rating_type": "D"}
    _fill_letters(by_year, tl_pid)
    _fill_manual(by_year, tl_pid)
    _self_rate_after_gap(by_year)
    played = sorted(y for y, v in by_year.items() if v.get("level") is not None)
    # a first season is only a self-rate when we'd have seen her earlier seasons (Shirin, 2026-12-10: NorCal's
    # Elaine Smith showed 4.5 S in 2026, but NorCal is only crawled for 2026)
    if played and played[0] - 1 >= first_year and not by_year[played[0]].get("rating_type") \
            and not by_year[played[0]].get("away"):
        by_year[played[0]] = dict(by_year[played[0]], rating_type="S")
    # name-keyed fixes are Nevada players: on a page outside Nevada a same-name player would get them
    # (Shirin, 2026-12-10: identify people by id, not name)
    if first_year <= CRAWL_FIRST_YEAR:
        fixes = _load(DATA_DIR / "rating_overrides.json", {}).get(name) or {}
        for ys, fix in fixes.items():
            if int(ys) in by_year:
                by_year[int(ys)] = dict(fix)
    _apply_id_overrides(by_year, tl_pid)
    return by_year


@functools.lru_cache(maxsize=1)
def _newest_lists() -> dict:
    """{TennisLink player id: newest year-end list row} across every state's ntrp_<st>_<year>.json."""
    from urllib.parse import parse_qs, unquote, urlparse
    best: dict = {}
    for f in sorted(DATA_DIR.glob("ntrp_*_*.json")):
        m = re.match(r"ntrp_([a-z]{2})_(\d{4})\.json$", f.name)
        if not m:
            continue
        year = int(m.group(2))
        for r in _load(f, []):
            q = parse_qs(urlparse(r.get("history_url") or "").query).get("par1")
            if not q or not r.get("level"):
                continue
            key = unquote(q[0])
            if key not in best or best[key][0] <= year:
                best[key] = (year, r)
    return {k: v[1] for k, v in best.items()}


def _nc(name):
    from engine.normalize import name_case
    return name_case(name)


def _home_movers(people, areas: dict | None = None, top: int = 5):
    """Home's shIQ watch for one region: (season label, rising, winning). people = (info rec, gender, page
    history rows, crawl id). rising = biggest shIQ gain over the 30 days ending at the region's newest match;
    winning = best record (wins minus losses) since the current season began. With areas (NorCal), every
    row ends with the player's areas and each area keeps its own top rows, so an area's Home lists its own."""
    from datetime import date, timedelta

    def _d(s):
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
        return date(int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else None
    end = max((d for _, _, h, _c in people for r in h if not r.get("wko") and (d := _d(r.get("date")))), default=None)
    rising, winning, season = [], [], ""
    if not end:
        return season, rising, winning
    # rising: the 30 days ending at the newest rated match (a crawl can land before the engine reruns, and
    # its fresh rows carry no shIQ yet: Colorado's Rising came out empty on 2026-12-21)
    end_sq = max((d for _, _, h, _c in people for r in h if r.get("sq") and (d := _d(r.get("date")))), default=end)
    start30 = end_sq - timedelta(days=30)
    s0 = date(end.year, 1 if end.month <= 6 else 7, 1)
    season = f'{"Spring" if end.month <= 6 else "Fall"} {end.year}'
    for rec, g, h, cpid in people:
        gain, w, l = 0.0, 0, 0
        for r in h:
            d = _d(r.get("date"))
            if not d or r.get("wko"):
                continue
            if d >= s0:
                w += 1 if r.get("won") else 0
                l += 0 if r.get("won") else 1
            if d > start30 and r.get("sq"):
                gain += r["sq"][1] - r["sq"][0]
        # [.., gender] (+ areas): gender colors the level like everywhere else (Shirin, 2026-12-21)
        tail = ["M" if (g or rec.get("g")) == "M" else "F"] + ([areas.get(cpid, "")] if areas is not None else [])
        if gain > 0 and rec.get("shiq") is not None:
            rising.append([rec["usta"], _nc(rec["name"]), rec["page"], round(rec["shiq"], 2), round(gain, 2)] + tail)
        if w:
            winning.append([rec["usta"], _nc(rec["name"]), rec["page"], w, l] + tail)
    rising.sort(key=lambda x: (-x[4], x[1]))
    winning.sort(key=lambda x: (-(x[3] - x[4]), -x[3], x[1]))

    def keep(rows):
        if areas is None:
            return rows[:top]
        seen, out = {}, []
        for i, r in enumerate(rows):
            ars = (r[-1] or "").split()
            if i < top or any(seen.get(a, 0) < top for a in ars):
                out.append(r)
                for a in ars:
                    seen[a] = seen.get(a, 0) + 1
        return out
    return season, keep(rising), keep(winning)


def _region_movers(pages: dict, page_cpid: dict, info: dict) -> dict:
    """{region code: (season, rising, winning)} for every region but Nevada, from the pages in its folder
    (Shirin, 2026-12-21: Rising and Winning for all regions)."""
    from engine.build_site import STATE_NAMES
    by: dict = {}
    for pg, v in pages.items():
        if "/" not in pg:
            continue
        folder = pg.split("/", 1)[0]
        code = next((c for c, (_n, f) in LIST_AREAS.items() if f == folder), folder).upper()
        if code not in STATE_NAMES:
            continue
        cpid = page_cpid.get(pg)
        rec = info.get(cpid) or {}
        if not cpid or not rec.get("usta"):
            continue
        by.setdefault(code, []).append((rec, None, v.get("hist") or [], cpid))
    from engine.build_site import STATE_AREAS
    return {c: _home_movers(pp, _areas_cached(c) if c in STATE_AREAS else None) for c, pp in by.items()}


def _home_panel(pages, page_cpid, info_by_id, info, rows=None) -> dict:
    """Data for Home's seasonal ratings panel (Shirin, 2026-12-01):
    bumped  = every NV player whose newest year-end level differs from the year before
              ([old level+letter, new level, half-level steps, name, page, F/M]);
    rising  = biggest shIQ gain over the 30 days ending at the newest match;
    winning = best record (wins minus losses) since the current season began."""
    from datetime import date, timedelta

    def _d(s):
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
        return date(int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else None
    bumped, ny = [], None
    people = []
    for pg, v in pages.items():
        cpid = page_cpid.get(pg)
        i = info_by_id.get(pg) or v.get("info") or {}
        rec = info.get(cpid) or {}
        if not cpid or not rec.get("usta"):
            continue  # NV list players only
        g = "M" if (i.get("gender") or "F") == "M" else "F"
        yrs = {y: (float(l), (t or "").lower()) for y, l, t in (i.get("years") or []) if l is not None}
        if yrs and rows is None:
            y1 = max(yrs)
            ny = max(ny or y1, y1)
            if y1 - 1 in yrs:
                (a, at), (b, _) = yrs[y1 - 1], yrs[y1]
                k = round((b - a) * 2)
                if k:
                    bumped.append([f"{a:.1f}{at}", f"{b:.1f}", k, _nc(rec["name"]), rec["page"], g, y1])
        if "/" not in pg:  # Nevada's pages only: other regions get their own panel (Shirin, 2026-12-21)
            people.append((rec, g, v.get("hist") or [], cpid))
    if rows is not None:
        # Every NV list player whose level changed, same as the directory's change
        # column; players without a page have no link (Shirin, 2026-12-01)
        n_y = max((j for r in rows for j, l in enumerate(r[4]) if l is not None), default=0)
        ny = DIR_YEARS[n_y]
        def _comp(r, j):
            # the computer's level: an appeal down undoes to 0.5 higher, an appeal up to 0.5 lower
            v, ap = r[4][j], (r[9][j] if len(r) > 9 and r[9] else None)
            return None if v is None else v + 0.5 if ap and ap[0] == "\u2193" else v - 0.5 if ap and ap[0] == "\u2191" else v
        for r in rows:
            a, b = r[4][n_y - 1], r[4][n_y]
            if a is None or b is None or not round((b - a) * 2):
                continue
            # bumped = the computer moved them, the same way the shown level moved (Shirin, 2026-12-02):
            # a change made only by an appeal is a computer hold
            ca, cb = r[4][n_y - 1], _comp(r, n_y)  # last year's shown level is the base
            if round((cb - ca) * 2) != round((b - a) * 2):
                continue
            g = "M" if r[1] == "M" else "F"
            bumped.append([f"{a:.1f}{(r[5][n_y - 1] or '').lower()}", f"{b:.1f}", round((b - a) * 2), _nc(r[0]), r[3] or "", g, ny])
    bumped = [b for b in bumped if b[6] == ny]
    bumped.sort(key=lambda b: (-b[2] if b[2] > 0 else 10 - b[2], -float(b[1]), b[3]))
    season, rising, winning = _home_movers(people)
    return {"y": ny, "bumped": [b[:6] for b in bumped], "season": season,
            "rising": rising[:5], "winning": winning[:5]}


def _par1(url: str) -> str:
    from urllib.parse import parse_qs, unquote, urlparse
    q = parse_qs(urlparse(url or "").query).get("par1")
    return unquote(q[0]) if q else ""


def _state_bumped(code: str, pid_page: dict) -> dict | None:
    """Home's "Bumped" panel for a state other than Nevada (Shirin, 2026-12-02): every player on the
    state's newest year-end list whose level differs from the list the year before, same rows as Nevada's.
    A player links to a page only when one was built for them."""
    lists = {}
    for f in DATA_DIR.glob(f"ntrp_{code.lower()}_*.json"):
        m = re.match(r"ntrp_[a-z]{2}_(\d{4})\.json$", f.name)
        if m:
            lists[int(m.group(1))] = f
    ny = max(lists, default=None)
    if ny is None or ny - 1 not in lists:
        return None
    def rows(f):
        out = {}
        for r in _load(f, []):
            k = _par1(r.get("history_url"))
            if k and r.get("level"):
                out[k] = r
        return out
    new, old = rows(lists[ny]), rows(lists[ny - 1])
    page_of = {}
    for cpid, person in (_CRAWL.get("people") or {}).items():
        pg = pid_page.get(cpid)
        if pg:
            page_of.setdefault(person.get("tl_pid") or _par1(person.get("history_url")) or cpid, pg)
    bumped = []
    areas = _areas_cached(code.upper())  # NorCal, VA, MD: each row's areas for the picker
    for k, r in new.items():
        o = old.get(k)
        if not o:
            continue  # NorCal's 2026 list fills levels from that season's rosters: we can never pull a past year-end
            # list from TennisLink, so past rosters are how previous levels are known (Shirin, 2026-12-21)
        a, b = float(o["level"]), float(r["level"])
        n = round((b - a) * 2)
        if not n:
            continue
        pg = page_of.get(k)
        bumped.append([f"{a:.1f}{(o.get('rating_type') or '').lower()}", f"{b:.1f}", n, _nc(r.get("name") or ""),
                       _page_href(pg) if pg else "", "M" if r.get("gender") == "M" else "F"]
                      + ([areas.get(k, "")] if areas else []))
    bumped.sort(key=lambda b: (-b[2] if b[2] > 0 else 10 - b[2], -float(b[1]), b[3]))
    return {"y": ny, "bumped": bumped, "season": "", "rising": [], "winning": []}


# Players from outside Intermountain (playoff opponents) have no city on file, and their "state" is often a
# district or section ("Usta/So. California", "San Diego", "National"). Search shows a two-letter state where
# their section is one state, else the section's short name.
_SECTION_PLACE = {"nv": "NV", "ut": "UT", "id": "ID", "co": "CO", "mt": "MT", "wy": "WY", "dc": "DC", "md": "MD", "va": "VA", "socal": "CA", "norcal": "CA", "texas": "TX", "florida": "FL", "hawaii": "HI",
                  "caribbean": "Caribbean", "pnw": "Pacific NW", "northern": "Northern", "southern": "Southern",
                  "movalley": "Missouri Valley", "midwest": "Midwest", "midatlantic": "Mid-Atlantic",
                  "middlestates": "Middle States", "eastern": "Eastern", "newengland": "New England",
                  "southwest": "Southwest"}


def _search_place(i: dict, p: dict, page: str = "") -> str:
    """Where the player is registered, for the site search (Shirin, 2026-12-03): the player page header's
    city and state, with the state as its two-letter code ("Park City, UT"). State only when there's no
    city."""
    from engine.build_site import STATE_NAMES
    from engine.normalize import city_case
    code = {n.upper(): c for c, n in STATE_NAMES.items()}
    from engine.home_place import home_state
    st = home_state(i, p)
    if re.fullmatch(r"[A-Z]{2}", st) and st not in STATE_NAMES and (i.get("city") or ""):
        return f'{city_case(i["city"])}, {st}'  # lives outside the states we cover ("Oakland, CA")
    st = code.get(st.upper(), st if st.upper() in STATE_NAMES else "")
    if not st:
        parts = page.split("/")
        st = _SECTION_PLACE.get(parts[1], "") if len(parts) > 2 else ""
    return ", ".join(x for x in (city_case(i.get("city") or ""), st) if x)


_RAW_SHIQ: dict = {}
_RAW_PLAYERS: dict = {}  # player id -> engine-scale record


def _write_site_data(players, pages, pid_page, info_by_id, crawl_bumps, crawl_shiq, rows=None) -> None:
    """sitedata/: league, team, match and playoff page data (engine/build_site.py)."""
    from engine.build_site import build_site, _bump_brief, STATE_NAMES, PAGE_YEARS, _dkey as _bs_dkey
    from engine.crawl_events import load_crawl, crawl_dir
    from engine.crawl_history import load_line_timelines
    info: dict[str, dict] = {}

    from engine.shiq_display import to_display

    def _shrunk_so(off, n):
        """singles offset (singles shIQ - shIQ), shrunk toward 0 by n/(n+10) singles matches: 6 singles
        matches shouldn't outweigh 50 (Shirin, 2026-12-04: Yari plays far more singles than Emmy)"""
        return round(off * n / (n + 10.0), 4)

    def _num(x):
        try:
            return float(x)
        except (TypeError, ValueError):
            return None
    for cpid, v in crawl_shiq.items():
        info[cpid] = {"name": v.get("name"), "shiq": v.get("shiq")}
        n_s = _num(v.get("singles_matches"))
        if n_s and _num(v.get("shiq_singles")) is not None and _num(v.get("shiq")) is not None:
            info[cpid]["ss"] = _num(v.get("shiq_singles"))  # singles shIQ, for the team page's Sharks lineup
            info[cpid]["so"] = _shrunk_so(_num(v.get("shiq_singles")) - _num(v.get("shiq")), n_s)
        # engine-scale numbers: Sharks picks lineups on these; the display scale is only for showing (Shirin,
        # 2026-12-08: Darian McCauley shows 2.94 but rates 3.12, so Shi/Darian looked weaker than they are)
        raw = _RAW_SHIQ.get(cpid) or {}
        if _num(raw.get("shiq")) is not None:
            info[cpid]["eq"] = _num(raw.get("shiq"))
            info[cpid]["elv"] = _num(raw.get("level_played"))
            if n_s and _num(raw.get("shiq_singles")) is not None:
                info[cpid]["eso"] = _shrunk_so(_num(raw.get("shiq_singles")) - _num(raw.get("shiq")), n_s)
        info[cpid]["sn"] = int(n_s or 0)  # rated singles lines (Matchups' singles edge needs 3+ on both sides)
        info[cpid]["dn"] = max(0, int(_num(raw.get("matches") if raw else v.get("matches")) or 0) - int(n_s or 0))
    page_cpid = {pg: cpid for cpid, pg in pid_page.items()}
    watch = []
    for pg, v in pages.items():
        cpid = page_cpid.get(pg)
        if not cpid:
            continue
        i = info_by_id.get(pg) or v.get("info") or {}
        # match rows show the season the player's ratings chart shows (Shirin, 2026-12-28: Amy Pan's 2024)
        PAGE_YEARS[cpid] = {y: f"{float(l_):.1f}{(t_ or '').lower()}" for y, l_, t_ in i.get("years") or [] if l_ is not None}
        lvl = i.get("cur_level", i.get("level"))
        let = i.get("cur_type", i.get("rating_type")) or ""
        usta = f"{float(lvl):.1f}{let.lower()}" if lvl is not None else ""
        b = i.get("bump") or crawl_bumps.get(cpid)
        sq = v["p"].get("global_rating")
        rec = info.setdefault(cpid, {})
        if v["p"].get("shiq_singles") not in (None, "", "None"):
            rec["ss"] = float(v["p"]["shiq_singles"])
            if _num(v["p"].get("global_rating")) is not None:
                rec["so"] = _shrunk_so(float(v["p"]["shiq_singles"]) - float(v["p"]["global_rating"]),
                                       _num(v["p"].get("shiq_singles_matches")) or 0)
        rp = _RAW_PLAYERS.get(v["p"].get("id"))  # engine scale, for Sharks decisions
        # the crawl's own number (by TennisLink id) wins: this one is found by a name slug, and a namesake in another
        # state answers to it (2026-12-22: Heather George, 4.0 in Nevada, carried a Utah player's 2.63)
        if rp and _num(rp.get("global_rating")) is not None and _num((_RAW_SHIQ.get(cpid) or {}).get("shiq")) is None:
            rec["eq"] = _num(rp["global_rating"])
            rec["elv"] = _num(rp.get("shiq_level_played"))
            if _num(rp.get("shiq_singles")) is not None:
                rec["eso"] = _shrunk_so(_num(rp["shiq_singles"]) - rec["eq"], _num(rp.get("shiq_singles_matches")) or 0)
            else:
                rec.pop("eso", None)
            rec["sn"] = int(_num(rp.get("shiq_singles_matches")) or 0)
            rec["dn"] = max(0, int(_num(rp.get("shiq_matches")) or 0) - rec["sn"])
        if "dn" not in rec:
            # no engine record matched (2026-12-23: Shannon Demus, 19 doubles lines, got no no-singles penalty)
            rec["sn"] = int(_num(v["p"].get("shiq_singles_matches")) or 0)
            rec["dn"] = max(0, int(_num(v["p"].get("shiq_matches")) or 0) - rec["sn"])
        if rec.get("eso") is not None and rec.get("sn"):
            # today's singles rating as shown (display scale, no no-singles penalty), like a singles line's "sg"
            rec["ssq"] = to_display(rec["eq"] + rec["eso"], rec.get("elv"))
        rec.update(name=_nc(v["p"]["name"]), page=_page_href(pg), usta=usta,
                   shiq=float(sq) if sq not in (None, "", "None") else rec.get("shiq"), bump=_bump_brief(b),
                   place=_search_place(i, v["p"], _page_href(pg)))
        if b and b.get("call") == "up" and usta:
            # each state's Home lists its own players (Shirin, 2026-12-02)
            area = ((_CRAWL.get("people") or {}).get(cpid) or {}).get("area") or "NEVADA"
            from engine.build_site import AREA_DISTRICT
            code = next((c for c, n in STATE_NAMES.items() if n.upper() == area.upper()), "NV" if area == "NEVADA" else "") \
                or next((c for c, d in AREA_DISTRICT.items() if d == area.upper().replace("USTA/", "")), "")
            w = [usta, b.get("levels") or 1, _nc(v["p"]["name"]), rec["page"], b.get("margin") or 0, code]
            # NorCal, VA, MD: the player's areas, so an area's Home lists its own (Shirin, 2026-12-17, 2026-12-28)
            w.append(_areas_cached(code).get(cpid, ""))
            w.append("M" if i.get("gender") == "M" else "F")  # colors the level (Shirin, 2026-12-21)
            watch.append(w)
    watch.sort(key=lambda w: (-w[1], -float(w[0][:3]), -w[4]))
    home = {STATE: _home_panel(pages, page_cpid, info_by_id, info, rows)}
    years, line_tl, line_tl_e = _year_timelines(players)
    # partner chemistry: each doubles pair's game share vs what their ratings expected, per line, for the
    # team page's Sharks lineup (Shirin, 2026-12-04: "take into account the partners they played with and
    # those pairings' records")
    from engine.ratings_v9 import games_won, expected_game_share, K as _GK
    pair_res: dict = {}
    for c in years.values():
        sides: dict = {}
        for cpid, person in (c.get("people") or {}).items():
            for mid, line, side in person.get("matches") or []:
                if "Doubles" in (line or ""):
                    sides.setdefault((mid, line, side), []).append(cpid)
        for (mid, line, side), ps in sides.items():
            if len(ps) != 2:
                continue
            m = (c.get("matches") or {}).get(mid) or {}
            ln = next((x for x in m.get("lines") or [] if x.get("line") == line), None)
            opp = sides.get((mid, line, "away" if side == "home" else "home")) or []
            dk = _bs_dkey(m.get("date"))
            if not ln or len(opp) != 2 or not dk or ln.get("winner") not in ("home", "away"):
                continue
            w, l = games_won(ln.get("score") or "")
            if w + l == 0:
                continue
            pre = [(line_tl_e.get(x) or {}).get(f"{mid}|{line}") for x in ps + opp]  # engine scale (Sharks rule)
            if not all(v and v[0] is not None for v in pre):
                # mixed lines aren't rated, so no pre-match values: use everyone's current shIQ
                cur = [(info.get(x) or {}).get("shiq") for x in ps + opp]
                if None in cur:
                    continue
                pre = [[float(v)] for v in cur]
            gap = (pre[0][0] + pre[1][0] - pre[2][0] - pre[3][0]) / 2.0
            share = w / (w + l) if ln["winner"] == side else l / (w + l)
            r_ = round(share - expected_game_share(gap, _GK), 4)
            pair_res.setdefault(tuple(sorted(ps)), []).append((dk, r_))
    # singles form: each singles line's game share vs what the players' ratings expected, per player, so a
    # player who keeps losing singles badly isn't put in a singles spot (Shirin, 2026-12-06: Kara Gaston at S2
    # on spring 3.5 DTC3, 2-8 in singles). The engine's singles offset only takes a quarter of each miss.
    sing_res: dict = {}
    sing_win: dict = {}
    for c in years.values():
        sides = {}
        for cpid, person in (c.get("people") or {}).items():
            for mid, line, side in person.get("matches") or []:
                if "Singles" in (line or ""):
                    sides.setdefault((mid, line, side), []).append(cpid)
        for (mid, line, side), ps in sides.items():
            opp = sides.get((mid, line, "away" if side == "home" else "home")) or []
            if len(ps) != 1 or len(opp) != 1:
                continue
            m = (c.get("matches") or {}).get(mid) or {}
            ln = next((x for x in m.get("lines") or [] if x.get("line") == line), None)
            dk = _bs_dkey(m.get("date"))
            if not ln or not dk or ln.get("winner") not in ("home", "away"):
                continue
            w, l = games_won(ln.get("score") or "")
            if w + l == 0:
                continue
            pre = [(line_tl_e.get(x) or {}).get(f"{mid}|{line}") for x in ps + opp]  # engine scale (Sharks rule)
            if not all(v and v[0] is not None for v in pre):
                continue
            share = w / (w + l) if ln["winner"] == side else l / (w + l)
            sing_res.setdefault(ps[0], []).append((dk, round(share - expected_game_share(pre[0][0] - pre[1][0], _GK), 4)))
            # and the win itself vs the chance the ratings gave (Sharks' singles near-tie key; Shirin, 2026-12-19)
            from engine.ratings_v9 import win_probability as _wp
            import engine.build_site as _bsx
            sing_win.setdefault(ps[0], []).append(
                (dk, round((ln["winner"] == side) - _wp(pre[0][0] - pre[1][0], _bsx.XP_SLOPE_S, floor=_bsx.XP_FLOOR_S), 4)))
    import engine.build_site as _bs0
    _bs0.SING_RES = sing_res
    _bs0.SING_WIN = sing_win
    _bs0.PAIR_RES = pair_res
    _bs0.PAIR_SLOPE = 0.5 * _GK
    # each person's evidence ceiling (highest level played), so a line's fav % can take the display shIQ back to
    # the engine scale (Shirin, 2026-12-07: fav % in the Singles & Doubles explorer)
    from engine.crawl_history import person_player_keys
    lvp: dict = {}
    for _pid, _v in load_crawl_people(DATA_DIR).items():
        if _v.get("level_played") is not None:
            lvp[_pid] = _v["level_played"]
    for c in years.values():
        for _pid, _pl in person_player_keys(players, c).items():
            if _pl.get("shiq_level_played") is not None:
                lvp[_pid] = _pl["shiq_level_played"]
    _bs0.LEVEL_PLAYED = lvp
    # last date each person played a singles line (any season we crawled): the team page's Sharks lineup only
    # puts recent singles players in singles spots (Shirin, 2026-12-04: Mary Lind hadn't played singles in a year)
    last_s: dict = {}
    last_d: dict = {}  # and last doubles line, so a singles-only player isn't put in a doubles spot
    sing_all: dict = {}  # cpid -> {(y, m, d, flight level)} of singles lines
    sing_lv: dict = {}  # cpid -> {flight level: last date of a singles line at that level}
    for c in years.values():
        cm = c.get("matches") or {}
        for cpid, person in (c.get("people") or {}).items():
            for mid, line, _side in person.get("matches") or []:
                d = (cm.get(mid) or {}).get("date")
                if not d or not line:
                    continue
                try:
                    mo, dd, yy = (int(x) for x in d.split("/"))
                except ValueError:
                    continue
                into = last_s if "Singles" in line else last_d if "Doubles" in line else None
                if into is not None:
                    into[cpid] = max(into.get(cpid, (0, 0, 0)), (yy, mo, dd))
                if into is last_s:
                    # playoff flights are often blank: read the level from the league name then ("18 & Over Adult
                    # 3.5W"; Shirin, 2026-12-11: Anne Kellogg's Districts singles in August counted for nothing)
                    _m = cm.get(mid) or {}
                    fl = (re.search(r"\d\.\d", str(_m.get("flight") or ""))
                          or re.search(r"\d\.\d", str(_m.get("league") or "")))
                    if fl and float(fl.group()) <= 5.5:
                        sing_all.setdefault(cpid, set()).add((yy, mo, dd, float(fl.group())))
                        lvd = sing_lv.setdefault(cpid, {})
                        lvd[float(fl.group())] = max(lvd.get(float(fl.group()), (0, 0, 0)), (yy, mo, dd))
    for cpid, k in last_s.items():
        info.setdefault(cpid, {})["ls"] = k
    for cpid, sx in sing_all.items():
        info.setdefault(cpid, {})["sx"] = sorted(sx)
    for cpid, lvd in sing_lv.items():
        info.setdefault(cpid, {})["sl"] = max(lvd)  # highest level they've played singles at
    for cpid, k in last_d.items():
        info.setdefault(cpid, {})["ld"] = k
    # each person's own gender, so their rating takes the men's or women's ink wherever it shows, mixed flights
    # included (Shirin, 2026-12-03: Tyler on Rachel's page had the women's color). The year-end list says it;
    # otherwise the men's/women's teams they played on.
    import engine.build_site as _bs
    _bs.LINE_TL_E = line_tl_e
    _bs.SLINE_TL = {}
    for y, c in years.items():  # singles ratings per singles line, for the Singles list (Shirin, 2026-12-24)
        for cpid, d in _line_timelines(players, y, c, singles=True).items():
            _bs.SLINE_TL.setdefault(cpid, {}).update(d)
    _bs.GENDER = _people_genders(years)
    for cpid, rec in info.items():
        if cpid in _bs.GENDER:
            rec["g"] = _bs.GENDER[cpid]
    # a crawl alias (x:...) with no page whose name belongs to exactly one player page is that player: point it at
    # their page and rating, like player pages already do (Shirin, 2026-12-04: Kyle's follow card showed an unlinked,
    # unrated "N. Reyes" for Nicole Reyes)
    _bs.ALIAS = _crawl_aliases(years, pages, page_cpid, _bs.GENDER)
    codes = sorted(f.stem.upper() for f in crawl_dir(YEAR_FROM).glob("*.json")) if ALL_STATES else [STATE]
    codes = [c for c in codes if c in STATE_NAMES]
    movers = _region_movers(pages, page_cpid, info) if ALL_STATES else {}
    for c in codes:
        if c not in home:
            hp = _state_bumped(c, pid_page) or {"y": None, "bumped": []}
            hp["season"], hp["rising"], hp["winning"] = movers.get(c) or ("", [], [])
            if hp["bumped"] or hp["rising"] or hp["winning"]:
                home[c] = hp
    # rows: [level, steps, name, page, margin, gender] (+ areas for NorCal)
    watch_by = {c: [w[:5] + [w[7]] for w in watch if w[5] == c][:10] for c in codes}
    from engine.build_site import STATE_AREAS
    for ac in STATE_AREAS:  # NorCal, VA, MD: each area's top 10 too, tagged with the player's areas
        if ac not in watch_by:
            continue
        seen: dict = {}
        keep = []
        for i, w in enumerate(w for w in watch if w[5] == ac):
            ars = (w[6] if len(w) > 6 else "").split()
            if i < 10 or any(seen.get(a, 0) < 10 for a in ars):
                keep.append(w[:5] + [w[7], " ".join(ars)])
            for a in ars:
                seen[a] = seen.get(a, 0) + 1
        watch_by[ac] = keep
    if os.environ.get("SITE_ARGS_DUMP"):  # dev: rerun build_site alone from this dump
        import pickle
        Path(os.environ["SITE_ARGS_DUMP"]).write_bytes(pickle.dumps((codes, info, line_tl, watch_by, home)))
    for v in info.values():  # singles ratings for the directories
        if v.get("page") and v.get("ssq") is not None and int(v.get("sn") or 0) >= DIR_LINES:
            _SGL_LINK[v["page"]] = (round(v["ssq"], 2), int(v.get("dn") or 0))
    stats = build_site(years, codes, info, line_tl, watch_by, home)
    print(f"  [site] sitedata/  {len(stats)} state-years: "
          + ", ".join(f"{s} {y} {n[0]} leagues {n[1]} teams" for (s, y), n in sorted(stats.items())))
    return info


def _team_sig(key: str) -> tuple:
    """A team's identity across stages and years: a renamed STATE/CAPTAIN/DIVISION team is its captain plus division
    with punctuation ignored ("NV/KNECHT/MIXED18&OVER/8.0" = "INTERMOUNTAIN/KNECHT/MIXED18&OVER8.0"); others by key."""
    last = key.rsplit("|", 1)[-1]
    parts = last.split("/")
    if len(parts) >= 3:
        return ("R", parts[1].strip().upper(), re.sub(r"[^A-Z0-9]", "", "".join(parts[2:]).upper()))
    return ("K", key)


def _crawl_aliases(years: dict, pages: dict, page_cpid: dict, gender: dict) -> dict:
    """{crawl alias pid: the crawl pid of the player page it is}. Only x: aliases (no TennisLink id) with no page
    of their own, and only on team evidence (Shirin, 2026-12-04: certainty, not name guesses): the one player page
    with that name that played on the same team (same captain + division, punctuation ignored), that season or
    another. Several pages can share a name (the all-states build has four Nicole Reyes); the team decides.
    A name-only match stays unlinked."""
    from collections import Counter, defaultdict
    by_name = defaultdict(list)  # name -> crawl pids of every page with that name (the all-states build has several)
    for pg, v in pages.items():
        if page_cpid.get(pg):
            by_name[_nkey(v["p"]["name"])].append(page_cpid[pg])
    has_page = set(page_cpid.values())
    sigs = defaultdict(set)
    for c in years.values():
        for pid, person in (c.get("people") or {}).items():
            sigs[pid].update(_team_sig(t) for t in person.get("teams") or [])
    out = {}
    for c in years.values():
        for pid, person in (c.get("people") or {}).items():
            if not str(pid).startswith("x:") or pid in has_page or pid in out:
                continue
            # the one same-name page that shares a team with the alias; none or several stays unlinked
            ga = gender.get(pid)
            hits = [real for real in by_name.get(_nkey(person.get("name") or ""), ())
                    if real != pid and not (ga and gender.get(real) and gender.get(real) != ga)
                    and sigs[pid] & sigs[real]]
            if len(hits) == 1:
                out[pid] = hits[0]
    return out


def _people_genders(years: dict) -> dict:
    """{crawl pid: "M"|"F"}: the newest year-end list's gender, else the division most of their teams played in."""
    from collections import Counter, defaultdict
    from engine.build_site import _division
    votes: dict = defaultdict(Counter)
    for c in years.values():
        teams = c.get("teams") or {}
        for key, pid in (c.get("identity_person") or {}).items():
            t = key.split("#", 1)[1] if "#" in key else ""
            tm = teams.get(t) or {}
            d = _division(" ".join([t, tm.get("flight") or "", tm.get("league") or ""]))
            if d in ("M", "W"):
                votes[pid]["M" if d == "M" else "F"] += 1
    out = {pid: v.most_common(1)[0][0] for pid, v in votes.items()}
    for pid, r in _newest_lists().items():
        g = r.get("gender")
        if g in ("M", "F"):
            out[pid] = g
    return out


def _site_team_name(name: str) -> str:
    """Team names as the league/team pages show them (DTC3, S. Trail 1)."""
    from engine.build_site import short_team
    if "\u2009·\u2009" in (name or ""):  # "NV · J. Edge": keep the thin-space dot so the captain style applies
        return name
    return short_team(name, STATE) if name else ""


def _row_mixed(r: dict) -> bool:
    from engine.player_page import _row_mixed as f
    return f(r)


def _with_shiq(p: dict, history: list[dict], pit) -> list[dict]:
    """History rows with "sq" = [before, after] wherever we can tell: crawl rows
    carry their own; others use the engine timeline (after = next match's before
    when there's no post value)."""
    nk = _nkey(p["name"])

    def _f(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    pits = [r["sq"][0] if r.get("sq") else _f(pit(nk, r["date"], r["div"].replace(".", ""))) for r in history]
    out = []
    post_fn = getattr(pit, "post", None)
    for i, (r, before) in enumerate(zip(history, pits)):
        if _row_mixed(r) and r.get("sq"):
            out.append(r)  # a mixed line with its mxQ going in and after (Shirin, 2026-12-10)
            continue
        if _row_mixed(r):
            # mixed lines don't count toward shIQ: no before/after pair (it showed a borrowed change), only the
            # going-in number for the "me line", whose change shows as a dash (Shirin, 2026-12-03)
            r = {k: v for k, v in r.items() if k != "sq"}
            if before is None:
                # the timeline has no mixed points: carry the shIQ she went in with from the counted lines
                # around it, so the me line still shows (Shirin, 2026-12-03: Seda's mixed rows had none)
                before = next((x["sq"][1] for x in reversed(out) if x.get("sq")), None)
                if before is None:
                    before = next((x for j, x in enumerate(pits[i + 1:], i + 1)
                                   if x is not None and not _row_mixed(history[j])), _f(p.get("global_rating")))
            out.append(dict(r, sq_pre=before) if before is not None and not r.get("wko") else r)
            continue
        if r.get("sq") or r.get("wko") or before is None:
            out.append(r)
            continue
        after = post_fn(nk, r["date"], r["div"].replace(".", "")) if post_fn else None
        if after is None:
            after = next((x for x in pits[i + 1:] if x is not None), _f(p.get("global_rating")))
        out.append(dict(r, sq=[before, after]) if after is not None else r)
    return out


_AREA_ROW: dict[int, str] = {}  # id(NorCal directory row) -> the areas its player played in ("DN SA")


def _area_js(code: str) -> str:
    """The directory's place name, and for a state with areas (NorCal, VA, MD) its area filter: the area picked in the
    State pill (?area= or the saved one) keeps only players who played there (Shirin, 2026-12-17: "show in all the
    area directories you played in"). Rows end with their areas ("DN SA"). NorCal saves its pick as tmArea, other
    states as tmArea.<state> (assets/site.js areaKey)."""
    from engine.build_site import STATE_NAMES, STATE_AREAS
    name = json.dumps(STATE_NAMES.get(code.upper(), code))
    if code.upper() not in STATE_AREAS:
        return f"var PLACE = {name}; function areaOk() {{ return true; }}"
    key = "tmArea" if code.upper() == "SF" else "tmArea." + code.lower()
    return (f"var NCAREAS = {json.dumps(STATE_AREAS[code.upper()])};\n"
            "var NCA = (function() { var q = new URLSearchParams(location.search).get('area');\n"
            f"  if (q == null) {{ try {{ q = localStorage.getItem('{key}'); }} catch (e) {{}} }}\n"
            "  q = String(q || '').toUpperCase(); return NCAREAS[q] ? q : ''; })();\n"
            f"var PLACE = NCA ? NCAREAS[NCA] : {name};\n"
            "function areaOk(r) { return !NCA || (' ' + (r[r.length - 1] || '') + ' ').indexOf(' ' + NCA + ' ') >= 0; }\n"
            "ROWS = ROWS.filter(areaOk);")


_AREAS_MEMO: dict = {}


def _areas_cached(code: str) -> dict[str, str]:
    """{crawl id or TennisLink id: "DN SA"} for a state with areas (NorCal, VA, MD); {} for any other."""
    from engine.build_site import STATE_AREAS
    if code not in STATE_AREAS:
        return {}
    if code not in _AREAS_MEMO:
        _AREAS_MEMO[code] = _player_areas(code)
    return _AREAS_MEMO[code]


def _player_areas(code: str) -> dict[str, str]:
    """Each player's areas in a state with areas, by crawl id and by TennisLink id, from the flights of their crawled
    teams there: a player shows in every area's directory they played in (Shirin, 2026-12-17). Section-wide and
    state-wide flights name no area."""
    from engine.build_site import AREA_DISTRICT, STATE_NAMES, _subflight, state_flight_area
    district = (AREA_DISTRICT.get(code) or STATE_NAMES[code]).upper()
    teams = _CRAWL.get("teams") or {}
    out = {}
    for cpid, person in (_CRAWL.get("people") or {}).items():
        tids = person.get("teams") or []
        if isinstance(tids, str):
            tids = json.loads(tids)
        ars = set()
        for tid in tids:
            t = teams.get(tid) or {}
            if (t.get("district") or "").split(" - ")[0].upper() != district:  # "VIRGINIA - RICHMOND"
                continue
            fl = t.get("flight") or ""
            a = state_flight_area(code, t.get("league") or "", _subflight(fl) or fl.split(" / ")[0])
            if a:
                ars.add(a)
        if ars:
            out[cpid] = " ".join(sorted(ars))
            k = person.get("tl_pid") or _par1(person.get("history_url"))
            if k:
                out.setdefault(k, out[cpid])
    return out


_AREA_NAMES_MEMO: dict = {}


def _player_area_names(cpid: str | None, page: str) -> tuple[list[str], str]:
    """(every area a player's crawled teams played in, most teams first; the area's code when it is their only one and
    in their own state, else ""). For the player page's city line, "Arlington, VA · NOVA", and its State pill (Shirin,
    2026-12-28). Only for pages of states with areas and DC, whose players also play in Virginia and Maryland."""
    from engine.build_site import AREA_DISTRICT, NC_AREAS, STATE_AREAS, _subflight, state_flight_area
    from engine.midatlantic import league_area
    code = page.split("/")[1].upper() if page.count("/") == 2 else ""
    code = {"NORCAL": "SF"}.get(code, code)
    if code not in STATE_AREAS and code != "DC":
        return [], ""
    if not _AREA_NAMES_MEMO:
        nc = (AREA_DISTRICT.get("SF") or "").upper()
        for tid, t in (_CRAWL.get("teams") or {}).items():
            lg, fl = t.get("league") or "", t.get("flight") or ""
            nm = league_area(lg)
            if not nm and nc and (t.get("district") or "").split(" - ")[0].upper() == nc:
                nm = NC_AREAS.get(state_flight_area("SF", lg, _subflight(fl) or fl.split(" / ")[0]), "")
            _AREA_NAMES_MEMO[tid] = nm
    tids = ((_CRAWL.get("people") or {}).get(cpid) or {}).get("teams") or []
    if isinstance(tids, str):
        tids = json.loads(tids)
    n: dict[str, int] = {}
    for tid in tids:
        if nm := _AREA_NAMES_MEMO.get(tid):
            n[nm] = n.get(nm, 0) + 1
    names = sorted(n, key=lambda a: (-n[a], a))
    if code == "DC" and names == ["Washington DC"]:
        return [], ""  # one area, and the city says it
    own = {v: k for k, v in STATE_AREAS.get(code, {}).items()}
    return names, own.get(names[0], "") if len(names) == 1 else ""


def _returning_people() -> list[tuple[str, dict]]:
    """[(crawl id, person)] whose only recent matches are in a season after YEAR_FROM."""
    return [(c, person) for c, (y, person) in _PAST_PEOPLE.items() if y > YEAR_FROM]


def _state_dir_rows(code: str, players: list[dict], pid_page: dict, crawl_shiq: dict,
                    crawl_bumps: dict, wtn_tl: dict, pages: dict | None = None) -> list[list]:
    """Directory rows for a state other than Nevada (Shirin, 2026-12-02: every Intermountain state gets
    a Players directory like Nevada's). Its lists start in 2026, so only 2026, 2027 and the change
    between them; shIQ, WTN and Bump come from the crawl. A name links only when a page was built for it."""
    usta = _usta_rows(YEAR_FROM, code)
    nxt = {_par1(r.get("history_url")): r for r in _usta_rows(YEAR_TO, code)}
    by_tl: dict[str, str] = {}
    for cpid, person in (_CRAWL.get("people") or {}).items():
        k = person.get("tl_pid") or _par1(person.get("history_url"))
        if k:
            by_tl.setdefault(k, cpid)
    for cpid, person in _returning_people():
        by_tl.setdefault(person.get("tl_pid") or _par1(person.get("history_url")) or cpid, cpid)
    from engine.crawl_history import person_player_keys
    core = person_player_keys(players, _CRAWL) if _CRAWL else {}
    iy, it = DIR_YEARS.index(YEAR_FROM), DIR_YEARS.index(YEAR_TO)
    areas = _areas_cached(code.upper())
    rows = []
    for r in usta:
        k = _par1(r.get("history_url")) or ""
        cpid = by_tl.get(k) or (k if k in _LIST_PEOPLE else None)
        page = pid_page.get(cpid) if cpid else None
        sq = (crawl_shiq.get(cpid) or {}).get("shiq") if cpid else None
        if sq is None and cpid in core:
            sq = core[cpid].get("global_rating")
        r27 = nxt.get(k) or {}
        lv = [None] * len(DIR_YEARS)
        lt = [None] * len(DIR_YEARS)
        lv[iy], lt[iy] = r.get("level"), r.get("rating_type")
        if lv[iy] is None:  # on the list with no level: the season's team rosters say what they played at
            ros = _tl_year_levels(YEAR_FROM).get(k)
            if ros:
                lv[iy], lt[iy] = ros["level"], ros.get("rating_type")
        lv[it], lt[it] = r27.get("level"), r27.get("rating_type")
        _override_cells(lv, lt, k)
        bump = None if r27.get("level") is not None else (crawl_bumps.get(cpid) if cpid else None)
        w = wtn_tl.get(k)
        rows.append([_nc(r["name"]), r.get("gender"), round(float(sq), 4) if sq is not None else None,
                     _page_href(page) if page else None, lv, lt,
                     _bump_cell_data(bump), _wtn_cell_data({"wtn": w} if w else None),
                     _bump_est_data(bump), _appeal_row(lv, lt, {YEAR_FROM: r.get("rating_date"), YEAR_TO: r27.get("rating_date")}, k)])
        if areas.get(k):
            _AREA_ROW[id(rows[-1])] = areas[k]
    # only this year's list counts as listed: people new on next year's list get their row below
    # (Shirin, 2026-12-16: new 2027 players had no Players row at all)
    listed = {_par1(r.get("history_url")) for r in usta}
    return rows + _unlisted_dir_rows(code, listed, pages or {}, pid_page, crawl_shiq, crawl_bumps, wtn_tl)


def _unlisted_dir_rows(code: str, listed: set, pages: dict, pid_page: dict, crawl_shiq: dict,
                       crawl_bumps: dict, wtn_tl: dict) -> list[list]:
    """Directory rows for people with a page in this state's folder who aren't on its
    current year-end lists, e.g. players who sat out the latest season (Shirin,
    2026-12-03: "If we have someone at all they need to be searchable with a page").
    Year columns come from the seasons they were crawled in (roster level), and their
    newest year-end list fills its own year when the rosters left it blank."""
    from engine.crawl_events import load_crawl
    newest = _newest_lists()
    crawls = {y: load_crawl(y) or {} for y in [*range(CRAWL_FIRST_YEAR, YEAR_FROM + 1), *_later_seasons()]}
    nv = code.upper() == STATE
    areas = _areas_cached(code.upper())
    rows = []
    for cpid, pg in sorted(pid_page.items(), key=lambda x: x[1]):
        # NorCal's pages live in players/norcal/, not players/sf/ (Shirin, 2026-12-21: NorCal parity)
        folder = (LIST_AREAS.get(code.lower()) or (None, code.lower()))[1]
        if ("/" in pg) == nv or (not nv and not pg.startswith(folder + "/")):
            continue
        y0, person = _PAST_PEOPLE.get(cpid) or (YEAR_FROM, (_CRAWL.get("people") or {}).get(cpid)
                                                or _LIST_PEOPLE.get(cpid) or {})
        k = person.get("tl_pid") or _par1(person.get("history_url")) or ""
        if not k or k in listed or not person.get("name"):
            continue
        v = pages.get(pg) or {}
        info = v.get("info") or {}
        lv = [None] * len(DIR_YEARS)
        lt = [None] * len(DIR_YEARS)
        for y, c in crawls.items():
            if y not in DIR_YEARS:
                continue
            pr = (c.get("people") or {}).get(cpid)
            if not pr or not pr.get("matches"):
                continue
            ros = _tl_year_levels(y).get(k)
            if ros:
                lv[DIR_YEARS.index(y)], lt[DIR_YEARS.index(y)] = ros["level"], ros.get("rating_type")
            else:
                m = re.match(r"(\d\.\d)", pr.get("level") or "")
                if m:
                    lv[DIR_YEARS.index(y)] = float(m.group(1))
        # seasons we never crawled match by match (2022, 2023): that year's team rosters, the same way the player
        # page fills them (Shirin's same-name picks, 2026-12-10: Hannah Tang and Miguel Becerra showed 2022 on their
        # pages but not in the directory)
        for y in DIR_YEARS:
            if y < YEAR_FROM and y not in crawls and lv[DIR_YEARS.index(y)] is None:
                ros = _tl_year_levels(y).get(k)
                if ros:
                    lv[DIR_YEARS.index(y)], lt[DIR_YEARS.index(y)] = ros["level"], ros.get("rating_type")
        if cpid in _LIST_PEOPLE:  # a list-only page: the same years its History card shows
            for y, l_, t_ in (v.get("info") or {}).get("years") or []:
                if l_ is not None:
                    lv[DIR_YEARS.index(y)], lt[DIR_YEARS.index(y)] = float(l_), t_
        nl = newest.get(k)
        d = (nl or {}).get("rating_date") or ""
        ny = int(d[-4:]) + 1 if d[-4:].isdigit() else None
        if nl and cpid not in _LIST_PEOPLE:
            if ny in DIR_YEARS and ny <= YEAR_TO:
                j = DIR_YEARS.index(ny)
                if lv[j] is None or (lv[j] == float(nl["level"]) and not lt[j]):
                    lv[j], lt[j] = float(nl["level"]), nl.get("rating_type")
        sq = (v.get("p") or {}).get("global_rating")
        if sq in (None, "", "None"):
            sq = (crawl_shiq.get(cpid) or {}).get("shiq")
        w = wtn_tl.get(k)
        g = (nl or {}).get("gender") or info.get("gender")
        bump = crawl_bumps.get(cpid) if y0 == YEAR_FROM else None
        _override_cells(lv, lt, k)
        rows.append([(v.get("p") or {}).get("name") or person["name"], g,
                     round(float(sq), 4) if sq is not None else None, _page_href(pg),
                     lv, lt, _bump_cell_data(bump), _wtn_cell_data({"wtn": w} if w else None),
                     _bump_est_data(bump), _appeal_row(lv, lt, {ny: d} if ny else {}, k)])
        if areas.get(cpid):
            _AREA_ROW[id(rows[-1])] = areas[cpid]
        listed = listed | {k}
    # On an earlier year-end list but no crawled match: a row without a page, like
    # current-list players with no matches.
    for y in sorted((y for y in DIR_YEARS if y < YEAR_FROM), reverse=True):
        for r in _usta_rows(y, code):
            k = _par1(r.get("history_url")) or ""
            if not k or k in listed or r.get("level") is None:
                continue
            listed = listed | {k}
            lv = [None] * len(DIR_YEARS)
            lt = [None] * len(DIR_YEARS)
            d = r.get("rating_date") or ""
            ny = int(d[-4:]) + 1 if d[-4:].isdigit() else y
            if ny in DIR_YEARS and ny <= YEAR_TO:
                lv[DIR_YEARS.index(ny)], lt[DIR_YEARS.index(ny)] = r["level"], r.get("rating_type")
            w = wtn_tl.get(k)
            rows.append([_nc(r["name"]), r.get("gender"), None, None, lv, lt, None,
                         _wtn_cell_data({"wtn": w} if w else None), None, [None] * len(DIR_YEARS)])
    return rows


def _site_state_codes() -> list[str]:
    """States with site data in this build: all crawled Intermountain states with ALL_STATES, else Nevada."""
    from engine.build_site import STATE_NAMES
    from engine.crawl_events import crawl_dir
    codes = sorted(f.stem.upper() for f in crawl_dir(YEAR_FROM).glob("*.json")) if ALL_STATES else [STATE]
    return [c for c in codes if c in STATE_NAMES]


def _dir_states() -> list[tuple[str, str]]:
    """Intermountain states with a year-end list for YEAR_FROM, Nevada first."""
    from engine.build_site import STATE_NAMES, AREA_SECTION
    # only site areas: data/ntrp_nc_*.json is USTA NorCal's list, not North Carolina's (its players show under SF)
    areas = {c.upper() for c in IM_AREAS.values()} | set(AREA_SECTION)
    out = [(STATE, "Nevada")]
    for c, nm in STATE_NAMES.items():
        if c != STATE and c in areas and (DATA_DIR / f"ntrp_{c.lower()}_{YEAR_FROM}.json").exists():
            out.append((c, nm))
    return out


_LINE_TLS: dict = {}  # (year, singles) -> load_line_timelines for display players


def _line_timelines(players: list[dict], year: int, crawl: dict, singles: bool = False) -> dict:
    """One crawl year's line timelines on the display scale, worked out once per build."""
    from engine.crawl_history import load_line_timelines
    if (year, singles) not in _LINE_TLS:
        _LINE_TLS[(year, singles)] = load_line_timelines(players, crawl, singles=singles)
    return _LINE_TLS[(year, singles)]


_YTL: dict = {}  # crawl years with their line timelines (display and engine scale), loaded once


def _year_timelines(players: list[dict]):
    """(years, display line timelines, engine line timelines) for every crawled season."""
    from engine.crawl_events import load_crawl
    from engine.crawl_history import load_line_timelines
    if not _YTL:
        years, line_tl, line_tl_e = {}, {}, {}
        for y in [*range(CRAWL_FIRST_YEAR, YEAR_FROM + 1), *_later_seasons()]:
            c = load_crawl(y)
            if not c:
                continue
            years[y] = c
            for pid, d in _line_timelines(players, y, c).items():
                line_tl.setdefault(pid, {}).update(d)
            # the same timelines on the engine scale: Sharks picks use engine numbers (Shirin, 2026-12-08)
            for pid, d in load_line_timelines(list(_RAW_PLAYERS.values()), c, raw=True).items():
                line_tl_e.setdefault(pid, {}).update(d)
        _YTL.update(years=years, line_tl=line_tl, line_tl_e=line_tl_e)
    return _YTL["years"], _YTL["line_tl"], _YTL["line_tl_e"]


def _mxq_setup(players: list[dict]) -> None:
    """mxQ for every mixed line (engine/mxq.py), before player pages are planned: mixed rows show it (Shirin,
    2026-12-10: "show the mix rating instead for mixed matches")."""
    from bisect import bisect_right
    from engine import mxq
    from engine.build_site import _dkey
    years, line_tl, line_tl_e = _year_timelines(players)
    dates = {mid: _dkey(m.get("date")) for c in years.values() for mid, m in (c.get("matches") or {}).items()}

    def asof(src):
        pts_by = {}
        for pid, tl in src.items():
            pts = sorted((dates[r.split("|")[0]], float(v[1])) for r, v in tl.items()
                         if v and v[1] is not None and dates.get(r.split("|")[0]))
            if pts:
                pts_by[pid] = pts

        def f(pid, when):
            pts = pts_by.get(pid)
            i = bisect_right(pts, (when, float("inf"))) if pts else 0
            return pts[i - 1][1] if i else None
        return f
    gender = _people_genders(years)
    # x: aliases folded into their real player on team evidence, as build_site's ALIAS does (pages aren't planned
    # yet, so every crawled player with a TennisLink id stands in for one)
    real = {pid: {"p": {"name": person.get("name") or ""}} for c in years.values()
            for pid, person in (c.get("people") or {}).items() if not str(pid).startswith("x:")}
    alias = _crawl_aliases(years, real, {pid: pid for pid in real}, gender)
    n = mxq.compute(years, asof(line_tl_e), gender, alias)
    print(f"  [mxQ] {n} mixed lines rated; {len(mxq.BASE)} players with no shIQ start at their NTRP level - 0.25, "
          f"{len(mxq.SEEDED)} with no level anywhere ({sum(not str(p).startswith('x:') for p in mxq.SEEDED)} with a "
          f"TennisLink id) at the line's level")


_PID_PAGE: dict = {}  # crawl pid -> page id, once pages are planned
_MXQ_LINK: dict = {}


def _mxq_now(link):
    """Directory: the player's latest display mxQ (Shirin, 2026-12-10: "add mxQ to the players directory")."""
    from engine import mxq
    if not _MXQ_LINK and _PID_PAGE:
        for cpid, pg in _PID_PAGE.items():
            v = mxq.disp_asof(cpid, (9999, 12, 31))
            if v is not None:
                _MXQ_LINK["players/" + (pg if "/" in pg else "nv/" + pg) + ".html"] = round(v, 4)
    return _MXQ_LINK.get(link) if link else None


_SGL_LINK: dict = {}  # page -> (singles rating or None, rated doubles lines)


def _singles_now(link) -> tuple:
    """Directory: (singles rating, or None under DIR_LINES rated singles lines; rated doubles lines)."""
    return _SGL_LINK.get(link, (None, 0)) if link else (None, 0)


def _with_mxq(lines: dict) -> dict:
    """Line timelines plus mixed lines' display mxQ."""
    from engine import mxq
    out = dict(lines)
    for pid, d in mxq.LINE_D.items():
        out[pid] = {**(out.get(pid) or {}), **d}
    return out


def build_directory() -> dict:
    global _RAW_PLAYERS
    from engine.crawl_events import share_crawls
    from engine.crawl_people import share_crawl_people
    share_crawls()
    share_crawl_people()
    # The build only piles data up until it exits, so looking for garbage finds nothing and costs a third of the time
    gc.disable()
    _raw_players = _load(PLAYERS_JSON, [])
    players = display_players(_raw_players)   # shIQ on the display scale
    _RAW_PLAYERS = {r["id"]: r for r in _raw_players if r.get("id")}  # player id -> engine-scale record
    db = [p for p in players if p.get("state") == STATE and p.get("id")]

    s30 = _load(DATA_DIR / f"standings_{STATE.lower()}_30.json", {"subflights": []})
    s35 = _load(DATA_DIR / f"standings_{STATE.lower()}_35.json", {"subflights": []})
    histories, _ = _traverse_match_histories(db, "3.0", s30.get("subflights", []),
                                             s35.get("subflights", []), state_code=STATE)
    pit = _make_pit_rating(db, "30", "35")
    _mxq_setup(players)
    pages, pid_page = _plan_pages(players, db, histories, pit)
    global _PID_PAGE
    _PID_PAGE = pid_page
    with_hist = {k: v["p"] for k, v in pages.items()}
    person_by_url = {}
    global _RAW_SHIQ
    _RAW_SHIQ = load_crawl_people(DATA_DIR)  # engine scale, for Sharks decisions
    crawl_shiq = display_crawl_people(_RAW_SHIQ)
    for cpid, person in (_CRAWL.get("people") or {}).items():
        if person.get("history_url") and cpid in pid_page:
            person_by_url.setdefault(person["history_url"], cpid)
    for cpid, person in _returning_people():
        if person.get("history_url") and cpid in pid_page:
            person_by_url.setdefault(person["history_url"], cpid)

    usta = _usta_rows(YEAR_FROM)
    placeholder = not usta
    if placeholder:
        usta = []
        for p in db:
            lvl, letter = parse_ntrp(p.get("ntrp_rating"))
            usta.append({"name": p["name"], "gender": "F", "level": lvl, "rating_type": letter,
                         "city": None, "state": STATE, "_db": p})
        links = {i: r["_db"] for i, r in enumerate(usta)}
    else:
        links = link_usta_to_db(usta, db)
    nxt = _usta_rows(YEAR_TO)
    year_links = link_years(usta, nxt) if nxt else {}
    other_links = {}
    for y in DIR_YEARS:
        if y in (YEAR_FROM, YEAR_TO):
            continue
        if y < YEAR_FROM and _tl_year_levels(y):
            # TennisLink's list for a past year shows players' CURRENT ratings,
            # so past seasons come from that year's team rosters instead.
            other_links[y] = {}
            continue
        rows_y = _usta_rows(y)
        other_links[y] = link_years(usta, rows_y) if rows_y and not placeholder else {}

    tr_hist = _tr_history()
    appeal_dyn = load_dynamics()
    overrides = {k: v for k, v in _load(DATA_DIR / "rating_overrides.json", {}).items() if not k.startswith("_")}
    bumps, crawl_bumps = _nv_bumps(players, links, usta) if not placeholder else ({}, {})
    # USTA's year-end announcement (computer calls before appeals), by TennisLink id
    computer_lists = {}
    for cy in DIR_YEARS:
        cl = _load(DATA_DIR / f"ntrp_nv_{cy}_computer.json", None)
        if cl:
            computer_lists[cy] = {_par1(c.get("history_url")): c.get("level") for c in cl}

    # WTN from the per-state pulls (keyed by TennisLink id) beats the older
    # players.json snapshot, and also covers people who only have a crawl page.
    from engine import wtn as _W
    wtn_tl = _W.by_tl_id()

    info_by_id: dict[str, dict] = {}
    rows = []
    for i, r in enumerate(usta):
        p = links.get(i)
        w_tl = wtn_tl.get(_par1(r.get("history_url")) or "")
        bump = (bumps.get(p["id"]) or p.get("bump")) if p else None
        href = None
        dyn = None
        page_id = p["id"] if p and p["id"] in with_hist else None
        if not page_id:  # not a core player: the crawl's person with this TennisLink page
            cpid = person_by_url.get(r.get("history_url"))
            if cpid is None and _par1(r.get("history_url")) in _LIST_PEOPLE:
                cpid = _par1(r.get("history_url"))  # a list-only page (no crawled match)
            page_id = pid_page.get(cpid)
            if not bump:
                bump = crawl_bumps.get(cpid)
            if page_id:
                sq = (crawl_shiq.get(cpid) or {}).get("shiq")
                dyn = round(float(sq), 4) if sq is not None else None
        if page_id:
            href = _page_href(page_id)
            if p and p.get("global_rating") is not None:
                dyn = round(float(p["global_rating"]), 4)
        r27 = year_links.get(i) or {}
        if w_tl:
            if p:
                p["wtn"] = w_tl
            if page_id in pages:
                pages[page_id]["p"]["wtn"] = w_tl
        if href:
            info = dict(r)
            if r27.get("level") is not None:
                info.update(cur_level=r27["level"], cur_type=r27.get("rating_type"), cur_year=YEAR_TO,
                            cur_date=r27.get("rating_date"))
            else:
                info["cur_year"] = YEAR_FROM if not placeholder else None
            # Once the next year-end list is out, the call it predicted is settled:
            # don't show it as a prediction on top of the new level.
            # (a Bump that already forecasts the year after it, from the newest list's level, is never settled)
            try:
                from engine.bump import CURRENT_RATING_YEAR as _by
            except ImportError:
                _by = YEAR_FROM
            settled = _by <= YEAR_FROM and r27.get("level") is not None
            info["bump"] = None if settled else bump
            info["bump_settled"] = settled
            info_by_id[page_id] = info
        by_year = {YEAR_FROM: r, YEAR_TO: r27}
        th = tr_hist.get(_nkey(r["name"])) or {}
        # Same-name guard: use a TennisRecord history only when its current
        # level matches this USTA row's.
        if th.get("cur") != r.get("level"):
            th = {}
        for y, lk in other_links.items():
            by_year[y] = lk.get(i) or {}
            if by_year[y].get("level") is None and y < YEAR_FROM:
                # TennisLink rosters beat TennisRecord (Shirin, 2026-11-26)
                by_year[y] = dict(_tl_year_levels(y).get(_par1(r.get("history_url")), {}))
            if by_year[y].get("level") is None:
                lvl = th.get(y)
                if lvl is not None:
                    by_year[y] = {"level": lvl}  # roster level, no rating letter
        # On this year's list with no level (Michele Kreuzberger, Kimberly Kehoe 2026): the season's team rosters
        # still say what she played at, same as past years (Shirin, 2026-12-09: fill every NV player's gaps)
        if by_year[YEAR_FROM].get("level") is None:
            tl = _tl_year_levels(YEAR_FROM).get(_par1(r.get("history_url")))
            if tl:
                by_year[YEAR_FROM] = dict(r, rating_type=None, **tl)
        _fill_letters(by_year, _par1(r.get("history_url")))
        _fill_manual(by_year, _par1(r.get("history_url")))
        # Two blank seasons since she last played: the rating expired, so the
        # season she comes back in is a self-rate (Shirin: Darian McCauley 2025 = 3.0 S).
        _self_rate_after_gap(by_year)
        # First season she ever played: a self-rate (Shirin: Adam Bilzerian
        # 2024 = 4.0 S; 2026-12-01: Mary Lind 2023 = 2.5 S, Cherry Lutfi 2023 =
        # 3.5 S). "First" needs at least one season before it inside our data
        # (TennisRecord rosters from 2022, TennisLink crawls from 2024), so a
        # first season in the first covered year is left alone. Seasons that
        # already carry a letter (USTA list, D from rosters) keep it.
        played = sorted(y for y, v in by_year.items() if (v or {}).get("level") is not None)
        if played:
            fy = played[0]
            cover = min(th.get("first") or 9999, TR_FIRST_YEAR) if th else CRAWL_FIRST_YEAR
            if fy - 1 >= cover and not by_year[fy].get("rating_type") and not by_year[fy].get("away"):
                by_year[fy] = dict(by_year[fy], rating_type="S")
        # Manual fixes (data/rating_overrides.json) win over lists and rosters
        for ys, fix in (overrides.get(r["name"]) or {}).items():
            if int(ys) in by_year:
                by_year[int(ys)] = dict(fix)
        _apply_id_overrides(by_year, _par1(r.get("history_url")))
        # Appeal direction for each year with an A rating
        appeals = []
        for y in DIR_YEARS:
            a = None
            if by_year[y].get("appeal"):
                a = {"dir": by_year[y]["appeal"], "close": False, "why": by_year[y].get("why", "")}
            elif by_year[y].get("rating_type") == "A":
                # An appeal dated 12/31/Y was made on season Y's computer rating, so
                # compare with the level she played at in season Y.
                d = by_year[y].get("rating_date") or ""
                py = int(d[-4:]) if d[-4:].isdigit() else y - 1
                # Prev = the level of season py, or the latest season before it she
                # played; earlier = the season she played before that (Prior).
                played = [(yy, by_year[yy]["level"]) for yy in sorted(by_year, reverse=True)
                          if yy <= py and (by_year.get(yy) or {}).get("level") is not None]
                prior = played[0][1] if played else None
                earlier = next((v for _, v in played[1:]), None)
                rec = appeal_dyn.get(r["name"].lower())
                if not rec or rec.get("year", YEAR_FROM - 1) != py:
                    rec = None
                comp = (computer_lists.get(py + 1) or {}).get(_par1(r.get("history_url")))
                est = (bump or {}).get("estimate") if py == YEAR_FROM else None
                a = appeal_call(by_year[y].get("level"), prior, rec, py, earlier=earlier,
                                computer_level=comp, estimate=est)
                if a and a["dir"] is None:
                    a = appeal_guess(by_year[y].get("level"), prior, py, _par1(r.get("history_url"))) or a
            appeals.append(_appeal_cell(a))
        if href:  # History card on the player page: the same levels as the year columns
            info["years"] = [(y, by_year[y].get("level"), by_year[y].get("rating_type")) for y in DIR_YEARS]
            info["dq"] = _mid_steps(by_year, _par1(r.get("history_url")), CRAWL_FIRST_YEAR)
            # appeal direction per year: the level chart rings where the computer had them (Shirin, 2026-12-16, option C)
            info["ap"] = {y: ("u" if a[0] == "↑" else "d") for y, a in zip(DIR_YEARS, appeals) if a and a[0] in ("↑", "↓")}
        if href and appeals[DIR_YEARS.index(info.get("cur_year") or YEAR_FROM)]:
            info["appeal"] = appeals[DIR_YEARS.index(info.get("cur_year") or YEAR_FROM)]
        rows.append([_nc(r["name"]), r.get("gender"), dyn, href,
                     [by_year[y].get("level") for y in DIR_YEARS],
                     [by_year[y].get("rating_type") for y in DIR_YEARS],
                     _bump_cell_data(bump), _wtn_cell_data({"wtn": w_tl} if w_tl else p),
                     _bump_est_data(bump), appeals])

    if not placeholder:
        listed = {_par1(r.get("history_url")) for r in usta}  # next year's newcomers get rows below
        rows += _unlisted_dir_rows(STATE, listed, pages, pid_page, crawl_shiq, crawl_bumps, wtn_tl)

    # Player pages
    PLAYER_DIR.mkdir(parents=True, exist_ok=True)
    name_count: dict[str, int] = defaultdict(int)
    for v in pages.values():
        name_count[_nkey(v["p"]["name"])] += 1
    # links between player pages go up to players/ and into the other page's folder
    def _rel(pg: str) -> str:
        return "../" + _page_href(pg)[len("players/"):]
    page_for_name = {_nkey(v["p"]["name"]): _rel(k) for k, v in pages.items()
                     if name_count[_nkey(v["p"]["name"])] == 1}

    def link_for(key: str):
        """Page for a crawl person id, else for a (unique) name."""
        from engine import build_site as _bs
        # a crawl alias opens the real person's page; with every state's pages a name is often not unique, so the
        # name fallback alone missed it (2026-12-04: Kyle's live page split Nicole Reyes in two)
        key = _bs.ALIAS.get(key, key)
        if key in pid_page:
            return _rel(pid_page[key])
        return page_for_name.get(_nkey(key))

    # sitedata/ first: player pages link to the team, league and match pages it defines
    from engine import player_page, build_site
    player_page.SITE["people"] = _write_site_data(players, pages, pid_page, info_by_id, crawl_bumps, crawl_shiq, rows)
    player_page.SITE["teams"] = build_site.TEAM_LINKS
    player_page.SITE["matches"] = build_site.MATCH_LINKS
    player_page.SITE["match_states"] = build_site.MATCH_STATES
    player_page.SITE["team_states"] = build_site.TEAM_STATES
    player_page.SITE["crawl_rec"] = {k: v for y in [YEAR_FROM, *_later_seasons()] for k, v in _crawl_team_records(y).items()}
    reg_by_page: dict = {}
    for cpid_, rows_ in build_site.REG_TEAMS.items():
        pg_ = pid_page.get(cpid_)
        if pg_:
            have_ = reg_by_page.setdefault(_page_href(pg_), [])
            have_ += [r for r in rows_ if r not in have_]
    player_page.SITE["reg"] = reg_by_page
    print(f"  [reg] {len(build_site.REG_TEAMS)} people on registration rosters, {len(reg_by_page)} with pages")

    page_cpid = {pg: cpid for cpid, pg in pid_page.items()}
    todo = list(pages.items())
    for pid, _ in todo:
        Path(_page_href(pid)).parent.mkdir(parents=True, exist_ok=True)

    def write_pages(i, _sync, n):
        """Every nth player page, starting at the ith."""
        for pid, v in todo[i::n]:
            info = info_by_id.get(pid) or v.get("info") or {"state": STATE, "gender": "F"}
            if not info.get("bump") and not info.get("bump_settled") and page_cpid.get(pid) in crawl_bumps:
                info = dict(info, bump=crawl_bumps[page_cpid[pid]])
            info = dict(info, cpid=page_cpid.get(pid), page=_page_href(pid))
            info["areas"], info["area"] = _player_area_names(info["cpid"], info["page"])
            hist = _with_shiq(v["p"], v["hist"], v["pit"])
            html = player_page.player_html(v["p"], info, hist, link_for, _site_team_name)
            Path(_page_href(pid)).write_text(html, encoding="utf-8")
    n_workers = parallel.workers()
    if n_workers < 2:
        write_pages(0, None, 1)
    else:
        parallel.run(functools.partial(write_pages, n=n_workers), n_workers)
    # Pages left over from an earlier build (renamed, moved to another folder, or no longer linked)
    keep = {_page_href(pid) for pid in pages}
    for old in Path("players").glob("*/*.html"):
        if old.as_posix() not in keep:
            old.unlink()
    for d in Path("players").iterdir():
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()

    n_linked = sum(1 for r in rows if r[3])
    # The header's state menu lists the states the site has data for (all six on the live site)
    from engine.build_site import STATE_NAMES
    site_states = [(c, STATE_NAMES.get(c, c)) for c in _site_state_codes()]
    add_records(rows, pages)
    DIRECTORY_HTML.write_text(_directory_html(rows, placeholder, n_linked, states=site_states), encoding="utf-8")
    _AREA_ROW.clear()
    for code, nm in _dir_states()[1:]:
        srows = _state_dir_rows(code, players, pid_page, crawl_shiq, crawl_bumps, wtn_tl, pages)
        add_records(srows, pages, code)
        out = Path(f"{code.lower()}_directory.html")
        out.write_text(_directory_html(srows, False, sum(1 for r in srows if r[3]), code=code, state_name=nm,
                                       states=site_states), encoding="utf-8")
        print(f"  [html] {out}  ({len(srows)} players, {sum(1 for r in srows if r[3])} linked)")
    unlinked = [p["name"] for pid, p in with_hist.items() if pid not in info_by_id]
    print(f"  [html] {DIRECTORY_HTML}  ({len(rows)} players, {n_linked} linked"
          f"{', placeholder list' if placeholder else ''})")
    print(f"  [html] {PLAYER_DIR}/  ({len(with_hist)} player pages)")
    if not placeholder and unlinked:
        print(f"  [warn] {len(unlinked)} players with match history not found on the USTA list")
    return {"rows": len(rows), "linked": n_linked, "pages": len(with_hist),
            "unlinked": unlinked, "placeholder": placeholder}


if __name__ == "__main__":
    build_directory()
