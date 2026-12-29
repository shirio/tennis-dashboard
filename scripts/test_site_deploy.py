"""scripts/site_deploy.py: which changes need a full rebuild."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("site_deploy", ROOT / "scripts" / "site_deploy.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)


@pytest.mark.parametrize("files,mode", [
    ([], "none"),
    (["docs/x.md", "notes/y.md", "scrapers/scrape_wtn.py", "engine/test_bump.py", "analytics/src/worker.js"], "none"),
    (["players/nv/a-b.html", "sitedata/nv/index.js", "nv_directory.html", "index.html"], "none"),  # committed copies
    (["assets/site.css", "assets/fonts/beta-script.woff2"], "quick"),
    (["engine/faq_body.html", "faq.html"], "quick"),
    (["data/schedule/events-2027.json"], "quick"),
    (["data/schedule/nv-2027.json"], "full"),  # registration closing dates decide which teams show
    (["assets/site.js", "engine/player_page.py"], "full"),
    (["engine/site_pages.py"], "full"),  # its header is on every page
    (["data/crawl/2026/nv.json"], "full"),
])
def test_plan(files, mode):
    assert D.plan("a" * 40, files) == mode


def test_unknown_live_commit_is_a_full_deploy():
    assert D.plan("", []) == "full"


def test_every_committed_root_page_of_the_build_is_known():
    """A new page in site_pages.write_shells must be on the GENERATED list, or its committed copy looks like a change."""
    import re
    src = (ROOT / "engine" / "site_pages.py").read_text(encoding="utf-8")
    pages = re.findall(r'^        "([\w-]+\.html)": \(', src, re.M)
    assert len(pages) > 5
    assert all(D.GENERATED.match(p) for p in pages + ["faq.html"])


def test_quick_swaps_asset_links_in_the_live_directories(tmp_path, monkeypatch):
    work, site = tmp_path / "work", tmp_path / "site"
    (work / "assets").mkdir(parents=True)
    (site / "sitedata").mkdir(parents=True)
    (work / "assets" / "site.js").write_text("new js")
    (work / "assets" / "site.css").write_text("new css")
    (work / "assets" / "apple-touch-icon.png").write_bytes(b"touch")
    (work / "assets" / "favicon-32.png").write_bytes(b"png32")
    (work / "nv_directory.html").write_text("committed Nevada-only copy")
    (work / "data" / "schedule").mkdir(parents=True)
    (site / "sitedata" / "states.js").write_text('window.TM_STATES=[["NV", "Nevada"], ["UT", "Utah"]];\n')
    (site / "nv_directory.html").write_text('<script src="assets/site.js?v=0123456789"></script><p>live rows</p>')
    monkeypatch.chdir(work)
    D.quick(site)
    from engine import site_pages
    v = site_pages.asset_v("site.js")
    assert (site / "nv_directory.html").read_text() == f'<script src="assets/site.js{v}"></script><p>live rows</p>'
    assert v in (site / "index.html").read_text() and json.dumps(["UT", "Utah"]) in (site / "index.html").read_text()
    assert (site / "assets" / "site.js").read_text() == "new js"
    assert (site / "faq.html").exists()
    assert (site / "apple-touch-icon.png").read_bytes() == b"touch"
    ico = (site / "favicon.ico").read_bytes()
    assert ico[:4] == b"\0\0\1\0" and ico[22:] == b"png32"


def test_differing_lists_new_and_changed_files(tmp_path):
    (tmp_path / "players").mkdir()
    for name, text in {"index.html": "a", "players/x.html": "b", "new.html": "c"}.items():
        (tmp_path / name).write_text(text)
    listing = ["0cc175b9c0f1b6a831c399e269772661;index.html\n", "00000000000000000000000000000000;players/x.html\n",
               "00000000000000000000000000000000;gone.html\n"]
    assert D.differing(tmp_path, listing) == ["new.html", "players/x.html"]
