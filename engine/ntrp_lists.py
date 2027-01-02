"""TennisLink year-end NTRP lists in data/: which files they are, and in what order to read them.

Two kinds of file hold them (Shirin approved the nationwide pull, 2027-01-01):
- state lists, ntrp_<st>_<year>.json with a two-letter code (nv, ut, id, co, mt, wy, dc, md, va, nc, sf);
- section lists, ntrp_<section>_<year>.json (socal, texas, southern, ...), whose rows name their own
  "section" and "district".
A player on both (Mid-Atlantic's section list repeats DC, Maryland and Virginia; NorCal's repeats nc/sf)
takes the section list's row: those were pulled Jan 1-2, 2027, after the December state pulls, and carry
appeals since (David Halleck: nc 5.0 C, norcal 4.5 A). A blank row never replaces a rating.
Not lists: ntrp_lookups_<year>.json (a dict of looked-up roster levels) and ntrp_nv_<year>_computer.json.
"""
import os
import re

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
_NAME = re.compile(r"ntrp_([a-z]+)_(\d{4})\.json$")
_NOT_LISTS = {"lookups"}


def list_files(year: int | None = None, data_dir: str | None = None) -> list[tuple[str, int, str]]:
    """[(path, year, code)] for every year-end list, oldest year first; within a year the state lists
    come before the section lists, so a reader where the last row with a level wins (or the first, reading
    reversed) lets the section list settle a player on both."""
    d = data_dir or DATA_DIR
    out = []
    for name in os.listdir(d) if os.path.isdir(d) else []:
        m = _NAME.fullmatch(name)
        if not m or m.group(1) in _NOT_LISTS or (year is not None and int(m.group(2)) != year):
            continue
        out.append((os.path.join(d, name), int(m.group(2)), m.group(1)))
    return sorted(out, key=lambda t: (t[1], len(t[2]) != 2, t[2]))


def is_state_code(code: str) -> bool:
    return len(code) == 2
