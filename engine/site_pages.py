"""
engine/site_pages.py
Static shells for the redesigned site (index, leagues, league, team, match,
playoff, FAQ) and the shared header the player pages use too. The shells render
from sitedata/ with assets/site.js; see engine/build_site.py.
"""
from __future__ import annotations

import html as _html
from pathlib import Path

ROOT = Path(".")
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
         '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;family=IBM+Plex+Sans:wght@400;600&amp;display=swap" rel="stylesheet">')

BALL = ('<svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><defs><radialGradient id="tbf" cx="34%" cy="28%" r="78%">'
        '<stop offset="0" stop-color="#F6FFA8"/><stop offset=".42" stop-color="#DCF03C"/><stop offset="1" stop-color="#9DB81A"/></radialGradient>'
        '<clipPath id="tbc"><circle cx="12" cy="12" r="10.5"/></clipPath></defs><circle cx="12" cy="12" r="10.5" fill="url(#tbf)"/>'
        '<g clip-path="url(#tbc)" fill="none" stroke-linecap="round"><path d="M3.6 4.4C8.9 7.3 8.9 16.7 3.6 19.6M20.4 4.4C15.1 7.3 15.1 16.7 20.4 19.6" '
        'stroke="#7E9614" stroke-opacity=".22" stroke-width="1.6" transform="translate(.3 .4)"/><path d="M3.6 4.4C8.9 7.3 8.9 16.7 3.6 19.6M20.4 4.4C15.1 7.3 15.1 16.7 20.4 19.6" '
        'stroke="#FFFFFF" stroke-opacity=".95" stroke-width="1.05"/></g><circle cx="12" cy="12" r="10.25" fill="none" stroke="#8AA313" stroke-opacity=".35" stroke-width=".5"/></svg>')
SEARCH_ICON = ('<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#1F2E22" stroke-width="2" fill="none"/>'
               '<path d="M16.5 16.5L21 21" stroke="#1F2E22" stroke-width="2"/></svg>')
CHEV = '<svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="#4A3914" stroke-width="1.5" fill="none"/></svg>'

NAV = [("Leagues", "leagues.html", "leagues"), ("Players", "nv_directory.html", "players"), ("Schedule", "schedule.html", "schedule"),
       ("FAQ", "faq.html", "faq")]  # Schedule added (Shirin, 2026-12-09)


# Pages link assets/*.css and *.js at stable URLs (no ?v= tag), so a CSS or JS change only rewrites that
# asset, never the ~19k generated pages. R2 serves assets/ with Cache-Control: no-cache, so browsers
# revalidate (a cheap 304 via ETag) and pick up a deploy on the next load (Shirin, 2026-12-03).


def header_html(root: str = "", active: str = "", search: bool = True, states: list | None = None,
                section: str = "Intermountain", state_name: str = "Nevada") -> str:
    nav = "".join(f'<a href="{root}{href}"{" class=\"on\"" if key == active else ""}>{lab}</a>' for lab, href, key in NAV)
    # Section and State live in the top right of the top bar on every page (Shirin, 2026-12-02)
    states = states or [("NV", "Nevada")]
    items = "".join(f'<a href="{root}index.html?st={c.lower()}"><span>{n}</span></a>' for c, n in states)
    gold = (f'<span class="tm-gold"><span class="gpill">{section} {CHEV}</span>'
            f'<span class="gpill" data-menu="1" data-statename="1">{state_name} {CHEV}<span class="menu" hidden style="right:0;left:auto">{items}</span></span></span>')
    right = ""
    if search:
        right = (f'<div class="tm-search">{SEARCH_ICON}<input aria-label="Search" placeholder="Search players, teams" autocomplete="off">'
                 f'<button type="button" class="tm-sx" aria-label="Close search">×</button>'
                 f'<div class="tm-sugg" hidden></div></div>')
    right += gold
    if search:  # phones: a magnifier at the end of the logo row opens the search over it (Shirin, 2026-12-02)
        right += f'<button type="button" class="tm-sbtn" aria-label="Search">{SEARCH_ICON}</button>'
    return (f'<header class="tm-hdr"><a class="tm-logo" href="{root}index.html">{BALL} <span class="tm-wm">Tennis Menace</span></a>'
            f'<nav class="tm-nav">{nav}</nav>{right}</header>')


def icons_html(root: str = "") -> str:
    """A ball inside a win chance ring (Shirin's F11, 2026-12-28): SVG, 32px PNG fallback, 180px Apple touch icon.
    Root pages link them by content hash, player pages at stable URLs (see asset_v)."""
    v = (lambda name: "") if root else asset_v
    return (f'<link rel="icon" type="image/svg+xml" href="{root}assets/favicon.svg{v("favicon.svg")}">'
            f'<link rel="icon" type="image/png" sizes="32x32" href="{root}assets/favicon-32.png{v("favicon-32.png")}">'
            f'<link rel="apple-touch-icon" href="{root}assets/apple-touch-icon.png{v("apple-touch-icon.png")}">')


def asset_v(name: str) -> str:
    """?v=<content hash> for an asset linked from the few root pages (Home, Leagues, League, Team, Match, Playoff,
    FAQ, Players). Player pages link assets at stable URLs (no rewrite of 19k pages per CSS/JS change); the root
    pages are rewritten every build anyway, so a hash costs nothing and a phone that kept an old site.js
    still gets the new one on Home (Shirin, 2026-12-03: Home follow cards showed old colors on her iPhone)."""
    import hashlib
    f = ROOT / "assets" / name
    return "?v=" + hashlib.md5(f.read_bytes()).hexdigest()[:10] if f.exists() else ""


SITE_URL = "https://tennismenace.app"


def canonical_html(path: str) -> str:
    """The page's one address for Google, always https. Pages whose address needs its query (Home, League, Team,
    Match...) must NOT carry this: site.js sets theirs, and Google wants the raw HTML and the script never to differ."""
    return f'<link rel="canonical" href="{SITE_URL}/{_html.escape(path)}">'


def head_html(title: str, root: str = "", extra: str = "", versioned: bool = False) -> str:
    # each page has its own title so Google can tell them apart (Shirin, 2026-12-25; every tab used to read
    # "Tennis Menace"). League, team, match and playoff pages name themselves in site.js (setTitle).
    return (f'<!DOCTYPE html>\n<html lang="en" data-root="{root}"><head><meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            # iOS Safari turns venue names / dates into Maps and Calendar links (Shirin, 2026-12-03)
            f'<meta name="format-detection" content="telephone=no, date=no, address=no, email=no">\n'
            f'<title>{_html.escape(title, quote=False)}</title>\n{icons_html(root)}\n{FONTS}\n<link rel="stylesheet" href="{root}assets/site.css{asset_v("site.css") if versioned else ""}">{extra}\n</head>')


def shell(page: str, title: str, states: list, body_extra: str = "", home: bool = False) -> str:
    states_js = "window.TM_STATES=" + __import__("json").dumps([[c, n] for c, n in states]) + ";"
    # Home has its own big search, so no top bar search there (Shirin, 2026-12-02)
    hdr = header_html("", page if page in ("leagues", "faq", "schedule") else "", search=not home, states=states)
    main = body_extra or '<div class="loading">Loading…</div>'
    return (head_html(title, versioned=True) + f'\n<body data-page="{page}">{hdr}<main id="main">{main}</main>\n'
            f'<script>{states_js}</script>\n<script src="assets/site.js{asset_v("site.js")}"></script>\n</body></html>\n')


def write_states_js(states: list) -> None:
    """sitedata/states.js: the areas with site data, for player pages. They load it instead of an inline list, so
    a new region shows up in every player page's State menu and map without rewriting ~100k pages (2026-12-09:
    live player pages had NV baked in, so the map said "no data yet" for UT/ID/CO/MT/WY)."""
    import json
    d = ROOT / "sitedata"
    d.mkdir(exist_ok=True)
    (d / "states.js").write_text("window.TM_STATES=" + json.dumps([[c, n] for c, n in states]) + ";\n", encoding="utf-8")


def write_shells(states: list) -> None:
    """states: [(code, name)] with site data."""
    write_states_js(states)
    pages = {
        "index.html": ("home", "Tennis Menace · USTA league players, teams and ratings", True),
        "leagues.html": ("leagues", "Leagues · Tennis Menace", False),
        "league.html": ("league", "League · Tennis Menace", False),
        "team.html": ("team", "Team · Tennis Menace", False),
        "match.html": ("match", "Match · Tennis Menace", False),
        "playoff.html": ("playoff", "Playoffs · Tennis Menace", False),
        "explorer.html": ("explorer", "Singles & Doubles · Tennis Menace", False),
        "schedule.html": ("schedule", "Schedule · Tennis Menace", False),
        "matchups.html": ("matchups", "Matchups · Tennis Menace", False),
        "team-matchups.html": ("predictor", "Team matchups · Tennis Menace", False),
    }
    for fn, (page, title, home) in pages.items():
        html = shell(page, title, states, home=home)
        if page == "schedule":  # the league calendar draws from assets/schedule.js (after site.js)
            html = html.replace("</script>\n</body>", f'</script>\n<script src="assets/schedule.js{asset_v("schedule.js")}"></script>\n</body>')
        if page == "matchups":  # two players' matches, drawn with the profile's rows (pview.js) (Shirin, 2026-12-14)
            html = html.replace("</script>\n</body>", f'</script>\n<script src="assets/pview.js{asset_v("pview.js")}"></script>\n'
                                f'<script src="assets/matchups.js{asset_v("matchups.js")}"></script>\n</body>')
        if page == "predictor":  # two teams' lineups line by line (Shirin, 2026-12-19)
            html = html.replace("</script>\n</body>", f'</script>\n<script src="assets/predictor.js{asset_v("predictor.js")}"></script>\n</body>')
        (ROOT / fn).write_text(html, encoding="utf-8")
    faq = (Path(__file__).parent / "faq_body.html").read_text(encoding="utf-8")
    (ROOT / "faq.html").write_text(shell("static", "FAQ · Tennis Menace", states, body_extra=faq)
                                   .replace("\n</head>", "\n" + canonical_html("faq.html") + "\n</head>", 1)
                                   .replace('<body data-page="static">', '<body data-page="static">')
                                   .replace(header_html("", ""), header_html("", "faq")), encoding="utf-8")
