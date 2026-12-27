"""Where a player lives, for the line under their name: "Alexandria, VA".

The list a player is on names the USTA district they registered with, which isn't always where they live: a third of the
Washington DC list lives in Virginia and another third in Maryland, and NorCal's code "SF" isn't a state. The list row
carries the home state itself, so that wins; the district only fills in when there is no row."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

from engine.normalize import city_case

DATA = Path(__file__).resolve().parent.parent / "data"
LISTS = ("sf", "dc", "md", "va")  # the lists whose district and home state can differ
DISTRICT_STATE = {"SF": "CA", "NO. CALIFORNIA": "CA", "NORTHERN CALIFORNIA": "CA", "WASHINGTON D.C.": "DC", "MARYLAND": "MD", "VIRGINIA": "VA"}


def _par1(url: str | None) -> str:
    m = re.search(r"[?&]par1=([^&]+)", url or "")
    return unquote(m.group(1)) if m else ""


@lru_cache(maxsize=1)
def _homes() -> dict[str, tuple[str, str]]:
    """{TennisLink id: (city, two-letter home state)} from the year-end lists, the newest list winning."""
    out = {}
    for code in LISTS:
        for f in sorted(DATA.glob(f"ntrp_{code}_[0-9][0-9][0-9][0-9].json")):
            for r in json.loads(f.read_text()):
                k, st = _par1(r.get("history_url")), (r.get("state") or "").strip().upper()
                if k and re.fullmatch(r"[A-Z]{2}", st):
                    out[k] = ((r.get("city") or "").strip(), st)
    return out


def home_state(info: dict, p: dict) -> str:
    """The player's home state: their list row's, else the one on file with a district spelled as its state."""
    row = _homes().get(info.get("tl_pid") or _par1(p.get("history_url")))
    if row and (not info.get("city") or row[0].lower() == info["city"].strip().lower()):
        return row[1]
    st = (info.get("state") or p.get("state") or "").strip()
    return DISTRICT_STATE.get(st.upper(), st)


def city_state(info: dict, p: dict) -> str:
    return ", ".join(x for x in (city_case(info.get("city") or ""), home_state(info, p)) if x)
