"""Mid-Atlantic's own TennisLink habits (DC, Maryland and Virginia, added 2026-12-26).

- A state's leagues are run by local areas, and the area starts the league's name ("2026 NOVA Adult 18 & Over").
- Singles, Doubles and 18-39 are leagues of their own beside Adult 18+ and 40+.
- The adult leagues' winners meet at one of two regional championships (MD/DC, VA/WV) before Sectionals.
- Championship teams are named by area and captain, "NOVA - Frazier 3.5W", where other sections write
  "NV/Edge/18&Over3.5W".
"""
from __future__ import annotations

import re

# area as TennisLink writes it -> (its district, the name the site shows)
AREAS = {
    "D.C.": ("WASHINGTON D.C.", "Washington DC"), "WASHINGTON D.C.": ("WASHINGTON D.C.", "Washington DC"),
    "ANNE ARUNDEL": ("MARYLAND", "Anne Arundel"), "BALTIMORE": ("MARYLAND", "Baltimore"),
    "CALVERT": ("MARYLAND", "Calvert"), "CARROLL": ("MARYLAND", "Carroll"), "CHARLES": ("MARYLAND", "Charles"),
    "FREDERICK": ("MARYLAND", "Frederick"), "HAGERSTOWN": ("MARYLAND", "Hagerstown"),
    "HARFORD": ("MARYLAND", "Harford"), "HOWARD": ("MARYLAND", "Howard"), "MONTGOMERY": ("MARYLAND", "Montgomery"),
    "PRINCE GEORGES": ("MARYLAND", "Prince George's"), "ST. MARYS": ("MARYLAND", "St. Mary's"),
    "TALBOT": ("MARYLAND", "Talbot"),
    "CHARLOTTESVILLE": ("VIRGINIA", "Charlottesville"), "FREDERICKSBURG": ("VIRGINIA", "Fredericksburg"),
    "HAMPTON ROADS": ("VIRGINIA", "Hampton Roads"), "HARRISONBURG": ("VIRGINIA", "Harrisonburg"),
    "LOUDOUN": ("VIRGINIA", "Loudoun"), "LYNCHBURG": ("VIRGINIA", "Lynchburg"), "NOVA": ("VIRGINIA", "NOVA"),
    "PENINSULA": ("VIRGINIA", "Peninsula"), "RICHMOND": ("VIRGINIA", "Richmond"), "ROANOKE": ("VIRGINIA", "Roanoke"),
    "SHENANDOAH": ("VIRGINIA", "Shenandoah"),
}
# the State pill's area picker for Virginia and Maryland, like NorCal's (Shirin, 2026-12-28). Codes are the site's
# (?area=ri), names as AREAS shows them. Carroll and Talbot ran no 2026 leagues, so they are left out; DC is one area.
AREA_CODES = {
    "VA": {"NO": "NOVA", "LO": "Loudoun", "RI": "Richmond", "CV": "Charlottesville", "FB": "Fredericksburg",
           "HR": "Hampton Roads", "PE": "Peninsula", "HB": "Harrisonburg", "SH": "Shenandoah", "LY": "Lynchburg",
           "RO": "Roanoke"},
    "MD": {"MO": "Montgomery", "PG": "Prince George's", "HO": "Howard", "AA": "Anne Arundel", "BA": "Baltimore",
           "HF": "Harford", "FR": "Frederick", "HG": "Hagerstown", "CA": "Calvert", "CH": "Charles", "SM": "St. Mary's"},
}
_CODE_OF = {name: code for codes in AREA_CODES.values() for code, name in codes.items()}
DISTRICT_OF = {k: v[0] for k, v in AREAS.items()}
DISTRICTS = set(DISTRICT_OF.values())
AREA_NAMES = {v[1] for v in AREAS.values()}
_ALT = "|".join(re.escape(a) for a in sorted(AREAS, key=len, reverse=True))
_LEAGUE = re.compile(rf"(?:20\d\d )?({_ALT})(?= )", re.I)
_TEAM = re.compile(rf"({_ALT}) - (.+?)(?: (\d.*))?$", re.I)


def league_area(league: str) -> str:
    """The area a league's or flight's name starts with ("NOVA"), or ""."""
    m = _LEAGUE.match(league or "")
    return AREAS[m.group(1).upper()][1] if m else ""


def league_kind(text: str) -> str:
    """Mid-Atlantic leagues other sections don't run as leagues of their own: "Singles", "Doubles", "40+ Doubles",
    "Weekday Doubles", "18-39", "40+ Weekday". "" for the usual kinds and for every other section."""
    if not _LEAGUE.match(text or ""):
        return ""
    u = text.upper()
    if "TRI" in u and "LEVEL" in u:
        return ""
    if "COMBO" in u:
        return "Combo"  # weekday, weekend and weeknight combos are one league; the flight says which
    if "MIXED OTHER" in u:
        return "Mixed"
    age = re.search(r"\b(40|55|65|70) ?& ?OVER", u)
    pre = f"{age.group(1)}+ " if age else ""
    day = "Weekday " if "WEEKDAY" in u else ""
    if "SINGLES" in u:
        return f"{pre}{day}Singles"
    if "DOUBLES" in u:
        return f"{pre}{day}Doubles"
    if "18-39" in u:
        return "18-39"
    return f"{pre}{day}".strip() if day else ""


_RUN = re.compile(r"WEEKDAY|WEEKNIGHT|WEEKEND|WINTER|SPRING|SUMMER|FALL", re.I)


def league_run(league: str) -> str:
    """What tells an area's leagues of one kind apart: "Weekend", "Weeknight" ("" when the name says nothing)."""
    return " ".join(w.title() for w in _RUN.findall(league or ""))


def is_local_playoff(cf: dict) -> bool:
    """An area's own playoff between its flight winners ("Richmond Singles 3.0 Women Flight Playoff"), not Nationals'
    "3rd/4th Playoff"."""
    return "MID ATLANTIC" in (cf.get("level") or "").upper() and "PLAYOFF" in (cf.get("name") or "").upper()


def playoff_area(cf: dict) -> str:
    """The area whose playoff it is, from its name or the league of a team that played it."""
    return league_area(cf.get("name")) or league_area(((cf.get("from_team") or "") + "||").split("|")[1])


def split_team(name: str):
    """("NOVA", "Frazier", "3.5W") from "NOVA - Frazier 3.5W", else None."""
    m = _TEAM.match((name or "").strip())
    return (AREAS[m.group(1).upper()][1], m.group(2).strip(), m.group(3) or "") if m else None


def rename_champ_teams(crawl: dict) -> int:
    """Write Mid-Atlantic's championship team names the way every other section's are written, area/captain/division
    ("NOVA/Frazier/18&Over3.5W"), so playoffs, team links and labels treat them alike. The age comes from the
    championship's name. Team ids keep TennisLink's name. Changes ``crawl`` in place; returns names rewritten."""
    n = 0
    # some flights go by their level alone ("Mixed 7.0|9/25/2026"): that date's championship says which one it was
    on: dict[str, set] = {}
    for m in (crawl.get("matches") or {}).values():
        for tid in (m.get("teams") or []) if m.get("kind") == "champ" else []:
            q = (tid or "").split("|")
            if len(q) > 3 and q[1].upper().startswith("MID-ATLANTIC"):
                on.setdefault(q[2], set()).add(q[1].split(" Championship")[0])

    def new(name, champ_name, date=""):
        p = split_team(name)
        if "MID-ATLANTIC" not in (champ_name or "").upper() and len(on.get(date, ())) == 1:
            champ_name = f"{next(iter(on[date]))} - {champ_name}"
        u = (champ_name or "").upper()
        if not p or "MID-ATLANTIC" not in u:
            return None
        area, cap, lv = p
        lv = lv.replace(",", "/").replace(" ", "")
        mixed = "MIXED" in u and not re.search(r"\d[MW]$", lv) and ("ADULT" not in u or lv.endswith("X"))
        if "TRI-LEVEL" in u:
            div = "TriLevel"
        else:
            ages = re.findall(r"(?:ADULT|MIXED) (18|40|55|65)", u)
            age = ages[-1 if mixed else 0] if ages else ""
            div = f"{age}&Over" if age else ""
        return f"{area}/{cap}/{'Mixed' if mixed else ''}{div}{lv.rstrip('X') if mixed else lv}"

    for m in (crawl.get("matches") or {}).values():
        if m.get("kind") != "champ" or "MID ATLANTIC" not in (m.get("level") or "").upper():
            continue
        for side, tid in zip(("home", "away"), m.get("teams") or ("", "")):
            # the match page says only "Mixed 6.0": its team id carries the championship's full name
            q = (tid or "").split("|")
            if v := new(m.get(side), *q[1:3]) if len(q) > 3 else new(m.get(side), m.get("league")):
                m[side], n = v, n + 1
    for tid, t in (crawl.get("teams") or {}).items():
        if t.get("kind") == "champ":
            if v := new(t.get("name"), *tid.split("|")[1:3]):
                t["name"], n = v, n + 1
    return n + _name_winners(crawl)


def _team_key(name: str):
    """(captain, age, top level) of "NOVA/McKeel/Mixed40&Over7.0" and of "Mid-Atlantic/McKeel/40&Over7.0XD" alike."""
    m = re.match(r"[^/]+/\s*([^/]+?)/?(TriLevel|(?:Mixed)?(\d\d)&Over)\s*(\d+\.\d)(.*)$", name or "", re.I)
    if not m:
        return None
    mixed = "mixed" in m.group(2).lower() or m.group(5).upper().startswith("X")
    return (m.group(1).split()[-1].lower(), m.group(3) or "tri", m.group(4),
            "X" if mixed else (re.findall(r"[MW]", m.group(5).upper()) or [""])[-1])


def _name_winners(crawl: dict) -> int:
    """TennisLink renames the team that wins Sectionals to "Mid-Atlantic/McKeel/...", often in the middle of it, so one
    team would show as two rows with its record split. Inside the section it keeps the area name it came with."""
    ours = [m for m in (crawl.get("matches") or {}).values()
            if m.get("kind") == "champ" and "MID ATLANTIC" in (m.get("level") or "").upper()]
    areas: dict[tuple, set] = {}
    for m in ours:
        for side in ("home", "away"):
            nm = m.get(side) or ""
            if nm.split("/")[0] in AREA_NAMES and (k := _team_key(nm)):
                areas.setdefault(k, set()).add(nm)
    n = 0
    for m in ours:
        for side in ("home", "away"):
            nm = m.get(side) or ""
            if nm.upper().startswith("MID-ATLANTIC/") and len(got := areas.get(_team_key(nm), ())) == 1:
                m[side], n = next(iter(got)), n + 1
    return n


def is_regional(champ_name: str) -> bool:
    return "MID-ATLANTIC" in (champ_name or "").upper() and "REGIONAL CHAMPIONSHIP" in champ_name.upper()


def area_code(league: str) -> str:
    """The area picker's code for a Virginia or Maryland league or flight ("2026 RICHMOND Singles" -> "RI"), or ""."""
    return _CODE_OF.get(league_area(league), "")
