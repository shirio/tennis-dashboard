import json

from engine.crawl_people import load_crawl_people, save_crawl_people


def _people(n):
    return {f"p{i}": {"name": f"Zoë {i}", "timeline": {"1/2/2026": [3.1, 3.2]}, "lines": {}} for i in range(n)}


def test_round_trip_in_parts_keeps_every_record_and_order(tmp_path):
    people = _people(50)
    files = save_crawl_people(people, tmp_path, limit=1000)
    assert len(files) > 2
    assert all(f.stat().st_size <= 1000 for f in files)
    back = load_crawl_people(tmp_path)
    assert back == people and list(back) == list(people)


def test_smaller_save_drops_old_parts(tmp_path):
    save_crawl_people(_people(50), tmp_path, limit=1000)
    save_crawl_people(_people(2), tmp_path, limit=1000)
    assert [f.name for f in (tmp_path / "shiq_crawl_people").iterdir()] == ["1.json"]
    assert load_crawl_people(tmp_path) == _people(2)


def test_empty_and_missing(tmp_path):
    assert load_crawl_people(tmp_path) == {}
    f, = save_crawl_people({}, tmp_path)
    assert json.loads(f.read_text()) == {}
