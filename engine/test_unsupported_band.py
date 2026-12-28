"""The "Incomplete page" band in assets/site.js names every USTA section the site can show a page for."""
import re
from pathlib import Path

from engine.build_directory import SECTION_SLUGS
from engine.build_site import SECTION_ALIASES

JS = (Path(__file__).resolve().parents[1] / "assets" / "site.js").read_text(encoding="utf-8")


def _table(name: str) -> str:
    return re.search(r"var %s = \{(.*?)\};" % name, JS, re.S).group(1)


def test_every_section_folder_has_a_name():
    names = dict(re.findall(r"(\w+): \['([^']+)'", _table("UNSUP")))
    assert set(names) == set(SECTION_SLUGS.values())
    # the section names are the map's, which is how the band knows a section got its data
    on_map = set(re.findall(r"'([^']+)': '", _table("SEC_STATES")))
    assert set(names.values()) - on_map == {"Caribbean"}  # not drawn on the map


def test_every_nationals_team_prefix_is_known():
    known = set(re.findall(r"\w+: \['([^']+)'", _table("UNSUP"))) | set(re.findall(r"'([^']+)': '", _table("UNSUP_AS")))
    assert set(SECTION_ALIASES.values()) - known == {"Intermountain"}  # always supported
