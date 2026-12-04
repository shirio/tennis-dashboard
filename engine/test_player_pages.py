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
