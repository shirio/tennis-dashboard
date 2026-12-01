"""
engine/player_page.py
Player page in the redesigned layout (design board "Landing C", v209, 2026-11-30):

  header   name + follow star, "City, ST · Woman"
  cards    USTA + EoY Bump (with a year-end history graph and a dashed step to
           our estimate), the season Record (Singles / Doubles by level), and
           shIQ (with WTN singles / doubles when USTA has them)
  cards    Teams (level, team, record, season) and Partners (record together,
           net shIQ change)
  filters  Year, Level, League, All lines, Partner (each with its record)
  table    Matches: date, level, league, line, shIQ change, shIQ after,
           partner, score, opponents; playoff runs on a lavender wash

Styles live in assets/site.css (shared with the league/team/match pages),
behavior in assets/player.js.
"""
from __future__ import annotations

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


def lv_chip(level: str, gender: str = "W") -> str:
    try:
        x = float(level)
    except (TypeError, ValueError):
        return f'<span class="lv" style="background:#ECE8DC;color:#3F4A40">{_e(level)}</span>'
    g = "M" if gender == "M" else "W"
    if x > 5:
        i = round((min(9, max(5, x)) - 5) * 5 / 4)
    else:
        i = round((min(5, max(2.5, x)) - 2.5) * 2)
    a, b = GBG[g][i]
    return f'<span class="lv" style="background:linear-gradient(135deg,{a} 0%,{b} 100%);color:{GFG[g][i]}">{_e(level)}</span>'


def _line_short(line: str) -> str:
    m = re.match(r"(\d+)#\s*(Singles|Doubles)", line or "") or re.match(r"#(\d+)\s*(Singles|Doubles)", line or "")
    return f"{m.group(2)[0]}{m.group(1)}" if m else (line or "")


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


def _wl(p) -> str:
    return f"{p[0]}–{p[1]}"


def _history_svg(info: dict, bump: dict | None, level, letter) -> str:
    """Step graph of year-end levels with their letters, plus a dashed green
    step to our estimate for next year when Bump calls a move."""
    cur = info.get("cur_year")
    known = [(y, float(v), (t or "").lower()) for y, v, t in info.get("years") or [] if v is not None and (not cur or y <= cur)]
    est = None
    if bump and bump.get("call") in ("up", "lean_up", "down", "lean_down") and level is not None:
        n = bump.get("levels") or 1
        est = float(level) + (0.5 if "up" in bump["call"] else -0.5) * n
    if len(known) < 2 and est is None:
        return ""
    if not known and level is not None:
        known = [(cur or 2026, float(level), (letter or "").lower())]
    years = list(range(known[0][0], known[-1][0] + 1))
    if est is not None:
        years.append(years[-1] + 1)
    w = max(140, 44 * len(years))
    h = 52
    vals = [v for _, v, _ in known] + ([est] if est is not None else [])
    lo, hi = min(vals), max(vals)
    span = max(hi - lo, 0.5)
    xs = {y: 14 + i * (w - 28) / max(1, len(years) - 1) for i, y in enumerate(years)}

    def yv(v):
        return 30 - (v - lo) / span * 16
    d, prev = [], None
    for y, v, _ in known:
        x = xs[y]
        if prev is None:
            d.append(f"M{x:.1f},{yv(v):.1f}")
        elif prev[1] != v:
            mx = (xs[prev[0]] + x) / 2
            d.append(f"H{mx:.1f}V{yv(v):.1f}H{x:.1f}")
        else:
            d.append(f"H{x:.1f}")
        prev = (y, v)
    out = f'<path d="{"".join(d)}" fill="none" stroke="#8E978B" stroke-width="1.6" stroke-linejoin="round"/>'
    if est is not None:
        ly, lv_ = known[-1][0], known[-1][1]
        x0, x1 = xs[ly], xs[years[-1]]
        mx = (x0 + x1) / 2
        col = "#1E7B3A" if est > lv_ else "#A33A2E"
        out += (f'<path d="M{x0:.1f},{yv(lv_):.1f}H{mx:.1f}V{yv(est):.1f}H{x1:.1f}" fill="none" stroke="{col}" '
                f'stroke-width="1.6" stroke-dasharray="3 3"/><circle cx="{x1:.1f}" cy="{yv(est):.1f}" r="2.6" fill="{col}"/>'
                f'<text x="{x1:.1f}" y="{yv(est) - 6:.1f}" font-size="10.5" text-anchor="middle" fill="{col}">{est:.1f}</text>')
    for y, v, t in known:
        out += (f'<circle cx="{xs[y]:.1f}" cy="{yv(v):.1f}" r="2.4" fill="#3F4A40"/>'
                f'<text x="{xs[y]:.1f}" y="{yv(v) - 6:.1f}" font-size="10.5" text-anchor="middle" fill="#3F4A40">{v:.1f}{t}</text>')
    out += "".join(f'<text x="{xs[y]:.1f}" y="{h - 3}" font-size="10" text-anchor="middle" fill="#8E978B">’{str(y)[2:]}</text>' for y in years)
    return f'<svg class="hist-svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Year-end USTA levels">{out}</svg>'


def _bump_html(bump: dict | None, level) -> tuple[str, str]:
    """(value html, confidence) for the EoY Bump column."""
    if not bump or level is None:
        return "", ""
    call = bump.get("call")
    if call == "hold":
        pct = bump.get("up_chance")
        return f'<span class="bump">{float(level):.1f}</span>', (f"holds · {pct}% chance up" if pct else "holds")
    if call not in ("up", "lean_up", "down", "lean_down"):
        return "", ""
    up = "up" in call
    n = bump.get("levels") or 1
    to = float(level) + (0.5 if up else -0.5) * n
    sure = call in ("up", "down")
    cls = ("bump-up" if sure else "bump-upm") if up else ("bump-dn" if sure else "bump-dnm")
    return f'<span class="bump {cls}">{_caret(up, n)} {to:.1f}</span>', ("likely" if sure else "maybe")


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


def player_html(p: dict, info: dict, history: list[dict], link_for, abbrev_team, renamed_label=None) -> str:
    root = "../../"
    gender = info.get("gender") or "F"
    g = "M" if gender == "M" else "W"
    name = p["name"]
    # ---- ratings
    from engine.ntrp_defs import parse_ntrp, RATING_TYPES
    lvl, letter = info.get("cur_level", info.get("level")), info.get("cur_type", info.get("rating_type"))
    if lvl is None:
        lvl, letter = parse_ntrp(p.get("ntrp_rating"))
    bump = info.get("bump") or {}
    usta = (f'{float(lvl):.1f}{(letter or "").lower()}' if lvl is not None else "—")
    usta_tip = RATING_TYPES.get(letter, "") if letter else ""
    rdate = _mdy(info.get("cur_date", info.get("rating_date")) or "")
    bval, bconf = _bump_html(bump, lvl)
    hist_svg = _history_svg(info, bump, lvl, letter)
    _cy = info.get("cur_year")
    _yrs = [t for t in (info.get("years") or []) if t[1] is not None and (not _cy or t[0] <= _cy)]
    m_hist = _history_svg(dict(info, years=[t for t in _yrs if t[0] >= _yrs[-1][0] - (1 if bval else 2)]), bump, lvl, letter) if _yrs else hist_svg
    usta_card = (f'<div class="card pc pc-usta" tabindex="0" title="Year-end USTA levels; EoY Bump is our estimate of the next one">'
                 f'<div class="pc-2"><div><div class="l">USTA</div><div class="v" title="{_e(usta_tip)}">{_e(usta)}</div><div class="s">{_e(rdate) or "&nbsp;"}</div></div>'
                 + (f'<div><div class="l">EoY Bump</div><div class="v">{bval}</div><div class="s">{_e(bconf)}</div></div>' if bval else "")
                 + f'</div>{hist_svg}</div>')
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
    for lab, t, by in (("Singles", s_tot, s_by), ("Doubles", d_tot, d_by)):
        if not (t[0] or t[1]):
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
                sq_rows += f'<span class="l2" title="World Tennis Number {x.get("wtn")} on the NTRP scale">{lab}</span><span class="rv">{float(x["ntrp"]):.2f}</span>'
    elif p.get("shiq_singles") not in (None, "", "None"):
        try:
            sq_rows += f'<span class="l2">Singles</span><span class="rv">{float(p["shiq_singles"]):.2f}</span>'
        except ValueError:
            pass
    sq_card = (f'<div class="card pc pc-sq"><div class="pc-top"><span class="l">sh<span class="iq">I</span>Q '
               f'<a class="info" href="{root}faq.html#faq-2" title="What is shIQ?">ⓘ</a></span><span class="big">{sq:.2f}</span></div>'
               f'<div class="pc-grid" style="grid-template-columns:max-content max-content">{sq_rows}</div></div>') if sq is not None else ""
    # ---- teams card (latest year)
    teams = {}
    for r in played if played else history:
        if _year(r["date"]) != ly or r.get("league") in POSTSEASON:
            continue
        k = r.get("my_tid") or r.get("my_team")
        t = teams.setdefault(k, {"div": r["div"], "name": r.get("my_team", ""), "lg": r.get("league", ""), "tid": r.get("my_tid"), "first": r["date"]})
    team_rows = ""
    for k, t in sorted(teams.items(), key=lambda kv: _dk(kv[1]["first"]), reverse=True):
        st = _site_team(t["tid"])
        nm = abbrev_team(t["name"])
        th = _team_href(t["tid"], root)
        lh = _league_href(t["tid"], root)
        season = st[2].title() if st else ""
        rec = st[5:7] if st and len(st) > 6 else (SITE.get("crawl_rec") or {}).get(t["tid"] or "")
        lg = t["lg"] if t["lg"] not in ("Fall", "Spring", "Summer", "18+", "") else ""
        team_rows += (f'<a class="rt2" href="{lh or "#"}">{_e(t["div"])}</a>'
                      + (f'<a class="b" href="{th}">{_e(nm)}</a>' if th else f'<span class="b">{_e(nm)}</span>')
                      + f'<span class="tr">{_wl(rec) if rec else ""}</span>'
                      + (f'<a href="{lh}" class="mut">{_e(season + (" " + lg if lg else ""))}</a>' if lh else f'<span class="mut">{_e(lg)}</span>'))
    teams_card = (f'<div class="card pc-list"><div class="ct">Teams</div><div class="tg">{team_rows}</div></div>') if team_rows else ""
    # ---- partners card (latest year)
    pr = defaultdict(lambda: {"w": 0, "l": 0, "d": 0.0, "n": "", "id": None})
    for r in cur:
        if r.get("league") is None:
            continue
        key = ("~S",) if not r.get("partners") else tuple(r.get("partner_ids") or [None]) if any(r.get("partner_ids") or []) else tuple(r["partners"])
        e = pr[key]
        e["w" if r["won"] else "l"] += 1
        if r.get("sq"):
            e["d"] += r["sq"][1] - r["sq"][0]
        if r.get("partners"):
            e["n"] = r["partners"][0]
            e["id"] = (r.get("partner_ids") or [None])[0]
    prow = ""
    for key, e in sorted(pr.items(), key=lambda kv: (kv[0] == ("~S",), -(kv[1]["w"] + kv[1]["l"]), -kv[1]["w"], -round(kv[1]["d"], 2), kv[1]["n"])):
        if key == ("~S",):
            label = '<span class="pn"><em>Singles</em></span>'
        else:
            href = (link_for(e["id"]) if e["id"] else None) or link_for(e["n"])
            pi = SITE["people"].get(e["id"] or "") or {}
            meta = " · ".join(x for x in (pi.get("usta") or "", f'{pi["shiq"]:.2f}' if pi.get("shiq") is not None else "") if x)
            label = (f'<span class="pn">' + (f'<a href="{_e(href)}">{_e(e["n"])}</a>' if href else _e(e["n"]))
                     + (f' <span class="rt">{_e(meta)}</span>' if meta else "") + '</span>')
        prow += f'{label}<span class="rv b">{e["w"]}–{e["l"]}</span><span>{_delta(e["d"], 2) if (e["w"] + e["l"]) else ""}</span>'
    partners_card = f'<div class="card pc-list"><div class="ct">Partners</div><div class="pg">{prow}</div></div>' if prow else ""
    # ---- phone header (one summary card + one Teams/Partners card; desktop cards hidden on phone)
    ydl = sum(r["sq"][1] - r["sq"][0] for r in cur if r.get("sq"))
    wtn_tip = ""
    if w:
        wtn_tip = " · ".join(f'WTN {lab} {float(w[f]["ntrp"]):.2f}' for f, lab in (("singles", "singles"), ("doubles", "doubles"))
                             if w.get(f) and w[f].get("ntrp") is not None)
    sd = " · ".join(x for x in ((f'S {_wl(s_tot)}' if (s_tot[0] or s_tot[1]) else ""), (f'D {_wl(d_tot)}' if (d_tot[0] or d_tot[1]) else "")) if x)
    m_cols = (f'<div class="mc"><span class="l">USTA</span><span class="v" title="{_e(usta_tip)}">{_e(usta)}</span>'
              f'<span class="s">{(bval + " " + _e(bconf)) if bval else "&nbsp;"}</span></div>')
    if cur:
        m_cols += f'<span class="msep"></span><div class="mc"><span class="l">{_e(ly)}</span><span class="v">{_wl(tot)}</span><span class="s">{sd or "&nbsp;"}</span></div>'
    if sq is not None:
        m_cols += (f'<span class="msep"></span><div class="mc"><span class="l">sh<span class="iq">I</span>Q <a class="info" href="{root}faq.html#faq-2" '
                   f'title="What is shIQ?{(" " + _e(wtn_tip)) if wtn_tip else ""}">ⓘ</a></span><span class="v">{sq:.2f}</span>'
                   f'<span class="s">{_delta(ydl, 2) if any(r.get("sq") for r in cur) else "&nbsp;"}</span></div>')
    m_sum = f'<div class="card msum"><div class="mcols">{m_cols}</div></div>'
    m_prow, n_p = "", 0
    for key, e in sorted(pr.items(), key=lambda kv: (-(kv[1]["w"] + kv[1]["l"]), -kv[1]["w"], -round(kv[1]["d"], 2), kv[1]["n"])):
        if key == ("~S",):
            continue
        n_p += 1
        href = (link_for(e["id"]) if e["id"] else None) or link_for(e["n"])
        pu = (SITE["people"].get(e["id"] or "") or {}).get("usta") or ""
        nm = (f'<a href="{_e(href)}">{_e(e["n"])}</a>' if href else _e(e["n"])) + (f' <span class="rt">{_e(pu)}</span>' if pu else "")
        nm = f'<span class="pn">{nm}</span>'
        hid = ' class="xp"' if n_p > 3 else ""
        m_prow += (f'<span{hid}>{nm}</span><span{hid}><b>{e["w"]}–{e["l"]}</b></span>'
                   f'<span{hid}>{_delta(e["d"], 2) if (e["w"] + e["l"]) else ""}</span>')
    m_more = (f' <button type="button" class="seeall" onclick="this.closest(\'.mtp\').classList.toggle(\'all\');'
              f'this.textContent=this.closest(\'.mtp\').classList.contains(\'all\')?\'Top 3\':\'See all\'">See all</button>') if n_p > 3 else ""
    m_parts = (f'<div class="mpl"><span class="l">Partners{(" · 3 of " + str(n_p)) if n_p > 3 else ""}{m_more}</span>{m_prow}</div>') if m_prow else ""
    m_tp = (f'<div class="card mtp">' + (f'<div class="tg mtg"><span class="l">Teams</span>{team_rows}</div>' if team_rows else "")
            + ('<div class="mhr"></div>' if team_rows and m_parts else "") + m_parts + '</div>') if (team_rows or m_parts) else ""
    mob = f'<section class="sec pmob">{m_sum}{m_tp}</section>'
    # ---- matches table
    body = []
    for r in reversed(history):
        wko = r.get("wko")
        ls = _line_short(r["line"])
        sqv = r.get("sq")
        dlt = _delta(sqv[1] - sqv[0]) if sqv and not wko else ""
        after = f'{sqv[1]:.2f}' if sqv and not wko else ""
        post = r.get("league") in POSTSEASON
        lg = r.get("league", "")
        if post:
            href = _playoff_href(r.get("my_tid"), root, lg) if lg != "Playoff" else None
            lgh = (f'<a href="{href}">{_e(lg)}</a>' if href and False else _e(lg)) + (f'<span class="lg2">{_e(r["league_sub"])}</span>' if r.get("league_sub") else "")
        else:
            href = _league_href(r.get("my_tid"), root)
            lgh = f'<a href="{href}">{_e(lg)}</a>' if href else _e(lg)

        def names(ns, ids, rts):
            out = []
            for i, n in enumerate(ns or []):
                key = (ids or [None] * 9)[i]
                h = (link_for(key) if key else None) or link_for(n)
                rt = (rts or [None] * 9)[i]
                parts = n.split()
                short = f"{parts[0][0]}. {parts[-1]}" if len(parts) > 1 else n
                lab = f'<span class="fn">{_e(n)}</span><span class="sn">{_e(short)}</span>'
                out.append(f'<span class="pn">' + (f'<a href="{_e(h)}">{lab}</a>' if h else lab)
                           + (f' <span class="rt">{_e(rt)}</span>' if rt else "") + '</span>')
            return "".join(out)
        partner = names(r.get("partners"), r.get("partner_ids"), r.get("partner_r")) or '<span class="mut">—</span>'
        opps = names(r.get("opps"), r.get("opp_ids"), r.get("opp_r")) or '<em class="mut">default</em>'
        myt = abbrev_team(r.get("my_team", ""))
        opt = abbrev_team(r.get("opp_team", ""))
        mth = _team_href(r.get("my_tid"), root)
        oth = _team_href(r.get("opp_tid"), root)
        myt_h = f'<a class="tm" href="{mth}">{_e(myt)}</a>' if mth else f'<span class="tm">{_e(myt)}</span>'
        opt_h = f'<a class="tm" href="{oth}">{_e(opt)}</a>' if oth else f'<span class="tm">{_e(opt)}</span>'
        score = '<em class="mut">default</em>' if wko else _score(r.get("score") or "", r["won"])
        mid = r.get("mid") or ""
        mt = _site_team(r.get("my_tid"))
        mhref = f'{root}match.html?st={mt[0]}&y={mt[1]}&s={mt[2]}&m={_e(mid)}' if mt and mid else None
        if mhref:
            score = f'<a class="scl" href="{mhref}" title="Match page">{score}</a>'
        pids = "|".join(x for x in (r.get("partner_ids") or []) if x) or ("S" if not r.get("partners") else "|".join(r.get("partners") or []))
        cls = " ".join(c for c, on in (("post", post), ("dq", r.get("dq")), ("wko", wko)) if on)
        md = _mdy(r["date"])
        body.append(
            f'<tr data-y="{_year(r["date"])}" data-lv="{_e(r["div"])}" data-lg="{_e(lg + (" " + r["league_sub"] if r.get("league_sub") else ""))}" '
            f'data-ln="{_e(ls)}" data-pt="{_e(pids)}" data-w="{"" if wko or r.get("dq") else (1 if r["won"] else 0)}"'
            + (f' class="{cls}"' if cls else "") + '>'
            f'<td class="c-date">{_e(md)}</td><td class="c-lv">{lv_chip(r["div"], g)}</td><td class="c-lg">{lgh}</td>'
            f'<td class="c-line"><span class="ln ln-{_e(ls)}">{_e(ls)}</span></td>'
            f'<td class="c-dl">{dlt}</td><td class="c-sq">{after}</td>'
            f'<td class="c-pt">{partner}{myt_h}</td><td class="c-sc">{score}</td><td class="c-op">{opps}{opt_h}</td></tr>')
    city_state = ", ".join(x for x in [info.get("city"), info.get("state")] if x) or p.get("state", "")
    gword = {"F": "Woman", "M": "Man"}.get(gender, "")
    sub = " · ".join(x for x in (city_state, gword) if x)
    follow = json.dumps({"id": "p:" + p.get("id", ""), "type": "player", "page": f'players/nv/{p.get("id", "")}.html',
                         "n": name, "pid": info.get("cpid")})
    star = (f'<button class="star" type="button" data-follow="{_e(follow)}" title="Follow: show on your homepage">'
            '<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.8l2.75 5.57 6.15.9-4.45 4.33 1.05 6.12L12 16.83l-5.5 2.89 1.05-6.12L3.1 9.27l6.15-.9z" fill="none" stroke="#8E978B" stroke-width="1.4" stroke-linejoin="round"/></svg></button>')
    head = head_html(f"{_e(name)} · Tennis Menace", root)
    return f"""{head}
<body data-page="player" data-g="{g}">{header_html(root)}
<main id="main">
<section class="sec phd">
  <div class="who"><h1 class="t">{_e(name)} {star}</h1><div class="sub">{_e(sub)}</div></div>{('<div class="mhist">' + m_hist + '</div>') if m_hist else ''}
  <div class="pcards">{usta_card}{rec_card}{sq_card}</div>
</section>
<section class="sec row pdesk" style="gap:16px">{teams_card}{partners_card}</section>
{mob}
<section class="sec"><nav class="chips" id="pf"></nav></section>
<section class="sec last"><div class="card mcard"><div class="mhd"><span class="ct">Matches <span class="n" id="cnt"></span></span>
<span class="colw"><button class="more colbtn" id="colbtn" type="button">Columns ▾</button><span class="menu colmenu" id="colmenu" hidden style="right:0;left:auto"></span></span></div>
<div class="scroll-x"><table class="pm"><thead><tr><th class="c-date">Date</th><th class="c-lv">Level</th><th class="c-lg">League</th><th class="c-line">Line</th>
<th class="c-dl">sh<span class="iq">I</span>Q <a class="info" href="{root}faq.html#faq-2" title="Change from this match, then shIQ after it">ⓘ</a></th><th class="c-sq"></th>
<th class="c-pt">Partner</th><th class="c-sc">Score</th><th class="c-op">Opponents</th></tr></thead>
<tbody>{"".join(body)}</tbody></table></div></div></section>
</main>
<script>window.TM_STATES=[["NV","Nevada"]];</script>
<script src="{root}assets/site.js?v={asset_v("site.js")}"></script>
<script src="{root}assets/player.js?v={asset_v("player.js")}"></script>
</body></html>
"""

