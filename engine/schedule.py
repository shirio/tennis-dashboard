"""
engine/schedule.py
League calendar: registration deadlines, start/end dates and weekly play days for every
league a state runs in a year, from the state's published schedule (e.g. USTA Nevada's
2027 schedule PDF). The Schedule page (schedule.html) and the Home "Schedule" card read it.

Source files (hand-entered from the published schedule, one per state and year):
    data/schedule/<st>-<year>.json
        {"state": "NV", "year": 2027, "source": "<url of the published schedule>",
         "estimated": true,                  # optional: dates guessed from last year's until the state posts its own
         "leagues": [
           {"season": "summer", "tag": "18+",          # tag as on the Leagues page: 18+, 40+, Weekday, Tri-Level, Senior ...
            "area": "Denver Metro",                   # optional: states that run areas with their own dates (Colorado); the page gets an Area picker
            "sub": "Indoor",                          # optional: tells same-season leagues apart ("Fall Indoor 18+")
            "div": "X",                               # optional: league-wide gender (X = mixed); flights carry their own
            "numbers": "2027-06-04",                  # team numbers available (optional)
            "deadline": "2027-06-18",                 # team registration deadline
            "start": "2027-07-05", "start_week": true, # start date; start_week = "week of" (flights play their own day that week)
            "end": "2027-08-27",                      # optional
            "est_end": {"W": "2027-09-08"},           # optional: estimated last match per gender when no end is published
            "playoffs": [{"kind": "districts" | "sectionals", "start": "...", "end": "...", "where": "Las Vegas",
                          "levels": ["3.5/4.0/4.5"]}],   # levels optional: which flights (default all)
            "flights": [{"div": "W", "level": "3.0", "day": "Mon", "time": "6 PM", "start": "..."}]}]}

Section and national playoffs every state shares (Sectionals, Nationals), one file per year:
    data/schedule/events-<year>.json
        {"year": 2027, "events": [
           {"kind": "sectionals" | "nationals", "tag": "55+", "div": "X",   # div only for mixed rows
            "levels": ["6.0", "8.0"], "start": "2027-01-07", "end": "2027-01-08", "where": "Missoula, MT",
            "deadline": "2026-12-18", "season": "fall", "section": "Intermountain"}]}  # deadline, season, section optional
    The year before's Sectionals also go out as "last", shown where this year's are not posted yet.
    A non-mixed row takes its genders from the state's own leagues with that tag and level (men, women or both).

Output: sitedata/<st>/schedule.js   TM.schedule({"state": "NV", "years": {"2027": {...}}})
Dates go out as m/d/yyyy like every other sitedata date.

Run alone: python -m engine.schedule   (build_site calls write_all() too)
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

SRC = Path("data/schedule")
OUT = Path("sitedata")
SEASONS = ("winter", "spring", "summer", "fall")
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DIVS = ("W", "M", "X")
DATE_KEYS = ("numbers", "deadline", "start", "end")


def _mdy(iso: str | None) -> str | None:
    if not iso:
        return None
    d = date.fromisoformat(iso)
    return f"{d.month}/{d.day}/{d.year}"


def check(doc: dict) -> list[str]:
    """Problems in one source file (empty list = fine)."""
    errs = []
    for i, lg in enumerate(doc.get("leagues", [])):
        at = f"league {i} ({lg.get('season')} {lg.get('tag')})"
        if lg.get("season") not in SEASONS:
            errs.append(f"{at}: season must be one of {SEASONS}")
        if not lg.get("tag"):
            errs.append(f"{at}: missing tag")
        if re.search(r"\bNTA\b", str(lg.get("tag", ""))):
            errs.append(f"{at}: tag must not say NTA")  # league naming rule (Shirin, 2026-11-27)
        for k in DATE_KEYS:
            if lg.get(k):
                try:
                    date.fromisoformat(lg[k])
                except ValueError:
                    errs.append(f"{at}: {k} is not YYYY-MM-DD")
        if lg.get("start") and lg.get("end") and lg["end"] < lg["start"]:
            errs.append(f"{at}: ends before it starts")
        if lg.get("deadline") and lg.get("start") and lg["deadline"] > lg["start"]:
            errs.append(f"{at}: deadline after start")
        for po in lg.get("playoffs", []):
            if po.get("kind") not in ("districts", "sectionals"):
                errs.append(f"{at}: playoff kind must be districts or sectionals")
            for k in ("start", "end"):
                try:
                    date.fromisoformat(po.get(k) or "")
                except ValueError:
                    errs.append(f"{at}: playoff {k} is not YYYY-MM-DD")
        if not lg.get("flights"):
            errs.append(f"{at}: no flights")
        for f in lg.get("flights", []):
            if f.get("div", lg.get("div")) not in DIVS:
                errs.append(f"{at}: flight {f.get('level')} needs div W, M or X")
            if f.get("day") and f["day"] not in DAYS:
                errs.append(f"{at}: flight {f.get('level')} day {f['day']!r} not in {DAYS}")
            if not f.get("level"):
                errs.append(f"{at}: flight without level")
    return errs


def compact(doc: dict) -> dict:
    """Source file -> the shape the browser reads (m/d/yyyy dates, nulls dropped)."""
    out = []
    for lg in doc["leagues"]:
        row = {"season": lg["season"], "tag": lg["tag"]}
        if lg.get("sub"):
            row["sub"] = lg["sub"]
        if lg.get("area"):
            row["area"] = lg["area"]
        for k in DATE_KEYS:
            if lg.get(k):
                row[k] = _mdy(lg[k])
        if lg.get("start_week"):
            row["wk"] = 1
        if lg.get("est_end"):
            row["ee"] = {k: _mdy(v) for k, v in lg["est_end"].items()}
        if lg.get("note"):
            row["note"] = lg["note"]
        if lg.get("playoffs"):
            row["po"] = [dict({"kind": p["kind"], "start": _mdy(p["start"]), "end": _mdy(p["end"])},
                              **{k: p[k] for k in ("where", "levels") if p.get(k)}) for p in lg["playoffs"]]
        fl = []
        for f in lg["flights"]:
            x = {"div": f.get("div", lg.get("div")), "level": f["level"]}
            for k in ("day", "time"):
                if f.get(k):
                    x[k] = f[k]
            if f.get("start"):
                x["start"] = _mdy(f["start"])
            fl.append(x)
        row["flights"] = fl
        out.append(row)
    y = {"leagues": out}
    if doc.get("source"):
        y["source"] = doc["source"]
    if doc.get("estimated"):  # dates guessed from last year's until the state posts its schedule
        y["est"] = 1
    return y


EVENT_KINDS = ("sectionals", "nationals")


def check_events(doc: dict) -> list[str]:
    errs = []
    for i, ev in enumerate(doc.get("events", [])):
        at = f"event {i} ({ev.get('kind')} {ev.get('tag')} {ev.get('start')})"
        if ev.get("kind") not in EVENT_KINDS:
            errs.append(f"{at}: kind must be one of {EVENT_KINDS}")
        if not ev.get("tag") or not ev.get("levels"):
            errs.append(f"{at}: needs tag and levels")
        if ev.get("div") not in (None, "X"):
            errs.append(f"{at}: div is only for mixed (X)")
        if ev.get("season") not in (None,) + SEASONS:
            errs.append(f"{at}: season must be one of {SEASONS}")
        for k in ("start", "end", "deadline"):
            if k in ("start", "end") or ev.get(k):
                try:
                    date.fromisoformat(ev.get(k) or "")
                except ValueError:
                    errs.append(f"{at}: {k} is not YYYY-MM-DD")
    return errs


def compact_events(doc: dict, leagues: list[dict], section: str = "Intermountain") -> list[dict]:
    """Shared Sectionals/Nationals rows for one state's year, flights resolved against its leagues. A row with a
    "section" goes only to that section's states (Intermountain Sectionals are not NorCal's, Shirin 2026-12-09)."""
    out = []
    for ev in doc.get("events", []):
        if ev.get("section") and ev["section"] != section:
            continue
        fl, season = [], ev.get("season")
        for lv in ev["levels"]:
            if ev.get("div") == "X":
                fl.append({"div": "X", "level": lv})
                continue
            divs = []
            for lg in leagues:
                if lg["tag"] != ev["tag"]:
                    continue
                for f in lg["flights"]:
                    d = f.get("div", lg.get("div"))
                    if f["level"] == lv and d in ("W", "M") and d not in divs:
                        divs.append(d)
                        season = season or lg["season"]
            fl += [{"div": d, "level": lv} for d in sorted(divs or ["W", "M"], key="WM".index)]
        row = {"kind": ev["kind"], "tag": ev["tag"], "start": _mdy(ev["start"]), "end": _mdy(ev["end"]), "flights": fl}
        for k in ("where",):
            if ev.get(k):
                row[k] = ev[k]
        if ev.get("deadline"):
            row["deadline"] = _mdy(ev["deadline"])
        if season:
            row["season"] = season
        out.append(row)
    return out


_SECTION_OF = {"SF": "NorCal", "DC": "Mid-Atlantic", "MD": "Mid-Atlantic", "VA": "Mid-Atlantic"}  # areas outside Intermountain (build_site.AREA_SECTION)


def write_all(src: Path = SRC, out: Path = OUT) -> dict:
    """Writes sitedata/<st>/schedule.js for every state with a source file. Returns {st: [years]}."""
    by_state: dict[str, dict] = {}
    events: dict[str, dict] = {}
    for fp in sorted(src.glob("events-*.json")):
        doc = json.loads(fp.read_text(encoding="utf-8"))
        errs = check_events(doc)
        if errs:
            raise ValueError(f"{fp}:\n  " + "\n  ".join(errs))
        events[str(doc["year"])] = doc
    for fp in sorted(src.glob("*-*.json")):
        if fp.name.startswith("events-"):
            continue
        doc = json.loads(fp.read_text(encoding="utf-8"))
        errs = check(doc)
        if errs:
            raise ValueError(f"{fp}:\n  " + "\n  ".join(errs))
        st = doc["state"].lower()
        y = compact(doc)
        if str(doc["year"]) in events:
            y["events"] = compact_events(events[str(doc["year"])], doc["leagues"], _SECTION_OF.get(st.upper(), "Intermountain"))
        # last year's Sectionals: a guide on league pages until this year's dates are posted (Shirin, 2026-12-27)
        last = events.get(str(doc["year"] - 1))
        if last:
            rows = compact_events({"events": [e for e in last["events"] if e["kind"] == "sectionals"]}, doc["leagues"],
                                  _SECTION_OF.get(st.upper(), "Intermountain"))
            if rows:
                y["last"] = rows
        by_state.setdefault(st, {})[str(doc["year"])] = y
    for st, years in by_state.items():
        (out / st).mkdir(parents=True, exist_ok=True)
        body = json.dumps({"state": st.upper(), "years": years}, separators=(",", ":"), ensure_ascii=False)
        (out / st / "schedule.js").write_text(f"TM.schedule({body});\n", encoding="utf-8")
    return {st: sorted(ys) for st, ys in by_state.items()}


if __name__ == "__main__":
    print(write_all())
