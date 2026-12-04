"""
engine/player_page.py
Player page in the redesigned layout (design board "Landing C", v209, 2026-11-30):

  header   name + follow star, "City, ST · Woman"
  cards    USTA + EoY Bump (with a year-end history graph and a dashed step to
           our estimate), the season Record (Singles / Doubles by level), and
           shIQ (with WTN singles / doubles when USTA has them)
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
import html as _html
import json
import re
from collections import defaultdict

from engine.site_pages import head_html, header_html, asset_v

POSTSEASON = ("Playoff", "Districts", "Sectionals", "Nationals")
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
    if x > 5:
        i = round((min(9, max(5, x)) - 5) * 5 / 4)
    else:
        i = round((min(5, max(2.5, x)) - 2.5) * 2)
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
    bg = (f"linear-gradient(90deg,{_mix(G[_lv_ix(a)][1], None, .65)} 0%,{_mix(G[_lv_ix(b)][1], None, .45)} 50%,"
          f"{_mix(G[_lv_ix(c)][1], None, .42)} 100%)")
    tag = f'a href="{_e(href)}"' if href else "span"
    return (f'<{tag} class="lv lvt" style="background:{bg};color:{"#14284A" if g == "M" else "#4A1232"}" '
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


def _sd_pair(lab: str, val: str) -> str:
    """[S] 4-5 / [D] 17-3: a small line-style chip (S1's dark chip, D2's light one) before the value (Shirin, 2026-12-03)."""
    return f'<span class="sdp"><span class="ln sdc ln-{"S1" if lab == "S" else "D2"}">{lab}</span>{val}</span>'


def _score(score: str, won: bool) -> str:
    """Sets from the player's side, one per line; sets she won on a win are green,
    sets she lost on a loss are red."""
    sets = (score or "").split()
    nums = [tuple(map(int, x.split("-"))) if re.fullmatch(r"\d+-\d+", x) else None for x in sets]
    a = sum(1 for n in nums if n and n[0] > n[1])
    b = sum(1 for n in nums if n and n[1] > n[0])
    flip = (a >= b) != won
    out = []
    for x, n in zip(sets, nums):
        if n is None:
            out.append(f'<span class="set">{_e(x)}</span>')
            continue
        mine, theirs = (n[1], n[0]) if flip else n
        cls = " sw" if won and mine > theirs else (" sl" if not won and mine < theirs else "")
        out.append(f'<span class="set{cls}">{mine}-{theirs}</span>')
    return "".join(out)


def _sq_tip(root: str, extra: str = "") -> str:
    """shIQ label that opens a tooltip on hover/focus (desktop) or tap (phone); never a link (Shirin, 2026-12-02)."""
    more = f'<span>{extra}</span>' if extra else ""
    return ('<span class="tt" tabindex="0" role="button" aria-label="What is shIQ?"><span class="tq">sh<span class="iq">I</span>Q</span>'
            '<span class="ttb" hidden><b>sh<span class="iq">I</span>Q: who wins</b>'
            '<span>Our rating of how strong a player is right now, built to predict who wins a line. It moves after every line won or lost.</span>'
            f'{more}<span>It isn’t trying to guess USTA bumps. That’s EoY Bump{"" if bump_season() else ", which comes out in July"}.</span>'  # off-season wording (Shirin, 2026-12-03)
            f'<a href="{root}faq.html#faq-2">More in the FAQ</a></span></span>')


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


_STATE_CODES = {"NV": "nv", "NEVADA": "nv", "UTAH": "ut", "UT": "ut", "IDAHO": "id", "ID": "id", "COLORADO": "co",
                "CO": "co", "MONTANA": "mt", "MT": "mt", "WYOMING": "wy", "WY": "wy"}


def _site_team(tid):
    return SITE["teams"].get(tid or "")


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


def player_html(p: dict, info: dict, history: list[dict], link_for, abbrev_team, renamed_label=None) -> str:
    root = "../../"
    gender = info.get("gender") or "F"
    g = "M" if gender == "M" else "W"
    from engine.normalize import name_case
    name = name_case(p["name"])
    _pg = str(info.get("page") or "").split("/")
    home_st = _pg[1] if len(_pg) > 2 and len(_pg[1]) == 2 else _STATE_CODES.get(str(info.get("state") or p.get("state") or "").upper(), "")
    # ---- ratings
    from engine.ntrp_defs import parse_ntrp, RATING_TYPES
    lvl, letter = info.get("cur_level", info.get("level")), info.get("cur_type", info.get("rating_type"))
    if lvl is None:
        lvl, letter = parse_ntrp(p.get("ntrp_rating"))
    bump = (info.get("bump") or {}) if bump_season() else {}  # forecasts only Jul-Nov (engine/season.py)
    usta = (f'{float(lvl):.1f}{(letter or "").lower()}' if lvl is not None else "—")
    rdate = _mdy(info.get("cur_date", info.get("rating_date")) or "")
    bval, bconf = _bump_html(bump, lvl)
    hist_svg = _history_svg(info, bump, lvl, letter, g)
    _cy = info.get("cur_year")
    _yrs = [t for t in (info.get("years") or []) if t[1] is not None and (not _cy or t[0] <= _cy)]
    # phone: as many years as fit beside the name (Shirin, 2026-12-02). One graph per length,
    # shortest first; player.js shows the longest that fits.
    if _yrs:
        _base = min(len(_yrs), 2 if bval else 3)
        _vars = [_history_svg(dict(info, years=_yrs[-k:]), bump, lvl, letter, g) for k in range(_base, len(_yrs) + 1)]
        m_hist = "".join(f'<span class="mhv"{"" if i == 0 else " hidden"}>{v}</span>' for i, v in enumerate(_vars) if v)
    else:
        m_hist = hist_svg
    usta_card = (f'<div class="card pc pc-usta">'
                 f'<div class="pc-2"><div><div class="l">USTA</div><div class="v">{_e(usta)}</div><div class="s">{_e(rdate) or "&nbsp;"}</div></div>'
                 + (f'<div><div class="l">EoY Bump</div><div class="v">{bval}</div><div class="s">{_e(bconf)}</div></div>' if bval else "")
                 + '</div></div>')
    # ---- records (latest year with matches)
    played = [r for r in history if not r.get("wko") and not r.get("dq")]
    years = sorted({_year(r["date"]) for r in history if _year(r["date"])})
    ly = years[-1] if years else ""
    cur = [r for r in played if _year(r["date"]) == ly]
    tot = [sum(r["won"] for r in cur), sum(not r["won"] for r in cur)]

    def split(kind):
        rows = [r for r in cur if (("singles" in r["line"].lower()) == (kind == "s"))]
        byl = defaultdict(lambda: [0, 0])
        for r in rows:
            byl[r["div"]][0 if r["won"] else 1] += 1
        return [sum(r["won"] for r in rows), sum(not r["won"] for r in rows)], byl
    s_tot, s_by = split("s")
    d_tot, d_by = split("d")
    lvls = sorted(set(s_by) | set(d_by), key=lambda x: (len(x), x))
    rec_rows = ""
    has_s, has_d = bool(s_tot[0] or s_tot[1]), bool(d_tot[0] or d_tot[1])
    only_one = has_s != has_d
    for lab, t, by in (("Singles", s_tot, s_by), ("Doubles", d_tot, d_by)):
        if not (t[0] or t[1]):
            if only_one:  # say what's missing instead of repeating the record (Shirin, 2026-12-02)
                rec_rows += f'<span class="l2">{lab}</span><span class="rv b mut">∅</span>' + "<span></span>" * (2 * len(lvls) if len(lvls) > 1 else 0)
            continue
        if only_one and len(lvls) <= 1:
            continue
        cells = "".join(f'<span class="rl">{_e(lv)}</span><span class="rv">{_wl(by[lv]) if lv in by else ""}</span>' for lv in lvls) if len(lvls) > 1 else ""
        row = f'<span class="l2">{lab}</span><span class="rv b">{_wl(t)}</span>{cells}'
        k = row.rfind('<span class="rv')
        rec_rows += row[:k] + row[k:].replace('class="rv', 'class="rv end', 1)
    ncol = 2 + (2 * len(lvls) if len(lvls) > 1 else 0)
    rec_card = (f'<div class="card pc pc-rec"><div class="pc-top"><span class="l">{_e(ly)}</span><span class="big">{_wl(tot)}</span></div>'
                f'<div class="pc-grid" style="grid-template-columns:repeat({ncol}, max-content)">{rec_rows}</div></div>') if cur else ""
    # ---- shIQ card
    sq = p.get("global_rating")
    try:
        sq = float(sq) if sq not in (None, "", "None") else None
    except ValueError:
        sq = None
    w = p.get("wtn") if isinstance(p.get("wtn"), dict) else None
    sq_rows = ""
    if w:
        for f, lab in (("singles", "WTN singles"), ("doubles", "WTN doubles")):
            x = w.get(f)
            if x and x.get("ntrp") is not None:
                sq_rows += f'<span class="l2">{lab}</span><span class="rv">{float(x["ntrp"]):.2f}</span>'
    elif p.get("shiq_singles") not in (None, "", "None"):
        try:
            sq_rows += f'<span class="l2">Singles</span><span class="rv">{float(p["shiq_singles"]):.2f}</span>'
        except ValueError:
            pass
    sq_card = (f'<div class="card pc pc-sq"><div class="pc-top"><span class="l">{_sq_tip(root)}</span><span class="big">{sq:.2f}</span></div>'
               f'<div class="pc-grid" style="grid-template-columns:max-content max-content">{sq_rows}</div></div>') if sq is not None else ""
    # ---- teams (latest year): season + level label, team, record (Shirin v221-v235)
    teams = {}
    for r in played if played else history:
        if _year(r["date"]) != ly or r.get("league") in POSTSEASON:
            continue
        k = r.get("my_tid") or r.get("my_team")
        t = teams.setdefault(k, {"div": r["div"], "name": r.get("my_team", ""), "lg": r.get("league", ""), "tid": r.get("my_tid"),
                                 "first": r["date"], "full": r.get("league_full", ""), "mx": _row_mixed(r)})
    trows = []
    for k, t in teams.items():
        st = _site_team(t["tid"])
        season = _team_season(st, t)
        lab_s, lab_l, chip = _team_labels(st, t, season, "X" if t["mx"] else g, _league_href(t["tid"], root))
        rec = st[5:7] if st and len(st) > 6 else (SITE.get("crawl_rec") or {}).get(t["tid"] or "")
        try:
            lvn = float(re.sub(r"[^0-9.]", "", t["div"]) or 0)
        except ValueError:
            lvn = 0
        trows.append({"season": season, "srank": _SEASON_RANK.get(season, -1), "lv": lvn, "s": lab_s, "l": lab_l, "chip": chip,
                      "nm": abbrev_team(t["name"]), "th": _team_href(t["tid"], root), "lh": _league_href(t["tid"], root), "rec": rec})
    trows.sort(key=lambda x: (-x["srank"], -x["lv"], x["nm"]))

    def _hr(cells, href, cls=""):
        # one row of a list card: subgrid wrapper so the whole line can take a hover wash and a click target
        c = " ".join(x for x in ("hr", cls) if x)
        return f'<div class="{c}"' + (f' data-href="{_e(href)}"' if href else "") + f'>{cells}</div>'

    def _trow(x, lab, cls=""):
        nm_h = f'<a href="{x["th"]}">{_e(x["nm"])}</a>' if x["th"] else _e(x["nm"])
        return _hr(f'<span class="tl">{_e(lab)}</span><span class="tc">{x["chip"]}</span>'
                   f'<span>{nm_h}</span><span class="tr">{_wl(x["rec"]) if x["rec"] else ""}</span>', x["th"], cls)
    TOPN = 3
    cy, cur_season = _current_season()
    n_cur = sum(1 for x in trows if str(ly) == cy and x["season"] == cur_season)
    all_cur = n_cur > 0
    # Partners: partners of all time, most matches together first, then most wins, then name; at least 3,
    # or as many as this season's teams (Shirin, 2026-12-02)
    pa = defaultdict(lambda: {"w": 0, "l": 0, "d": 0.0, "n": "", "id": None, "c": 0})
    for r in played:
        if r.get("league") is None or not r.get("partners"):
            continue
        key = tuple(r.get("partner_ids") or [None]) if any(r.get("partner_ids") or []) else tuple(r["partners"])
        e = pa[key]
        e["w" if r["won"] else "l"] += 1
        if r.get("sq"):
            e["d"] += r["sq"][1] - r["sq"][0]
        if not _row_mixed(r):
            e["c"] += 1  # lines that count toward shIQ; none = all mixed, so the change is a dash
        e["n"] = name_case(r["partners"][0])
        e["id"] = (r.get("partner_ids") or [None])[0]
    p_top = max(TOPN, n_cur)
    def _pdelta(e):
        return "" if not (e["w"] + e["l"]) else NO_COUNT if not e["c"] else _delta(e["d"], 2)
    _pa_sorted = sorted(pa.items(), key=lambda kv: (-(kv[1]["w"] + kv[1]["l"]), -kv[1]["w"], kv[1]["n"]))
    # desktop cards follow the same rules: this season's teams only, best partners of all time (Shirin, 2026-12-02)
    # labels follow the phone card: this season's rows keep only what the heading doesn't say (Wkday),
    # older rows say their season; "All N" opens every team and every partner (Shirin, 2026-12-03)
    def _dlab(x, i):
        return x["s"] if i >= n_cur else ("Wkday" if x["s"].endswith("Wkday") else "")

    def _dtog(kind, n, shown):
        return (f' <button type="button" class="seeall" data-x="{kind}" data-n="All {n}">All {n}</button>') if n > shown else ""
    team_rows = "".join(_trow(x, _dlab(x, i), "xt" if i >= n_cur else "") for i, x in enumerate(trows)) if n_cur else ""
    teams_card = (f'<div class="card pc-list"><div class="ct">{_e(cur_season.title())} teams{_dtog("t", len(trows), n_cur)}</div>'
                  f'<div class="tg">{team_rows}</div></div>') if team_rows else ""
    prow = ""
    for i_p, (key, e) in enumerate(_pa_sorted):
        href = (link_for(e["id"]) if e["id"] else None) or link_for(e["n"])
        pi = SITE["people"].get(e["id"] or "") or {}
        pu, psq = pi.get("usta") or "", (f'{pi["shiq"]:.2f}' if pi.get("shiq") is not None else "")
        ink = rating_ink(pu, _own_g(pi, g))
        meta = ((f'<span class="ru" style="color:{ink}">{_e(pu)}</span>' if ink else _e(pu)) if pu else "") + (
            f'{" · " if pu else ""}{psq}' if psq else "")
        label = (f'<span class="pn">' + (f'<a href="{_e(href)}">{_e(e["n"])}</a>' if href else _e(e["n"]))
                 + (f' <span class="rt">{meta}</span>' if meta else "") + '</span>')
        prow += _hr(f'{label}<span class="rv b">{e["w"]}–{e["l"]}</span><span class="pd">{_pdelta(e)}</span>', href,
                    "xp" if i_p >= p_top else "")
    partners_card = (f'<div class="card pc-list"><div class="ct">Partners{_dtog("p", len(_pa_sorted), p_top)}</div>'
                     f'<div class="pg">{prow}</div></div>') if prow else ""
    # ---- phone header (one summary card + one Teams/Partners card; desktop cards hidden on phone)
    wtn_sd = ""
    if w:
        _ws = [(lab, w[f]["ntrp"]) for f, lab in (("singles", "S"), ("doubles", "D")) if w.get(f) and w[f].get("ntrp") is not None]
        # "WTN [S] 4.12 [D] 3.94": the S / D chips are the site's singles / doubles standard (Shirin, 2026-12-03)
        wtn_sd = ('<span class="sdw">WTN</span>' + "".join(_sd_pair(lab, f"{float(v):.2f}") for lab, v in _ws)) if _ws else ""
    sd = ("No singles" if has_d else "No doubles") if only_one else "".join(x for x in ((_sd_pair("S", _wl(s_tot)) if (s_tot[0] or s_tot[1]) else ""), (_sd_pair("D", _wl(d_tot)) if (d_tot[0] or d_tot[1]) else "")) if x)
    m_cols = (f'<div class="mc"><span class="l">USTA</span><span class="v">{_e(usta)}</span>'
              f'<span class="s">{(bval + " " + _e(bconf)) if bval else "&nbsp;"}</span></div>')
    if cur:
        m_cols += f'<span class="msep"></span><div class="mc"><span class="l">{_e(ly)}</span><span class="v">{_wl(tot)}</span><span class="s">{sd or "&nbsp;"}</span></div>'
    if sq is not None:
        m_cols += (f'<span class="msep"></span><div class="mc"><span class="l">{_sq_tip(root)}</span><span class="v">{sq:.2f}</span>'
                   f'<span class="s">{wtn_sd or "&nbsp;"}</span></div>')
    m_sum = f'<div class="card msum"><div class="mcols">{m_cols}</div></div>'
    # Teams | Partners card: side by side, natural widths, 1px divider in the spare space (v231/v233).
    # Collapsed teams: only this season's teams ("Fall teams"); no team this season, no Teams list and
    # Partners takes the card. Expanding either list shows everything and reflows the card to one column.
    # (Shirin, 2026-12-02)
    m_trows = ""
    for i, x in enumerate(trows):
        hid = "xt" if i >= n_cur else ""
        # the heading already says "Fall teams", so collapsed rows keep only what it doesn't (Wkday)
        short = x["s"] if hid else ("Wkday" if x["s"].endswith("Wkday") else "")  # older rows say their season
        lab_h = f'<span class="lc">{_e(short)}</span><span class="le">{_e(x["s"])}</span>'
        nm_h = f'<a href="{x["th"]}">{_e(x["nm"])}</a>' if x["th"] else _e(x["nm"])
        m_trows += _hr(f'<span class="tl">{lab_h}</span><span class="tc">{x["chip"]}</span><span>{nm_h}</span>'
                       f'<span class="tr">{_wl(x["rec"]) if x["rec"] else ""}</span>', x["th"], hid)
    n_t = len(trows)

    def _tog(kind, n, shown):
        return (f'<button type="button" class="seeall" data-x="{kind}" data-n="All {n}">All {n}</button>') if n > shown else ""
    t_title = (f'<span class="hd"><span class="lc">{_e(cur_season.title())} teams</span><span class="le">Teams</span>'
               + f'{_tog("t", n_t, n_cur)}</span>')
    m_teams = f'<div class="mtg">{t_title}{m_trows}</div>' if all_cur else ""
    m_prow, n_p = "", 0
    for key, e in _pa_sorted:
        n_p += 1
        href = (link_for(e["id"]) if e["id"] else None) or link_for(e["n"])
        pi = SITE["people"].get(e["id"] or "") or {}
        pu = pi.get("usta") or ""
        parts = e["n"].split()
        sn = f"{parts[0][0]}. {parts[-1]}" if len(parts) > 1 else e["n"]
        lab = f'<span class="fn">{_e(e["n"])}</span><span class="sn">{_e(sn)}</span>'
        ink = rating_ink(pu, _own_g(pi, g))
        nm = (f'<a href="{_e(href)}">{lab}</a>' if href else lab) + (
            f' <span class="rt"{f" style=\"color:{ink}\"" if ink else ""}>{_e(pu)}</span>' if pu else "")
        hid = "xp" if n_p > p_top else ""
        m_prow += _hr(f'<span class="pn">{nm}</span><span class="pr">{e["w"]}–{e["l"]}</span>'
                      f'<span class="pd">{_pdelta(e)}</span>', href, hid)
    p_title = f'<span class="hd">Partners{_tog("p", n_p, p_top)}</span><span class="pdh"><span>sh<span class="iq">I</span>Q</span>{_TRI}</span>'
    m_parts = f'<div class="mpl">{p_title}{m_prow}</div>' if m_prow else ""
    m_tp = (f'<div class="card mtp{"" if (m_teams and m_parts) else " one"}">{m_teams}'
            + ('<span class="mdiv"></span>' if m_teams and m_parts else "") + m_parts + '</div>') if (m_teams or m_parts) else ""
    mob = f'<section class="sec pmob">{m_sum}{m_tp}</section>'
    # ---- matches table
    body = []
    for r in reversed(history):
        wko = r.get("wko")
        ls = _line_short(r["line"])
        sqv = r.get("sq")
        mixed = _row_mixed(r)
        dlt = _delta(sqv[1] - sqv[0]) if sqv and not wko else ""
        before = f'{sqv[0]:.2f}' if sqv and not wko else ""  # going in, like partners and opponents (Shirin, 2026-12-02)
        if mixed and not wko and r.get("sq_pre") is not None:
            before, dlt = f'{r["sq_pre"]:.2f}', ""  # inline after a number a dash reads as a minus: nothing (Shirin, 2026-12-03)
        post = r.get("league") in POSTSEASON
        lg = r.get("league", "")
        if post:
            href = _playoff_href(r.get("my_tid"), root, lg) if lg != "Playoff" else None
            lgh = (f'<a href="{href}">{_e(lg)}</a>' if href and False else _e(lg)) + (f'<span class="lg2">{_e(r["league_sub"])}</span>' if r.get("league_sub") else "")
        else:
            href = _league_href(r.get("my_tid"), root)
            # phones show the short league word (Shirin, 2026-12-02)
            sh = {"Weekday": "Wkday", "Tri-Level": "Tri"}.get(lg)
            lgt = f'<span class="lgf">{_e(lg)}</span><span class="lgs">{_e(sh)}</span>' if sh else _e(lg)
            lgh = f'<a href="{href}">{lgt}</a>' if href else lgt

        dqs = set(r.get("dq") or [])  # disqualified players: a DQ tag after the name (Shirin, 2026-12-02)

        def names(ns, ids, rts, ds=None):
            out = []
            for i, n in enumerate(ns or []):
                key = (ids or [None] * 9)[i]
                h = (link_for(key) if key else None) or link_for(n)
                rt = (rts or [None] * 9)[i]
                d = (ds or [None] * 9)[i] if rt else None
                nd = name_case(n)
                parts = nd.split()
                short = f"{parts[0][0]}. {parts[-1]}" if len(parts) > 1 else nd
                lab = f'<span class="fn">{_e(nd)}</span><span class="sn">{_e(short)}</span>'
                out.append(f'<span class="pn">' + (f'<a href="{_e(h)}">{lab}</a>' if h else lab)
                           + (' <span class="dqt">(DQ)</span>' if n in dqs else "")
                           + ((' <span class="rp"><span class="rt">' + _e(rt) + '</span>'
                               + ("" if mixed or wko or d is None else f'<span class="pd">{_delta(d)}</span>') + '</span>') if rt else "")
                           + '</span>')
            return "".join(out)
        # "me line" (Shirin, 2026-12-02): the player's own going-in shIQ and change sit above the partner;
        # in singles it replaces the dash. The label is one span so it can be swapped easily.
        me_dq = ' <span class="dqt">(DQ)</span>' if name in dqs else ""
        me_lab = _e((name or "").split()[0]) if (name or "").split() else "Me"  # her first name, not "Me" (Shirin, 2026-12-02)
        me = (f'<span class="pn me"><span class="mel">{me_lab}</span>{me_dq} <span class="rp"><span class="rt">{before}</span><span class="pd">{dlt}</span></span></span>'
              if before else (f'<span class="pn me"><span class="mel">{me_lab}</span>{me_dq}</span>' if me_dq else ""))
        if not me and wko and not r.get("opps"):
            # the side that played a default still shows its me line first, plain (no shIQ moves) (Shirin, 2026-12-03)
            me = f'<span class="pn me"><span class="mel">{me_lab}</span></span>'
        partner = me + (names(r.get("partners"), r.get("partner_ids"), r.get("partner_r"), r.get("partner_d"))
                        or ("" if me else '<span class="mut">—</span>'))
        opps = names(r.get("opps"), r.get("opp_ids"), r.get("opp_r"), r.get("opp_d")) or ""
        myt = abbrev_team(r.get("my_team", ""))
        opt = abbrev_team(r.get("opp_team", ""))
        mth = _team_href(r.get("my_tid"), root)
        oth = _team_href(r.get("opp_tid"), root)
        myt_h = f'<a class="tm" href="{mth}">{_e(myt)}</a>' if mth else f'<span class="tm">{_e(myt)}</span>'
        opt_h = f'<a class="tm" href="{oth}">{_e(opt)}</a>' if oth else f'<span class="tm">{_e(opt)}</span>'
        # a default line reads like the match page (Shirin, 2026-12-03): the real score, and a small grey
        # italic "default" in the empty name slot
        score = _score(r.get("score") or "", r["won"]) if r.get("score") else '<em class="dfm">default</em>'
        if wko and not r.get("opps"):
            opps = '<span class="pn"><em class="dfm">default</em></span>'
        elif wko and not r.get("partners") and ls.startswith("D"):
            partner = me + '<span class="pn"><em class="dfm">default</em></span>'
        mid = r.get("mid") or ""
        mt = _site_team(r.get("my_tid")) or (SITE.get("matches") or {}).get(mid)  # playoff rows: by the match itself
        # a Sectionals/Nationals match sits in every playing state's file: link the player's own state's copy,
        # so the click keeps their state (Shirin, 2026-12-03: Suzette's 11/6 row opened Wyoming)
        mt = ((SITE.get("match_states") or {}).get(mid) or {}).get(home_st) or mt
        mhref = f'{root}match.html?st={mt[0]}&y={mt[1]}&s={mt[2]}&m={_e(mid)}' if mt and mid and mid in (SITE.get("matches") or {mid: 1}) else None
        if mhref:
            score = f'<a class="scl" href="{mhref}">{score}</a>'
        pids = "|".join(x for x in (r.get("partner_ids") or []) if x) or ("S" if not r.get("partners") else "|".join(r.get("partners") or []))
        cls = " ".join(c for c, on in (("post", post), ("dq", r.get("dq")), ("wko", wko)) if on)
        md = _mdy(r["date"])
        lv_txt, lv_html = r["div"], lv_chip(r["div"], "X" if mixed else g)
        if mixed and lg == "Tri-Level":
            # a mixed Tri-Level line is the whole flight's range ("6.0–8.0"), like the Leagues page (Shirin, 2026-12-03)
            nums = sorted({x for x in re.findall(r"(?<![\d.])(\d\.\d)(?![\d.])", f'{r.get("flight", "")} {r.get("league_full", "")}')}, key=float)
            if len(nums) > 1:
                lv_txt, lv_html = f"{nums[0]}–{nums[-1]}", tri_chip(nums[0], nums[-1], nums[len(nums) >> 1], "X")
        body.append(
            f'<tr data-y="{_year(r["date"])}" data-lv="{_e(lv_txt)}" data-lg="{_e(lg + (" " + r["league_sub"] if r.get("league_sub") else ""))}" '
            f'data-ln="{_e(ls)}" data-pt="{_e(pids)}"' + (f' data-d="{sqv[1] - sqv[0]:.4f}"' if sqv and not wko else '') + f' data-w="{"" if wko or r.get("dq") else (1 if r["won"] else 0)}"'
            + (f' class="{cls}"' if cls else "") + (f' data-href="{mhref}"' if mhref else "") + '>'
            f'<td class="c-date">{_e(md)}</td><td class="c-lv">{lv_html}</td><td class="c-lg">{lgh}</td>'
            f'<td class="c-line"><span class="ln ln-{_e(ls)}">{_e(ls)}</span></td>'
            f'<td class="c-pt">{partner}{myt_h}</td><td class="c-sc">{score}</td><td class="c-op">{opps}{opt_h}</td></tr>')
    city_state = ", ".join(x for x in [info.get("city"), info.get("state")] if x) or p.get("state", "")
    gword = {"F": "Woman", "M": "Man"}.get(gender, "")
    sub = " · ".join(x for x in (city_state, gword) if x)
    follow = json.dumps({"id": "p:" + p.get("id", ""), "type": "player", "page": info.get("page") or f'players/nv/{p.get("id", "")}.html',
                         "n": name, "pid": info.get("cpid")})
    star = (f'<button class="star" type="button" data-follow="{_e(follow)}" aria-label="Follow: show on your homepage">'
            '<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.75 5.57 6.15.9-4.45 4.33 1.05 6.12L12 16.83l-5.5 2.89 1.05-6.12L3.1 9.27l6.15-.9z" fill="none" stroke="#8E978B" stroke-width="1.4" stroke-linejoin="round"/></svg></button>')
    head = head_html("Tennis Menace", root)  # every tab reads Tennis Menace (Shirin, 2026-12-01)
    return f"""{head}
<body data-page="player" data-g="{g}">{header_html(root)}
<main id="main">
<section class="sec phd">
  <div class="who"><h1 class="t">{_e(name)} {star}</h1><div class="sub">{_e(sub)}</div>{('<div class="dhist">' + hist_svg + '</div>') if hist_svg else ''}</div>{('<div class="mhist">' + m_hist + '</div>') if m_hist else ''}
  <div class="pcards">{usta_card}{rec_card}{sq_card}</div>
</section>
<section class="sec row pdesk" style="gap:16px">{teams_card}{partners_card}</section>
{mob}
<section class="sec mtop"><div class="mtt"><h2>Matches</h2><span class="mrec" id="cnt"></span></div>
<div class="mfil"><nav class="chips" id="pf"></nav><span class="qwrap"><svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#8E978B" stroke-width="2" fill="none"/><path d="M16.5 16.5L21 21" stroke="#8E978B" stroke-width="2"/></svg><input type="search" id="mq" placeholder="Filter partner, opponent, team" aria-label="Filter partner, opponent, team" autocomplete="off"><button type="button" id="mqx" class="qx" aria-label="Clear search" hidden>×</button></span><span class="colw"><button class="colbtn" id="colbtn" type="button" aria-haspopup="true">Columns ▾</button><span class="menu colmenu" id="colmenu" hidden style="right:0;left:auto"></span></span>
</div></section>
<section class="sec last"><div class="card mcard">
<div class="scroll-x"><table class="pm pinhead"><thead><tr><th class="c-date"><span class="hl">Date</span></th><th class="c-lv"><span class="hl">Level</span></th><th class="c-lg"><span class="hl">League</span></th><th class="c-line"><span class="hl">Line</span></th>
<th class="c-pt">Partner</th><th class="c-sc"><span class="hl">Score</span></th><th class="c-op">Opponents</th></tr></thead>
<tbody>{"".join(body)}</tbody></table></div></div></section>
</main>
<script>window.TM_STATES=[["NV","Nevada"]];</script>
<script src="{root}assets/site.js?v={asset_v("site.js")}"></script>
<script src="{root}assets/player.js?v={asset_v("player.js")}"></script>
</body></html>
"""

