"""
engine/crawl_people.py
Read and write the shIQ records of crawled people who aren't in players.json:
{person id: {name, area, level, shiq, timeline, lines, ...}}.

They live in data/shiq_crawl_people/1.json, 2.json, ... because GitHub refuses files over 100 MB and the
single file had reached that. The parts are cut by size, so a new region adds parts and nothing else changes.
Read back in order, they give exactly the dict that was saved.
"""
from __future__ import annotations

import json
from pathlib import Path

FOLDER = "shiq_crawl_people"
PART_BYTES = 40_000_000  # GitHub warns above 50 MB


def _parts(data_dir: Path) -> list[Path]:
    return sorted((Path(data_dir) / FOLDER).glob("*.json"), key=lambda p: int(p.stem))


_SHARED: dict | None = None  # folder -> records, while the site build shares one copy


def share_crawl_people() -> None:
    """From here on load_crawl_people returns the same dict every time in this process (120 MB of JSON, read a dozen
    times by one site build). For callers that only read it."""
    global _SHARED
    if _SHARED is None:
        _SHARED = {}


def load_crawl_people(data_dir: Path = Path("data")) -> dict[str, dict]:
    """Every record, or {} when the engine has never run."""
    if _SHARED is None:
        return _read(data_dir)
    k = Path(data_dir).resolve()
    if k not in _SHARED:
        _SHARED[k] = _read(data_dir)
    return _SHARED[k]


def _read(data_dir: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in _parts(data_dir):
        out.update(json.loads(f.read_text(encoding="utf-8")))
    return out


def save_crawl_people(people: dict[str, dict], data_dir: Path = Path("data"), limit: int = PART_BYTES) -> list[Path]:
    """Write the records in parts of at most `limit` bytes and drop parts left over from a bigger save."""
    d = Path(data_dir) / FOLDER
    d.mkdir(parents=True, exist_ok=True)
    parts: list[list[str]] = [[]]
    size = 0
    for pid, rec in people.items():
        s = json.dumps({pid: rec}, indent=1, ensure_ascii=False)[2:-2]  # the record without the outer braces
        n = len(s.encode("utf-8")) + 2
        if parts[-1] and size + n > limit:
            parts.append([])
            size = 0
        parts[-1].append(s)
        size += n
    files = []
    for i, recs in enumerate(parts, 1):
        f = d / f"{i}.json"
        f.write_text("{\n" + ",\n".join(recs) + "\n}" if recs else "{}", encoding="utf-8")
        files.append(f)
    for f in _parts(data_dir):
        if f not in files:
            f.unlink()
    return files
