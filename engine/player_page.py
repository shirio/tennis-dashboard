"""
engine/player_page.py
Player page in the redesigned layout (design board "Landing C", v209, 2026-11-30):

  header   name + follow star, "City, ST · Woman"
  cards    USTA + EoY Bump (with a year-end history graph and a dashed step to
           our estimate), the season Record (Singles / Doubles by level), and
           shIQ (WTN singles / doubles in its popup when USTA has them)
  cards    Teams (level, team, record, season) and Partners (record together,
           net shIQ change)
  filters  Year, Level, League, Line, Partner (each with its record)
  table    Matches: date, level, league, line, shIQ change, shIQ after,
           partner, score, opponents; playoff runs on a lavender wash

Styles live in assets/site.css (shared with the league/team/match pages),
behavior in assets/player.js.
"""
from __future__ import annotations

from engine.season import bump_season
from engine import retire as _retire
import html as _html
import json
from pathlib import Path
import math
import re
from collections import defaultdict
from datetime import date, timedelta

from engine.site_pages import canonical_html, head_html, header_html

POSTSEASON = ("Playoff", "Districts", "Regionals", "Sectionals", "Nationals")
GBG = {"W": [("#EDD4DF", "#E9C9D7"), ("#DB99B8", "#D27FA6"), ("#C66E9B", "#B84A82"), ("#A85685", "#922C67"), ("#8B4A73", "#6E1D50"), ("#6E415E", "#4A1236")],
       "M": [("#D4DFEE", "#C9D7EA"), ("#99B5DD", "#7FA3D4"), ("#658FC8", "#3F73BA"), ("#5179AB", "#255796"), ("#48658F", "#1A3F73"), ("#405372", "#10284F")]}
GFG = {"W": ["#6E2A4C", "#4A1232", "#FFF", "#FFF", "#FFF", "#FFF"], "M": ["#23426A", "#0F2A4E", "#FFF", "#FFF", "#FFF", "#FFF"]}

# filled by build_directory before pages are written
SITE: dict = {"teams": {}, "people": {}}


def _e(s) -> str:
    return _html.escape(str(s if s is not None else ""), quote=True)


def _year(d: str) -> str:
    m = re.search(r"(\d{4})\s*$", d or "")
    return m.group(1) if m else ""


def _dk(d: str):
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", d or "")
    return (int(m.group(3)), int(m.group(1)), int(m.group(2))) if m else (0, 0, 0)


def _mdy(d: str) -> str:
    y, m, dd = _dk(d)
    return f"{m}/{dd}/{y % 100:02d}" if y else (d or "")


# mixed level chips (Shirin's pick B2, 2026-12-03; same as site.js XST): pink -> violet -> blue, deepening from 5.5 to 9.5;
# whole levels sit between their neighbors, 5.0 and below take 5.5's colors; dark text through 6.5, white from 7.0
XST = [("#F2C4D8", "#DCC6F0", "#C2D6F2"), ("#EE8DB8", "#B795EC", "#8DB3EE"), ("#E35E9C", "#9A68E0", "#5E8FE3"),
       ("#C93D82", "#7D49CC", "#3D6FD0"), ("#A8286C", "#6330B0", "#2A55B4")]


def _hex_mix(a: str, b: str, t: float) -> str:
    p, q = int(a[1:], 16), int(b[1:], 16)
    return "#" + "".join(f"{round(((p >> s) & 255) * (1 - t) + ((q >> s) & 255) * t):02x}" for s in (16, 8, 0))


def x_stops(x: float) -> list[str]:
    f = min(4.0, max(0.0, x - 5.5))
    i = int(f)
    t = f - i
    return [_hex_mix(c, XST[i + 1][k], t) for k, c in enumerate(XST[i])] if t else list(XST[i])


def _row_mixed(r: dict) -> bool:
    """A mixed doubles history row (crawl rows carry "mixed"; older rows: the league or flight name)."""
    return bool(r.get("mixed")) or "MIXED" in f'{r.get("league_full", "")} {r.get("flight", "")}'.upper()


def lv_chip(level: str, gender: str = "W", href: str | None = None) -> str:
    """Level chip; gender "X" = mixed (Shirin, 2026-12-03: mixed chips get the mixed colors)."""
    try:
        x = float(level)
    except (TypeError, ValueError):
        return f'<span class="lv" style="background:#ECE8DC;color:#3F4A40">{_e(level)}</span>'
    if gender == "X":
        c = x_stops(x)
        tag = f'a href="{_e(href)}"' if href else "span"
        return (f'<{tag} class="lv" style="background:linear-gradient(90deg,{c[0]},{c[1]},{c[2]});color:{"#3E2D58" if x < 7 else "#FFF"}">{_e(level)}'
                f'</{"a" if href else "span"}>')
    g = "M" if gender == "M" else "W"
    i = _lv_ix(x / 2 if x > 5 else x)  # combo 6.0-10.0 = its average single level's shade (9.0 = 4.5; Shirin, 2026-12-08)
    a, b = GBG[g][i]
    tag = f'a href="{_e(href)}"' if href else "span"
    return (f'<{tag} class="lv" style="background:linear-gradient(135deg,{a} 0%,{b} 100%);color:{GFG[g][i]}">{_e(level)}'
            f'</{"a" if href else "span"}>')


def _lv_ix(x: float) -> int:
    return round((min(5, max(2.5, x)) - 2.5) * 2)


def _mix(hex_, to, t):
    a = [int(hex_[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(to[i:i + 2], 16) for i in (1, 3, 5)] if to else [255, 255, 255]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def _own_g(person: dict, fallback: str) -> str:
    """The ink a person's rating takes: their own gender (Shirin, 2026-12-03: a man's rating in a mixed partner list
    had the women's color), the page's only when we don't know theirs."""
    return {"M": "M", "F": "W"}.get((person or {}).get("g"), fallback)


def rating_ink(usta: str, gender: str = "W") -> str:
    """Partner rating text color: the level's chip color, 18% deeper (Shirin's pick B, 2026-12-01)."""
    try:
        x = float((usta or "")[:3])
    except ValueError:
        return ""
    g = "M" if gender == "M" else "W"
    return _mix(GBG[g][_lv_ix(x)][1], "#0E1A2E" if g == "M" else "#2A0E1E", .18)


def _sat(hex_, k):
    """Saturation x k in HLS, clamped to 1 (same as site.js sat)."""
    import colorsys
    h, l, s = colorsys.rgb_to_hls(*(int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return "#" + "".join(f"{math.floor(v * 255 + .5):02x}" for v in colorsys.hls_to_rgb(h, l, min(1.0, s * k)))


def tri_chip(lo: str, hi: str, mid: str | None = None, gender: str = "W", href: str | None = None) -> str:
    """Tri-Level flight pill, C2: the range on a soft blend of the levels' colors (same as the Leagues list)."""
    g = "M" if gender == "M" else "W"
    G = GBG[g]
    try:
        a, c = float(lo), float(hi)
        b = float(mid) if mid else (a + c) / 2
    except ValueError:
        return lv_chip(f"{lo}–{hi}", gender)
    if gender == "X":  # mixed Tri-Level: the mixed pink-to-blue ramp at the middle level, eased toward white
        c = x_stops(b)
        tag = f'a href="{_e(href)}"' if href else "span"
        return (f'<{tag} class="lv lvt" style="background:linear-gradient(90deg,{_mix(c[0], None, .45)} 0%,{_mix(c[1], None, .45)} 50%,{_mix(c[2], None, .45)} 100%);'
                f'color:#3E2D58" >{_e(lo)}–{_e(hi)}</{"a" if href else "span"}>')
    # "Brighter" (Shirin's pick B, 2026-12-03): less white, saturation x1.35, white text
    bg = (f"linear-gradient(90deg,{_sat(_mix(G[_lv_ix(a)][1], None, .30), 1.35)} 0%,{_sat(_mix(G[_lv_ix(b)][1], None, .18), 1.35)} 50%,"
          f"{_sat(_mix(G[_lv_ix(c)][1], None, .10), 1.35)} 100%)")
    tag = f'a href="{_e(href)}"' if href else "span"
    return (f'<{tag} class="lv lvt" style="background:{bg};color:#fff" '
            f'>{_e(lo)}–{_e(hi)}</{"a" if href else "span"}>')


def _line_short(line: str) -> str:
    m = re.match(r"(\d+)#\s*(Singles|Doubles)", line or "") or re.match(r"#(\d+)\s*(Singles|Doubles)", line or "")
    return f"{m.group(2)[0]}{m.group(1)}" if m else (line or "")


# a shIQ change that doesn't exist because mixed doesn't count toward shIQ: a quiet dash, never "±0" (Shirin, 2026-12-03)
NO_COUNT = '<span class="rt nd">\u2013</span>'


def _delta(d, nd: int = 3) -> str:
    if d is None:
        return ""
    if abs(d) < 0.5 * 10 ** -nd:
        return '<span class="rt">±0</span>'
    up = d > 0
    num = f"{abs(d):.{nd}f}"
    num = num[1:] if num.startswith("0.") else num
    return (f'<span class="dl {"up" if up else "dn"}"><svg width="9" height="8" viewBox="0 0 8 7" aria-hidden="true" '
            f'style="transform:rotate({0 if up else 180}deg)"><path d="M4 0.5L7.5 6.5H0.5Z" fill="currentColor"/></svg>'
            f'{num}</span>')


def _caret(up: bool, n: int = 1) -> str:
    pts = (["2.5,7.5 7,3.5 11.5,7.5", "2.5,12.5 7,8.5 11.5,12.5"] if up else ["2.5,2.5 7,6.5 11.5,2.5", "2.5,7.5 7,11.5 11.5,7.5"]) \
        if n == 2 else ["2.5,10 7,6 11.5,10" if up else "2.5,5 7,9 11.5,5"]
    return ('<svg viewBox="0 0 14 15" width="14" height="15" style="vertical-align:-1px" aria-hidden="true"><g fill="none" '
            'stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
            + "".join(f'<polyline points="{q}"/>' for q in pts) + '</g></svg>')


def _score(score: str, won: bool) -> str:
    """Sets from the player's side, one per line; sets she won on a win are green,
    sets she lost on a loss are red."""
    sets = (score or "").split()
    nums = [tuple(map(int, x.split("-"))) if re.fullmatch(r"\d+-\d+", x) else None for x in sets]
    flip = not won  # stored winner first, even on a retirement ("2-3": the losers led and retired)
    out = []
    for x, n in zip(sets, nums):
        if n is None:
            out.append(f'<span class="set">{_e(x)}</span>')
            continue
        mine, theirs = (n[1], n[0]) if flip else n
        cls = " sw" if won and mine > theirs else (" sl" if not won and mine < theirs else "")
        out.append(f'<span class="set{cls}">{mine}-{theirs}</span>')
    return "".join(out)


MXQ_HEADER_LINES = 5   # mixed lines in the header's year, or the past 12 months, that earn mxQ a place beside shIQ (was 10; Shirin, 2026-12-31)


def _mxq_tip(root: str, wtn: str = "") -> str:
    """mxQ label with its own explainer card, the same dotted look as shIQ's (Shirin, 2026-12-11)."""
    return ('<span class="tt" tabindex="0" role="button" aria-label="What is mxQ?"><span class="tq">mxQ</span>'
            '<span class="ttb" hidden><b>mxQ: who wins in mixed</b>'
            '<span>Our rating of how strong a player is in mixed doubles, on the NTRP scale and built to predict who wins a mixed line.</span>'
            f'{wtn}<a href="{root}faq.html#faq-mx">More in the FAQ</a></span></span>')


def _mxq_now(cpid):
    """The player's latest display mxQ (engine/mxq.py, filled before pages are drawn); None without mixed lines."""
    if not cpid:
        return None
    from engine import mxq
    return mxq.disp_asof(cpid, (9999, 12, 31))


def _sq_tip(root: str, extra: str = "", wtn: str = "") -> str:
    """shIQ label that opens a tooltip on hover/focus (desktop) or tap (phone); never a link (Shirin, 2026-12-02)."""
    more = f'<span>{extra}</span>' if extra else ""
    return ('<span class="tt" tabindex="0" role="button" aria-label="What is shIQ?"><span class="tq">sh<span class="iq">I</span>Q</span>'
            '<span class="ttb" hidden><b>sh<span class="iq">I</span>Q: who wins</b>'
            '<span>Our rating of how strong a player is right now, built to predict who wins a line. It moves after every line won or lost.</span>'
            f'{more}<span>It isn’t trying to guess USTA bumps. That’s EoY Bump{"" if bump_season() else ", which comes out in July"}.</span>'  # off-season wording (Shirin, 2026-12-03)
            f'{wtn}<a href="{root}faq.html#faq-2">More in the FAQ</a></span></span>')


SINGLES_LEAD = 0.05  # singles this far above shIQ makes a player singles first, whatever they play more of
SINGLES_MIN = 3   # singles (or doubles) lines in the past year that earn that rating a place on the card


def _past_year_lines(rows: list[dict]) -> tuple[int, int]:
    """(singles, doubles) lines played in the past year, mixed left out."""
    since = (date.today() - timedelta(days=365)).timetuple()[:3]
    n = [0, 0]
    for r in rows:
        k = _dk(r["date"])
        if k and tuple(k) >= since and not _row_mixed(r):
            n[0 if "singles" in r["line"].lower() else 1] += 1
    return n[0], n[1]


def _yr_row(info: dict, t: tuple) -> list:
    """A season on the ratings chart: [year, level, letter], then the appeal's direction, then a mid-season
    change's [level before, letter before, how far into the year] (assets/pview.js histSvg). An appeal or self-rate
    also names the level and letter after it: rosters may only show the one before."""
    ap, dq = (info.get("ap") or {}).get(t[0]), (info.get("dq") or {}).get(t[0])
    if dq and len(dq) > 3:
        t, ap, dq = (t[0], *dq[3:5]), None, dq[:3]
    return list(t) + ([ap, dq] if dq else [ap] if ap else [])


def _past_year_mixed(rows: list[dict]) -> int:
    """Mixed lines played in the past year. The calendar year alone would drop everybody's mxQ in January."""
    since = (date.today() - timedelta(days=365)).timetuple()[:3]
    return sum(1 for r in rows if _row_mixed(r) and (k := _dk(r["date"])) and tuple(k) >= since)


def _wl(p) -> str:
    return f"{p[0]}–{p[1]}"


_HIST_N = [0]


def _history_svg(info: dict, bump: dict | None, level, letter, gender: str = "W") -> str:
    """Year-end level step graph (G2, Shirin 2026-12-01): the line blends through each year's level color,
    solid level-colored dots with a white ring, labels in the level color deepened toward ink. Each player's own
    vertical range; a move of k half levels is drawn as k stairs (one riser at 75% of the year span; k risers
    spread evenly from 50% to 80%). A dashed green/red step leads to our estimate for next year when Bump calls a move."""
    g = "M" if gender == "M" else "W"
    ink = "#0E1A2E" if g == "M" else "#2A0E1E"
    cur = info.get("cur_year")
    known = [(y, float(v), (t or "").lower()) for y, v, t in info.get("years") or [] if v is not None and (not cur or y <= cur)]
    est = None
    if bump and bump.get("call") in ("up", "lean_up", "down", "lean_down") and level is not None:
        n = bump.get("levels") or 1
        est = float(level) + (0.5 if "up" in bump["call"] else -0.5) * n
    # any level at all gets the chart: one year-end level is a single dot with its label and year (Shirin,
    # 2026-12-03: off-season, players with one level had lost the whole chart)
    if not known and level is not None:
        known = [(cur or 2026, float(level), (letter or "").lower())]
    if not known:
        return ""
    years = list(range(known[0][0], known[-1][0] + 1))
    if est is not None:
        years.append(years[-1] + 1)
    w = max(140, 44 * len(years))
    vals = [v for _, v, _ in known] + ([est] if est is not None else [])
    lo, hi = min(vals), max(vals)
    span = max(hi - lo, 0.5)
    top, ph = 20, 18  # room for the top label; plot height
    h = top + ph + 18
    xs = {y: 16 + i * (w - 32) / max(1, len(years) - 1) for i, y in enumerate(years)}

    def yv(v):
        return top + (hi - v) / span * ph

    def col(v):
        return GBG[g][_lv_ix(v)][1]

    def lab_col(v):
        return _mix(col(v), ink, .45 if v <= 2.5 else (.30 if v <= 3.0 else .18))

    def step(x0, y0, x1, y1):
        # k half-level moves -> k rounded (4px) stairs: one riser at 75%, or k risers spread 50%..80%
        if abs(y1 - y0) < 0.01:
            return f"L{x1:.1f},{y1:.1f}"
        k = max(1, round(abs(yinv(y1) - yinv(y0)) / 0.5))
        # the last riser lands at least 26px before the next dot, so the line is already at the new level before it
        # reaches that year's label (Shirin, 2026-12-03); roomy charts keep the old 75% / 50%..80% look
        b = min(0.75 if k == 1 else 0.8, max(0.5, 1 - 26 / max(1e-6, x1 - x0)))
        a = max(b - 0.3, 0.35)
        fr = [b] if k == 1 else [a + i * (b - a) / (k - 1) for i in range(k)]
        dy = (y1 - y0) / k
        sg = 1 if dy > 0 else -1
        seg_w = (x1 - x0) * ((b - a) / (k - 1) if k > 1 else 1 - b)
        r = min(4, abs(dy) / 2, seg_w / 2)
        out, yc = [], y0
        for f in fr:
            sx = x0 + (x1 - x0) * f
            yn = yc + dy
            out.append(f"L{sx - r:.1f},{yc:.1f} Q{sx:.1f},{yc:.1f} {sx:.1f},{yc + sg * r:.1f} L{sx:.1f},{yn - sg * r:.1f} "
                       f"Q{sx:.1f},{yn:.1f} {sx + r:.1f},{yn:.1f}")
            yc = yn
        out.append(f"L{x1:.1f},{y1:.1f}")
        return " ".join(out)

    def yinv(yy):
        return hi - (yy - top) / ph * span
    x_first, x_last = xs[known[0][0]], xs[known[-1][0]]
    d = f"M{x_first:.1f},{yv(known[0][1]):.1f}"
    for (y0, v0, _), (y1, v1, _) in zip(known, known[1:]):
        d += " " + step(xs[y0], yv(v0), xs[y1], yv(v1))
    # unique per svg: the phone and desktop graphs share a page, and a gradient inside a hidden svg won't paint
    _HIST_N[0] += 1
    gid = f"hg{_HIST_N[0]}"
    xspan = max(1e-6, x_last - x_first)
    stops = "".join(f'<stop offset="{(xs[y] - x_first) / xspan:.2f}" stop-color="{col(v)}"/>' for y, v, _ in known)
    out = (f'<defs><linearGradient id="{gid}" x1="{x_first:.1f}" x2="{x_last:.1f}" y1="0" y2="0" gradientUnits="userSpaceOnUse">'
           f'{stops}</linearGradient></defs>')
    stroke = f"url(#{gid})" if len(known) > 1 else col(known[0][1])
    out += f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
    if est is not None:
        ly, lv_ = known[-1][0], known[-1][1]
        x0, x1 = xs[ly], xs[years[-1]]
        c = "#1E7B3A" if est > lv_ else "#A33A2E"
        out += (f'<path d="M{x0:.1f},{yv(lv_):.1f} {step(x0, yv(lv_), x1, yv(est))}" fill="none" stroke="{c}" '
                f'stroke-width="1.6" stroke-dasharray="3 3" stroke-linecap="round"/>'
                f'<circle cx="{x1:.1f}" cy="{yv(est):.1f}" r="3" fill="{c}" stroke="#FFFFFF" stroke-width="1.5"/>'
                f'<text x="{x1:.1f}" y="{yv(est) - 8:.1f}" font-size="12" font-weight="500" text-anchor="middle" fill="{c}">{est:.1f}</text>')
    for y, v, t in known:
        out += (f'<circle cx="{xs[y]:.1f}" cy="{yv(v):.1f}" r="4" fill="{col(v)}" stroke="#FFFFFF" stroke-width="1.5"/>'
                f'<text x="{xs[y]:.1f}" y="{yv(v) - 8:.1f}" font-size="12" font-weight="500" text-anchor="middle" fill="{lab_col(v)}">{v:.1f}{t}</text>')
    out += "".join(f'<text x="{xs[y]:.1f}" y="{h - 3}" font-size="11" text-anchor="middle" fill="#8E978B">’{str(y)[2:]}</text>' for y in years)
    return (f'<svg class="hist-svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="Inter, sans-serif" '
            f'style="font-variant-numeric:tabular-nums" role="img" aria-label="Year-end USTA levels">{out}</svg>')


def _bump_html(bump: dict | None, level) -> tuple[str, str]:
    """(value html, confidence) for the EoY Bump column."""
    if not bump or level is None:
        return "", ""
    call = bump.get("call")
    if call == "hold":
        pct, dpct = bump.get("up_chance"), bump.get("down_chance")
        conf = f"holds · {pct}% chance up" if pct else f"holds · {dpct}% chance down" if dpct else "holds"
        return f'<span class="bump">{float(level):.1f}</span>', conf
    if call not in ("up", "lean_up", "down", "lean_down"):
        return "", ""
    up = "up" in call
    n = bump.get("levels") or 1
    to = float(level) + (0.5 if up else -0.5) * n
    sure = call in ("up", "down")
    cls = ("bump-up" if sure else "bump-upm") if up else ("bump-dn" if sure else "bump-dnm")
    return f'<span class="bump {cls}">{_caret(up, n)} {to:.1f}</span>', ("likely" if sure else "maybe")


_FOLDER_ST = {"norcal": "sf"}  # player-page folder -> its area's sitedata code (Shirin, 2026-12-09: Elaine's Nationals row opened Utah)
_STATE_CODES = {"SF": "sf", "SAN FRANCISCO": "sf", "NORTHERN CALIFORNIA": "sf", "NO. CALIFORNIA": "sf", "NV": "nv", "NEVADA": "nv", "UTAH": "ut", "UT": "ut", "IDAHO": "id", "ID": "id", "COLORADO": "co",
                "CO": "co", "MONTANA": "mt", "MT": "mt", "WYOMING": "wy", "WY": "wy", "DC": "dc", "WASHINGTON D.C.": "dc",
                "WASHINGTON DC": "dc", "MD": "md", "MARYLAND": "md", "VA": "va", "VIRGINIA": "va"}


def _site_team(tid):
    return SITE["teams"].get(tid or "")


_LEFTIES = None


def _lefties() -> set:
    global _LEFTIES
    if _LEFTIES is None:
        try:
            _LEFTIES = set(json.load(open(Path(__file__).resolve().parent.parent / "data" / "lefties.json")).get("pages") or [])
        except (OSError, ValueError):
            _LEFTIES = set()
    return _LEFTIES


def _team_href(tid, root):
    t = _site_team(tid)
    if not t:
        return None
    st, y, s, site_tid, _ = t[:5]
    return f"{root}team.html?st={st}&y={y}&s={s}&t={_e(site_tid)}"


def _league_href(tid, root):
    t = _site_team(tid)
    if not t:
        return None
    st, y, s, _, lid = t[:5]
    return f"{root}league.html?st={st}&y={y}&s={s}&l={_e(lid)}"


def _playoff_href(tid, root, stage):
    t = _site_team(tid)
    if not t:
        return None
    st, y, s, _, lid = t[:5]
    return f"{root}playoff.html?st={st}&y={y}&s={s}&c={_e(lid)}-{stage.lower()}"


_TRI = ('<svg width="9" height="8" viewBox="0 0 12 11" aria-hidden="true"><path d="M6 1.2L11 10H1Z" fill="none" '
        'stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg>')
_SEASON_RANK = {"winter": 0, "spring": 1, "summer": 2, "fall": 3}


def _current_season() -> tuple:
    """(year, season) of the newest season any team on the site plays in, e.g. ("2026", "fall")."""
    c = SITE.get("_cur_season")
    if c is None:
        best = max(((int(v[1]), _SEASON_RANK[str(v[2]).lower()]) for v in (SITE.get("teams") or {}).values()
                    if v and len(v) > 2 and str(v[1]).isdigit() and str(v[2]).lower() in _SEASON_RANK), default=None)
        names = {r: n for n, r in _SEASON_RANK.items()}
        c = (str(best[0]), names[best[1]]) if best else ("", "")
        if best:
            SITE["_cur_season"] = c
    return c


def _team_season(st, t) -> str:
    """Season of a team: the site's season, else the league name's, else the month of its first match
    (TPC had no site team, so its season showed blank)."""
    if st and st[2]:
        return str(st[2]).lower()
    x = re.search(r"\b(FALL|SPRING|SUMMER|WINTER)\b", (t.get("full") or "").upper())
    if x:
        return x.group(1).lower()
    lg = (t.get("lg") or "").lower()
    if lg in _SEASON_RANK:
        return lg
    try:
        mo = int(str(t.get("first") or "").split("-")[1]) if "-" in str(t.get("first")) else int(str(t.get("first")).split("/")[0])
    except (ValueError, IndexError):
        return ""
    return "spring" if mo <= 5 else "summer" if mo <= 8 else "fall"


def _team_labels(st, t, season, g="W", href=None):
    """(short season label, long season label, level chip html) for a team row (Teams list C2, 2026-12-01)."""
    lv, lg = t["div"], t.get("lg") or ""
    if lg == "Tri-Level":
        nums = re.findall(r"\d\.\d", (st[4] if st else "") or "") or re.findall(r"\d\.\d", t.get("full") or "")
        chip = tri_chip(nums[0], nums[-1], nums[len(nums) >> 1], g, href) if len(nums) > 1 else lv_chip(lv, g, href)
        return "Tri", "Tri", chip
    chip = lv_chip(lv, g, href)
    if lg == "Weekday":
        # full season word on phones and desktop: the label only shows with Teams expanded (Shirin 2026-12-02)
        lab = f"{season.title()} Wkday" if season else "Wkday"
        return lab, lab, chip
    if lg and lg not in ("Fall", "Spring", "Summer", "Winter", "18+"):
        return lg, lg, chip
    return season.title(), season.title(), chip


def _pd_json(pd: dict) -> str:
    """Page data for assets/pview.js, safe inside a <script> element."""
    return json.dumps(pd, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def wtn_title(name: str) -> str:
    """The popup's WTN heading, named for the player: "Nabil's World Tennis Number" (Shirin, 2026-12-23).
    A bare initial ("A Merkin") isn't a first name, so it stays unnamed."""
    first = (name or "").split(" ")[0]
    return f"{_e(first)}’s World Tennis Number" if len(first.strip(".")) > 1 else "World Tennis Number"


def page_title(name: str, lvl, place: str) -> str:
    """"Aaron Girvin, 4.5, Las Vegas, NV · Tennis Menace": what people search for (Shirin, 2026-12-25). Places that
    are TennisLink's own labels read as real ones ("Region_8" is Florida; "National" isn't a place)."""
    place = re.sub(r"\bRegion_\d+", "Florida", place or "", flags=re.I)
    place = re.sub(r"\bNo\. California", "Northern California", place, flags=re.I)
    if place.lower() == "national":
        place = ""
    return ", ".join(x for x in (name, f"{float(lvl):.1f}" if lvl is not None else "", place) if x) + " · Tennis Menace"


def player_html(p: dict, info: dict, history: list[dict], link_for, abbrev_team, renamed_label=None) -> str:
    """A player page: the header and summary card as plain HTML (search engines, first paint), plus the player's data
    as inline JSON that assets/pview.js renders into the year-end chart, Teams / Partners cards and match table
    (template + data, Shirin 2026-12-03: UI changes ship as a pview.js / site.css edit, no page rebuild)."""
    root = "../../"
    gender = info.get("gender") or "F"
    g = "M" if gender == "M" else "W"
    from engine.normalize import name_case
    name = name_case(p["name"])
    _pg = str(info.get("page") or "").split("/")
    _fd = _FOLDER_ST.get(_pg[1], _pg[1]) if len(_pg) > 2 else ""  # players/norcal/ = NorCal's area file (sf)
    home_st = _fd if len(_fd) == 2 else _STATE_CODES.get(str(info.get("state") or p.get("state") or "").upper(), "")
    # ---- ratings
    from engine.ntrp_defs import parse_ntrp
    lvl, letter = info.get("cur_level", info.get("level")), info.get("cur_type", info.get("rating_type"))
    if lvl is None:
        lvl, letter = parse_ntrp(p.get("ntrp_rating"))
    bump = (info.get("bump") or {}) if bump_season() else {}  # forecasts only Jul-Nov (engine/season.py)
    usta = (f'{float(lvl):.1f}{(letter or "").lower()}' if lvl is not None else "—")
    bval, bconf = _bump_html(bump, lvl)
    # ---- records (latest year with matches)
    played = [r for r in history if not r.get("wko") and not r.get("void")]
    # a player with no crawled match (on a year-end list only) shows no empty Matches table (Shirin, 2026-12-16)
    no_m = "" if history else ' style="display:none"'
    years = sorted({_year(r["date"]) for r in history if _year(r["date"])})
    ly = years[-1] if years else ""
    cur = [r for r in played if _year(r["date"]) == ly]
    tot = [sum(r["won"] for r in cur), sum(not r["won"] for r in cur)]

    def split(kind):
        rows = [r for r in cur if (("singles" in r["line"].lower()) == (kind == "s"))]
        return [sum(r["won"] for r in rows), sum(not r["won"] for r in rows)]
    s_tot, d_tot = split("s"), split("d")
    has_s, has_d = bool(s_tot[0] or s_tot[1]), bool(d_tot[0] or d_tot[1])
    only_one = has_s != has_d
    sq = p.get("global_rating")
    try:
        sq = float(sq) if sq not in (None, "", "None") else None
    except ValueError:
        sq = None
    w = p.get("wtn") if isinstance(p.get("wtn"), dict) else None

    # ---- page data: links resolved here; labels, chips, cards and rows are drawn by pview.js
    tt, tt_ix = [], {}

    def tix(tid):
        """Index of a team in the page's team table ([st, year, season, site team id, league id]), -1 = no page."""
        t = _site_team(tid)
        # another section's playoff team: its roster-only page, in the player's own state's file when it has one,
        # even if another state's file links it too (Shirin, 2026-12-09: Elaine's Nationals opponents opened Utah)
        ts = (SITE.get("team_states") or {}).get(tid or "") or {}
        if ts.get(home_st) and (not t or t[0] != home_st):
            t = ts[home_st]
        elif not t:
            t = next(iter(ts.values()), None)
        if not t:
            return -1
        k = tid or ""
        if k not in tt_ix:
            tt_ix[k] = len(tt)
            tt.append(list(t[:5]))
        return tt_ix[k]
    pp, pp_ix = [], {}

    def pix(n, key):
        """Index of a person in the page's people table ([name, page link])."""
        h = (link_for(key) if key else None) or link_for(n)
        nd = name_case(n)
        k = (nd, h)
        if k not in pp_ix:
            pp_ix[k] = len(pp)
            pp.append([nd, h] if h else [nd])
        return pp_ix[k]

    # teams (latest year): season + level label, team, record (Shirin v221-v235)
    teams = {}
    # a team she was disqualified from still lists (its lines are left out of her W-L, not off the card;
    # Shirin, 2026-12-08: Kimberly Lippisch's 2.5 teams were missing)
    for r in [r for r in history if not r.get("wko")] or history:
        if _year(r["date"]) != ly or r.get("league") in POSTSEASON:
            continue
        k = r.get("my_tid") or r.get("my_team")
        teams.setdefault(k, {"div": r["div"], "name": r.get("my_team", ""), "lg": r.get("league", ""), "tid": r.get("my_tid"),
                             "first": r["date"], "full": r.get("league_full", ""), "mx": _row_mixed(r)})
    trows = []
    for k, t in teams.items():
        st = _site_team(t["tid"])
        season = _team_season(st, t)
        rec = st[5:7] if st and len(st) > 6 else (SITE.get("crawl_rec") or {}).get(t["tid"] or "")
        try:
            lvn = float(re.sub(r"[^0-9.]", "", t["div"]) or 0)
        except ValueError:
            lvn = 0
        x = {"s": season, "v": t["div"], "nm": abbrev_team(t["name"]), "t": tix(t["tid"])}
        if t["lg"]:
            x["lg"] = t["lg"]
        if t["mx"]:
            x["x"] = 1
        if t["lg"] == "Tri-Level":
            x["nu"] = re.findall(r"\d\.\d", (st[4] if st else "") or "") or re.findall(r"\d\.\d", t.get("full") or "")
        if rec:
            x["r"] = list(rec)
        trows.append((-_SEASON_RANK.get(season, -1), -lvn, x["nm"], x))
    trows.sort(key=lambda z: z[:3])
    # partners of all time, most matches together first, then most wins, then name (Shirin, 2026-12-02)
    # one partner can reach the page under two ids (a TennisLink id and a crawl alias) that open the same page:
    # group by the page they open and keep the id that has a rating (Shirin, 2026-12-04: Kyle Knecht listed
    # Nicole Reyes twice, "4.0c · 13–2" and an unrated "5–0")
    by_link = {}
    for r in history:
        for i, n in enumerate(r.get("partners") or []):
            pid = (r.get("partner_ids") or [None] * 9)[i]
            h = (link_for(pid) if pid else None) or link_for(n)
            if not h or not pid:
                continue
            best = by_link.get(h)
            pi = SITE["people"].get(pid) or {}
            rank = (bool(pi.get("usta")), pi.get("shiq") is not None, bool(pi))
            if best is None or rank > best[0]:
                by_link[h] = (rank, pid)

    def canon(pid, n):
        h = (link_for(pid) if pid else None) or link_for(n)
        return by_link[h][1] if h in by_link else pid

    def canon_ids(r):
        ids = r.get("partner_ids") or []
        return [canon(z, n) for z, n in zip(ids, r.get("partners") or [])] + list(ids[len(r.get("partners") or []):])
    pa = defaultdict(lambda: {"w": 0, "l": 0, "d": 0.0, "n": "", "id": None, "c": 0})
    for r in played:
        if r.get("league") is None or not r.get("partners"):
            continue
        cids = canon_ids(r)
        # the card names the first partner only, so a crawl line that lists two partners counts for the first
        key = cids[0] if cids and cids[0] else r["partners"][0]
        e = pa[key]
        e["w" if r["won"] else "l"] += 1
        if r.get("sq"):
            e["d"] += r["sq"][1] - r["sq"][0]
        if r.get("sq") or not _row_mixed(r):
            e["c"] += 1  # lines with a rating change: shIQ, or mxQ in mixed (Shirin, 2026-12-29); none = a dash
        e["n"] = name_case(r["partners"][0])
        e["id"] = (cids or [None])[0]
    partners = []
    for key, e in sorted(pa.items(), key=lambda kv: (-(kv[1]["w"] + kv[1]["l"]), -kv[1]["w"], kv[1]["n"])):
        pi = SITE["people"].get(e["id"] or "") or {}
        x = {"p": pix(e["n"], e["id"]), "w": e["w"], "l": e["l"], "d": e["d"], "c": e["c"], "g": _own_g(pi, g)}
        if pi.get("usta"):
            x["u"] = pi["usta"]
        if pi.get("shiq") is not None:
            x["q"] = pi["shiq"]
        partners.append(x)
    # matches, newest first
    rows = []
    for r in reversed(history):
        x = {"d": r["date"], "v": r["div"], "n": r["line"], "w": 1 if r["won"] else 0}
        lg = r.get("league", "")
        if lg:
            x["l"] = lg
        if r.get("league_sub"):
            x["ls"] = r["league_sub"]
        if r.get("sq"):
            x["q"] = list(r["sq"])
        if r.get("sq_pre") is not None:
            x["qp"] = r["sq_pre"]
        # singles lines: singles rating [going in, after] for this player ("sg") and each opponent ("os"),
        # display scale, no no-singles penalty (Shirin, 2026-12-23: a singles line shows the singles rating)
        if r.get("ssq") and not r.get("wko"):
            x["sg"] = list(r["ssq"])
        if any(r.get("opp_s") or []) and not r.get("wko"):
            x["os"] = [list(v) if v else None for v in r["opp_s"]]
        mixed = _row_mixed(r)
        if mixed:
            x["x"] = 1
        if r.get("wko"):
            x["k"] = 1
        if r.get("no_win"):
            x["nw"] = 1  # played, winner unknown: no W/L, but not drawn as a default
        if r.get("void"):  # a plain (DQ) keeps its result and counts (Shirin, 2026-12-28); only a * line is out
            x["dq"] = 1
            if r.get("awarded") in (True, False):
                x["aw"] = 1 if r["awarded"] else 0  # given to this player's side, or taken from it; w stays as played
        if r.get("score"):
            x["s"] = r["score"]
            if not r.get("wko") and not r.get("no_win") and _retire.is_retired(r["score"], r.get("league_full"), r.get("status")):
                x["rt"] = 1  # the losing side retired (Shirin, 2026-12-14)
            tm = not r.get("wko") and not r.get("no_win") and _retire.is_timed(r["score"], r.get("league_full"), r.get("status"))
            if tm:
                x["tm"] = tm  # time ran out: a clock beside that set, counted from the end (Shirin, 2026-12-28)
        dqs = set(r.get("dq") or [])  # disqualified players: a DQ tag after the name (Shirin, 2026-12-02)
        if name in dqs:
            x["md"] = 1
        stars = set(r.get("star") or [])  # a bare "*": lost the line to the opponents without a DQ
        if name in stars:
            x["ms"] = 1

        def side(ns, ids, rts, ds):
            out = []
            for i, n in enumerate(ns or []):
                rt = (rts or [None] * 9)[i]
                d = (ds or [None] * 9)[i] if rt else None
                out.append([pix(n, (ids or [None] * 9)[i]), rt, d] + ([1] if n in dqs else [2] if n in stars else []))  # 1 = DQ, 2 = bare *
            return out
        if r.get("partners"):
            x["p"] = side(r.get("partners"), r.get("partner_ids"), r.get("partner_r"), r.get("partner_d"))
        if r.get("opps"):
            x["o"] = side(r.get("opps"), r.get("opp_ids"), r.get("opp_r"), r.get("opp_d"))
        if not r.get("wko"):
            # every line: each player's NTRP at the time, in their own gender's ink, before their rating
            # (Shirin, 2026-12-24; mixed lines had it from 2026-12-04)
            from engine import build_site as _bs
            yr = int(_year(r["date"]) or 0)

            def usta_at(cp):
                cp = _bs.ALIAS.get(cp, cp) if cp else cp
                u = cp and (_bs.LINE_U.get((r.get("mid") or "", cp)) or _bs.SEASON_U.get((cp, yr)))
                return [u, _bs.GENDER.get(cp) or ""] if u else 0
            for key, ids in (("pu", r.get("partner_ids")), ("ou", r.get("opp_ids"))):
                us = [usta_at(z) for z in (ids or [])]
                if any(us):
                    x[key] = us
            mu = usta_at(info.get("cpid"))
            if mu:
                x["mu"] = mu
        if not r.get("wko") and not r.get("no_win"):
            # this player's side's chance before the line, from the season page's line "p" (Shirin, 2026-12-19)
            from engine import build_site as _bs
            cp = info.get("cpid")
            c = _bs.LINE_P.get((r.get("mid") or "", _bs.ALIAS.get(cp, cp))) if cp else None
            if c is not None:
                x["c"] = c
        x["mt"], x["mh"] = abbrev_team(r.get("my_team", "")), tix(r.get("my_tid"))
        x["ot"], x["oh"] = abbrev_team(r.get("opp_team", "")), tix(r.get("opp_tid"))
        mid = r.get("mid") or ""
        mt = _site_team(r.get("my_tid")) or (SITE.get("matches") or {}).get(mid)  # playoff rows: by the match itself
        # a Sectionals/Nationals match sits in every playing state's file: link the player's own state's copy,
        # so the click keeps their state (Shirin, 2026-12-03: Suzette's 11/6 row opened Wyoming)
        mt = ((SITE.get("match_states") or {}).get(mid) or {}).get(home_st) or mt
        if mt and mid and mid in (SITE.get("matches") or {mid: 1}):
            x["u"], x["m"] = list(mt[:3]), mid
        x["pt"] = "|".join(z for z in canon_ids(r) if z) or ("S" if not r.get("partners") else "|".join(r.get("partners") or []))
        if lg == "Tri-Level":
            # a Tri-Level line shows the whole flight's range ("3.5–4.5", "6.0–8.0"), like the Leagues page
            # (Shirin, 2026-12-03 for mixed; 2026-12-04 for women's and men's too)
            x["fn"] = sorted({z for z in re.findall(r"(?<![\d.])(\d\.\d)(?![\d.])", f'{r.get("flight", "")} {r.get("league_full", "")}')}, key=float)
        rows.append(x)
    # teams being formed in registration (next year's rosters, no matches yet; Shirin, 2026-12-12)
    rteams = []
    for r in (SITE.get("reg") or {}).get(info.get("page") or "", []):
        k = "reg:" + r[0] + "|" + r[3]
        if k not in tt_ix:
            tt_ix[k] = len(tt)
            tt.append(list(r[:5]))
        x = {"s": r[2], "v": r[6], "nm": abbrev_team(r[5]), "t": tt_ix[k], "lg": r[7], "y": r[1]}
        if r[8] == "X":
            x["x"] = 1
        rteams.append(x)
    rteams.sort(key=lambda x: (x["y"], _SEASON_RANK.get(x["s"], 9), "x" in x, x["lg"], x["v"]))
    cy, cur_season = _current_season()
    # Winter follows fall: last fall's teams stay on the card (many still have matches in January) until the player
    # has a line this winter, or spring starts. Without this, one winter result anywhere empties every Teams card.
    if cur_season == "winter" and ly == str(int(cy or 0) - 1) and any(z[3]["s"] == "fall" for z in trows):
        cy, cur_season = ly, "fall"
    _cy = info.get("cur_year")
    pd = {"v": 1, "g": g, "nm": name, "ly": ly, "cs": [cy, cur_season], "cy": _cy,
          "yrs": [_yr_row(info, t) for t in (info.get("years") or [])], "lv": float(lvl) if lvl is not None else None, "lt": letter or "",
          "bp": {k: bump[k] for k in ("call", "levels") if bump.get(k) is not None} if bump else None, "bv": 1 if bval else 0,
          "tt": tt, "pp": pp, "T": [z[3] for z in trows], **({"RT": rteams} if rteams else {}), "P": partners, "R": rows}

    # ---- summary card (plain HTML; phone and desktop show the same card, Shirin 2026-12-03)
    # S / D records open the explorer on this player's singles lines or doubles pairs (Shirin, 2026-12-08)
    from urllib.parse import urlencode
    _xcp = info.get("cpid")
    if _xcp and home_st:
        pd["xw"] = [home_st.lower(), _xcp]  # January's 12-month record links there too (assets/pview.js)

    def _xp(lab):
        if not (_xcp and home_st):
            return ""
        h = {"v": "sg" if lab == "S" else "db", "with": _xcp}
        if ly:
            h = {"y": ly, **h}
        return _e(f"{root}explorer.html?st={home_st.lower()}#" + urlencode(h))
    wtn_tip = ""
    if w:
        # WTN is only in the rating's popup, off the card (Shirin, 2026-12-23)
        _ws = [(lab, w[f]["ntrp"]) for f, lab in (("singles", "Singles"), ("doubles", "Doubles")) if w.get(f) and w[f].get("ntrp") is not None]
        if _ws:
            wtn_tip = f"<b>{wtn_title(name)}</b><span>" + " &nbsp; ".join(f"{lab} {float(v):.2f}" for lab, v in _ws) + "</span>"
    # one main rating, the rest as small asides under it (Shirin's M3, 2026-12-23): doubles leads, unless the past
    # year has at least 3 singles lines and either as many singles as doubles (mixed doesn't count) or a clearly higher singles
    # rating (Nabil Nassri). A singles rating
    # always sits on the soft wash, as in the match table.
    ss = (SITE["people"].get(info.get("cpid") or "") or {}).get("ssq")
    n_s, n_d = _past_year_lines(played)
    s_first = ss is not None and n_s >= SINGLES_MIN and (n_s >= n_d or (sq is not None and ss - sq >= SINGLES_LEAD - 1e-9))
    if only_one:
        sd = "No singles" if has_d else "No doubles"
    elif has_s and has_d:  # the record's aside is the same kind as the rating's
        lab, word, rec_ = ("D", "Doubles", d_tot) if s_first else ("S", "Singles", s_tot)
        sd = f'{word} {_wl(rec_)}'
        if _xp(lab):
            sd = f'<a class="sdl" href="{_xp(lab)}">{sd}</a>'
    else:
        sd = ""
    # the rating's date under it, M/YYYY ("12/2025"), like USTA lists it next to the name (Shirin, 2026-12-10)
    _rd = re.match(r"(\d{1,2})/\d{1,2}/(\d{4})$", str(info.get("cur_date") or info.get("rating_date") or "").strip())
    rdate = f"{int(_rd.group(1))}/{_rd.group(2)}" if _rd and lvl is not None else ""
    m_cols = (f'<div class="mc"><span class="l">USTA</span><span class="v">{_e(usta)}</span>'
              f'<span class="s">{(bval + " " + _e(bconf)) if bval else (_e(rdate) or "&nbsp;")}</span></div>')
    if cur:
        m_cols += f'<span class="msep"></span><div class="mc"><span class="l">{_e(ly)}</span><span class="v">{_wl(tot)}</span><span class="s">{sd or "&nbsp;"}</span></div>'
    mq = _mxq_now(info.get("cpid"))
    n_mx = max(sum(1 for r in cur if _row_mixed(r)), _past_year_mixed(played))
    qk = {"F": "q-w", "M": "q-m"}.get(info.get("gender") or "", "")
    if sq is not None:
        aside = []
        if s_first and n_d >= SINGLES_MIN:
            aside.append(f'Doubles <span class="rq">{sq:.2f}</span>')
        elif not s_first and ss is not None and n_s >= SINGLES_MIN:
            aside.append(f'Singles <span class="rq rs">{ss:.2f}</span>')
        if mq is not None and n_mx >= MXQ_HEADER_LINES:  # plays a lot of mixed
            aside.append(f'{_mxq_tip(root)} <span class="rq q-x">{mq:.2f}</span>')
        m_cols += (f'<span class="msep"></span><div class="mc {qk}"><span class="l">{_sq_tip(root, wtn=wtn_tip)}</span>'
                   f'<span class="v"><span class="rq{" rs" if s_first else ""}">{ss if s_first else sq:.2f}</span></span>'
                   f'<span class="s asd">{"".join(f"<span>{a}</span>" for a in aside) or "&nbsp;"}</span></div>')
    elif mq is not None:
        # a mixed-only player has no shIQ: their mxQ takes its place (Shirin, 2026-12-11: Tim Bavaro)
        m_cols += (f'<span class="msep"></span><div class="mc"><span class="l">{_mxq_tip(root, wtn_tip)}</span>'
                   f'<span class="v"><span class="rq q-x">{mq:.2f}</span></span><span class="s">&nbsp;</span></div>')
    m_sum = f'<div class="card msum"><div class="mcols">{m_cols}</div></div>'
    from engine.home_place import city_state as _city_state
    city_state = _city_state(info, p)
    gword = {"F": "Woman", "M": "Man"}.get(info.get("gender") or "", "")  # unknown (mixed only, no list row): say nothing
    # where they play, in states split into areas: "Arlington, VA · NOVA", most teams first (Shirin, 2026-12-28)
    sub = " · ".join(x for x in (city_state, ", ".join(info.get("areas") or []) or gword) if x)
    follow = json.dumps({"id": "p:" + p.get("id", ""), "type": "player", "page": info.get("page") or f'players/nv/{p.get("id", "")}.html',
                         "n": name, "pid": info.get("cpid")})
    # the follow star rides with the last word of the name, so it never wraps onto a line by itself
    # (Shirin, 2026-12-03)
    # (a hyphenated last name may still break after its last hyphen: "LaGrange-" / "Miranda ☆")
    # lefties (Shirin's list, data/lefties.json) get her Charlie's Angels L hand, in muted gold, at the end of the
    # city and gender line under the name (2026-12-09, moved off the name 2026-12-10)
    page = info.get("page") or f'players/nv/{p.get("id", "")}.html'
    lefty = (f'<img class="lefty" src="{root}assets/lefty.png" alt="Lefty" width="17" height="24">'
             if page in _lefties() else "")
    _cut = max(name.rfind(" "), name.rfind("-")) + 1
    name_head, name_last = name[:_cut], name[_cut:]
    star = (f'<button class="star" type="button" data-follow="{_e(follow)}" aria-label="Follow: show on your homepage">'
            '<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.75 5.57 6.15.9-4.45 4.33 1.05 6.12L12 16.83l-5.5 2.89 1.05-6.12L3.1 9.27l6.15-.9z" fill="none" stroke="#8E978B" stroke-width="1.4" stroke-linejoin="round"/></svg></button>')
    area = f' data-area="{info["area"]}"' if info.get("area") else ""  # the State pill names it
    head = head_html(page_title(name, lvl, city_state), root, extra="\n" + canonical_html(page))
    # pview.js swaps each <i data-pv> slot for its part of the page, before site.js and player.js run
    return f"""{head}
<body data-page="player" data-g="{g}"{area}>{header_html(root)}
<main id="main">
<section class="sec phd">
  <div class="who"><h1 class="t">{_e(name_head)}<span class="nmw">{_e(name_last)} {star}</span></h1><div class="sub">{_e(sub)}{lefty}</div><i data-pv="dh"></i></div><i data-pv="mh"></i>
  <div class="pcards">{m_sum.replace('class="card msum"', 'class="card msum dsum"', 1)}</div>
</section>
<section class="sec row pdesk" style="gap:16px"><i data-pv="dc"></i></section>
<section class="sec pmob">{m_sum}<i data-pv="mc"></i></section>
<section class="sec mtop"{no_m}><div class="mtt"><h2>Matches</h2><span class="mrec" id="cnt"></span></div>
<div class="mfil"><nav class="chips" id="pf"></nav><span class="qwrap"><svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#8E978B" stroke-width="2" fill="none"/><path d="M16.5 16.5L21 21" stroke="#8E978B" stroke-width="2"/></svg><input type="search" id="mq" placeholder="Filter partner, opponent, team" aria-label="Filter partner, opponent, team" autocomplete="off"><button type="button" id="mqx" class="qx" aria-label="Clear search" hidden>×</button></span><span class="colw"><button class="colbtn" id="colbtn" type="button" aria-haspopup="true">Columns ▾</button><span class="menu colmenu" id="colmenu" hidden style="right:0;left:auto"></span></span>
</div></section>
<section class="sec last"{no_m}><div class="card mcard">
<div class="scroll-x"><table class="pm pinhead"><thead><tr><th class="c-date"><span class="hl">Date</span></th><th class="c-lv"><span class="hl">Level</span></th><th class="c-lg"><span class="hl">League</span></th><th class="c-line"><span class="hl">Line</span></th>
<th class="c-pt">Partner</th><th class="c-sc"><span class="hl">Score</span></th><th class="c-op">Opponents</th></tr></thead>
<tbody data-pv="tb"></tbody></table></div></div></section>
</main>
<script type="application/json" id="pd">{_pd_json(pd)}</script>
<script src="{root}assets/pview.js"></script>
<script src="{root}sitedata/states.js"></script>
<script src="{root}assets/site.js"></script>
<script src="{root}assets/player.js"></script>
</body></html>
"""
