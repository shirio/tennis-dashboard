"""scripts/combine_prs.py: several pull requests on one checkout."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts import combine_prs as C  # noqa: E402

LINES = "".join(f"line {i}\n" for i in range(30))


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    C.git("init", "--quiet", "--initial-branch=main")
    (tmp_path / "assets").mkdir()
    (tmp_path / "data").mkdir()
    (tmp_path / "assets/site.js").write_text(LINES)
    (tmp_path / "data/x.json").write_text(LINES)
    (tmp_path / "index.html").write_text("v=0")
    C.git("add", "-A")
    C.git("commit", "-qm", "main")
    return tmp_path


def pull(repo, name, **files):
    """A branch off main with these edits: {path: (old, new)}."""
    C.git("checkout", "-q", "-b", name, "main")
    for path, (old, new) in files.items():
        f = repo / path
        f.write_text(f.read_text().replace(old, new))
    C.git("commit", "-qam", name)
    sha = C.git("rev-parse", "HEAD").stdout.decode().strip()
    C.git("checkout", "-q", "main")
    return sha


def test_combines_and_leaves_out_a_clash(repo):
    one = pull(repo, "one", **{"assets/site.js": ("line 2\n", "one\n"), "index.html": ("0", "1")})
    two = pull(repo, "two", **{"assets/site.js": ("line 25\n", "two\n"), "index.html": ("0", "2")})
    clash = pull(repo, "clash", **{"assets/site.js": ("line 2\n", "other\n")})
    base = C.git("rev-parse", "main").stdout.decode().strip()
    assert C.add(1, base, one) and C.add(2, base, two)
    before = C.git("rev-parse", "HEAD").stdout
    assert not C.add(3, base, clash)
    assert C.git("rev-parse", "HEAD").stdout == before and not C.git("status", "--porcelain").stdout
    text = (repo / "assets/site.js").read_text()
    assert "one\n" in text and "two\n" in text and "other" not in text
    assert (repo / "index.html").read_text() == "v=0"  # generated: left for the build


def test_finds_where_a_pull_request_left_main_from_a_shallow_checkout(repo, tmp_path_factory, monkeypatch):
    left = C.git("rev-parse", "main").stdout.decode().strip()
    head = pull(repo, "one", **{"assets/site.js": ("line 2\n", "one\n")})
    (repo / "index.html").write_text("v=9")
    C.git("commit", "-qam", "main moved on")
    C.git("config", "uploadpack.allowFilter", "true")
    C.git("config", "uploadpack.allowAnySHA1InWant", "true")
    monkeypatch.chdir(tmp_path_factory.mktemp("ci"))
    C.git("clone", "--quiet", "--depth=1", "--branch=main", f"file://{repo}", ".")
    assert C.left_main(head) == left


def test_adds_and_deletes_files(repo):
    C.git("checkout", "-q", "-b", "files", "main")
    (repo / "data/x.json").unlink()
    (repo / "data/new.json").write_text("new")
    C.git("add", "-A")
    C.git("commit", "-qm", "files")
    head = C.git("rev-parse", "HEAD").stdout.decode().strip()
    C.git("checkout", "-q", "main")
    assert C.add(1, "main", head)
    assert not (repo / "data/x.json").exists() and (repo / "data/new.json").read_text() == "new"


def test_changes_files_outside_the_sparse_checkout(repo):
    data = pull(repo, "data", **{"data/x.json": ("line 2\n", "new\n")})
    C.git("sparse-checkout", "set", "--no-cone", "/*", "!/data/")
    assert not (repo / "data/x.json").exists()
    assert C.add(1, "main", data)
    C.git("sparse-checkout", "set", "--no-cone", "/*")
    assert "new\n" in (repo / "data/x.json").read_text()
