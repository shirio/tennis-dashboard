import re
from pathlib import Path

# A Python object's repr must never reach a page. PR 192 once shadowed the header's `usta` string with a nested
# helper, and every player page with a mixed row showed "<function player_html.<locals>.usta at 0x...>" in its
# USTA card (2026-12-04).
_LEAK = re.compile(r"(?:<|&lt;)(?:function|bound method|built-in|object) [^>]*? at 0x[0-9a-f]+|\bat 0x[0-9a-f]{6,}")


def test_no_python_reprs_in_built_pages():
    pages = sorted(Path("players").glob("*/*.html")) + sorted(Path(".").glob("*.html"))
    assert pages, "no built pages to check"
    bad = []
    for p in pages:
        m = _LEAK.search(p.read_text(encoding="utf-8", errors="replace"))
        if m:
            bad.append(f"{p}: {m.group(0)[:80]}")
    assert not bad, f"{len(bad)} pages leak a Python repr, e.g. " + "; ".join(bad[:5])


def test_player_pages_load_states_list_not_inline_nv():
    """Player pages take the areas with data from sitedata/states.js; an inline NV-only list made the live
    map say "no data yet" for every other Intermountain state (2026-12-09)."""
    src = (Path(__file__).parent / "player_page.py").read_text()
    assert 'sitedata/states.js' in src
    assert 'TM_STATES=[["NV"' not in src


def test_write_states_js(tmp_path, monkeypatch):
    from engine import site_pages
    monkeypatch.setattr(site_pages, "ROOT", tmp_path)
    site_pages.write_states_js([("NV", "Nevada"), ("UT", "Utah")])
    assert (tmp_path / "sitedata" / "states.js").read_text() == 'window.TM_STATES=[["NV", "Nevada"], ["UT", "Utah"]];\n'


def test_page_title():
    from engine.player_page import page_title
    assert page_title("Aaron Girvin", "4.5", "Las Vegas, NV") == "Aaron Girvin, 4.5, Las Vegas, NV · Tennis Menace"
    assert page_title("Sergio Campos", None, "Region_8") == "Sergio Campos, Florida · Tennis Menace"
    assert page_title("John Huynh", 4.0, "Campbell, No. California") == "John Huynh, 4.0, Campbell, Northern California · Tennis Menace"
    assert page_title("Benoit Kroely", 3.0, "National") == "Benoit Kroely, 3.0 · Tennis Menace"


def test_head_html_uses_and_escapes_the_title():
    from engine.site_pages import head_html
    assert "<title>Singles &amp; Doubles · Tennis Menace</title>" in head_html("Singles & Doubles · Tennis Menace")


def test_canonical_addresses():
    """Google listed http:// copies and filter views as duplicates with no canonical (Shirin, 2026-12-27). Pages with
    one address carry it in the HTML; pages addressed by a query get it from site.js, so their HTML must have none."""
    from engine.site_pages import canonical_html, head_html
    assert canonical_html("players/nv/scot-martin.html") == \
        '<link rel="canonical" href="https://tennismenace.app/players/nv/scot-martin.html">'
    assert "canonical" not in head_html("Team · Tennis Menace")
    src = (Path(__file__).parent / "player_page.py").read_text()
    assert "canonical_html(page)" in src


def test_home_links_use_its_one_address():
    """A phone keeps a saved preview per address, so index.html is never linked (Shirin, 2026-12-29)."""
    from engine.site_pages import header_html
    assert 'class="tm-logo" href="./"' in header_html() and "index.html" not in header_html()
    assert 'class="tm-logo" href="../../"' in header_html("../../") and 'href="../../?st=nv"' in header_html("../../")


def test_sitemap_leaves_out_pages_that_need_a_query(tmp_path):
    import importlib.util
    f = Path(__file__).parent.parent / "scripts" / "make_sitemap.py"
    spec = importlib.util.spec_from_file_location("make_sitemap", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for n in ("index.html", "team.html", "match.html", "league.html", "playoff.html", "leagues.html"):
        (tmp_path / n).write_text("")
    mod.main(str(tmp_path), "https://tennismenace.app")
    xml = (tmp_path / "sitemap-1.xml").read_text()
    assert xml.count("<loc>") == 2
    assert "<loc>https://tennismenace.app/</loc>" in xml and "leagues.html" in xml
