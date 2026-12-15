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
