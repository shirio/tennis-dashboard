#!/usr/bin/env python3
"""
scrapers/tl_ntrp_lookup.py
Look up the NTRP (level, rating type letter, rating date) of registration-roster
players who are not on any year-end ratings list we have, by name, with
TennisLink's "Find NTRP Rating Info" box (first and last name, nationwide).

Run right after a registration refresh (scrapers/tl_year_rosters.py --refresh),
so a new person gets their letter in the same pull instead of waiting for the
next full ratings-list crawl. Example: Brenda Bourn (DTC4, 2027 40+ W 3.0) is
on no Intermountain list because she lives in Lake Havasu City, AZ; the lookup
returns her 3.0 C, 12/31/2026.

Results are kept in data/ntrp_lookups_<year>.json (one cache for all regions):
  {"<code>": {"<norm name>": {"name", "roster_ntrp", "teams": [tid...],
      "searched_at", "status": found|ambiguous|not_found,
      "pick": {name, gender, city, state, level, rating_date, rating_type, history_url} | null,
      "candidates": [...]}}}
and each matching roster row in data/tl_rosters_<year>_<code>.json gets
"lookup": <pick> (status found only).

Picking among people with the same name nationwide: keep those whose level is
the roster's NTRP; then, if more than one, those living in the region's states;
exactly one left -> found, otherwise ambiguous (nothing written to the roster).
A name already looked up is not searched again, except not_found / ambiguous
ones after 7 days.

Usage:
    python3 scrapers/tl_ntrp_lookup.py --year 2027 --code nv
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from scrapers import scrape_tl_teams as stt  # noqa: E402
from scrapers.ntrp_list import parse_results_html  # noqa: E402
from scrapers.scrape_ntrp_list import SEARCH_URL, _dismiss_cookie_banner  # noqa: E402

REGION_STATES = {"nv": {"NV"}, "id": {"ID"}, "ut": {"UT"}, "co": {"CO"}, "mt": {"MT"}, "wy": {"WY"},
                 "sf": {"CA", "NV"}, "dc": {"DC", "MD", "VA"}, "md": {"MD", "DC", "VA"}, "va": {"VA", "DC", "MD"}}
RETRY_AFTER = timedelta(days=7)


def lvl(x) -> str:
    try:
        return f"{float(str(x).split()[0]):.1f}"
    except (TypeError, ValueError, IndexError):
        return ""


def known_names(year: int) -> set[str]:
    """Everyone on a year-end list we hold for this rating year (any region)."""
    out = set()
    for f in (ROOT / "data").glob(f"ntrp_*_{year}*.json"):
        try:
            rows = json.loads(f.read_text())
        except Exception:
            continue
        if isinstance(rows, list):
            out |= {stt.norm(r["name"]) for r in rows if r.get("name")}
    return out


def search(page, name: str) -> list[dict]:
    page.goto(SEARCH_URL, wait_until="commit", timeout=60_000)
    page.wait_for_selector("#q_ntrp_input", state="attached", timeout=120_000)
    _dismiss_cookie_banner(page)
    page.evaluate("(n) => { document.querySelector('#q_ntrp_input').value = n;"
                  " document.querySelector('#btnSearchNTRP').click(); }", name)
    for _ in range(40):
        page.wait_for_timeout(500)
        body = page.inner_text("body")
        if "NTRP Information for Members Matching" in body or "No records" in body or "no records" in body:
            break
    stt._check_blocked(page)
    return parse_results_html(page.content())


def pick(cands: list[dict], roster_ntrp, states: set[str]):
    same = [c for c in cands if lvl(c.get("level")) == lvl(roster_ntrp)] or cands
    if len(same) > 1:
        local = [c for c in same if (c.get("state") or "").upper() in states]
        same = local or same
    return same[0] if len(same) == 1 else None


def main():
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--code", required=True)
    ap.add_argument("--max", type=int, default=0, help="stop after this many searches (0 = all)")
    a = ap.parse_args()
    ros_p = ROOT / "data" / f"tl_rosters_{a.year}_{a.code}.json"
    cache_p = ROOT / "data" / f"ntrp_lookups_{a.year}.json"
    ros = json.loads(ros_p.read_text())
    cache = json.loads(cache_p.read_text()) if cache_p.exists() else {}
    mine = cache.setdefault(a.code, {})
    known = known_names(a.year)
    now = datetime.now()

    want = {}   # norm name -> {name, roster_ntrp, teams}
    for tid, t in ros["teams"].items():
        for r in t.get("roster", []):
            k = stt.norm(r["name"])
            if k in known:
                continue
            w = want.setdefault(k, {"name": r["name"], "roster_ntrp": r.get("ntrp"), "teams": []})
            w["teams"].append(tid)
    todo = []
    for k, w in want.items():
        c = mine.get(k)
        if c and (c["status"] == "found" or now - datetime.fromisoformat(c["searched_at"]) < RETRY_AFTER):
            c["teams"] = w["teams"]
            continue
        todo.append(k)
    if a.max:
        todo = todo[:a.max]
    print(f"{a.code} {a.year}: {len(want)} roster players not on a ratings list; {len(todo)} to look up", flush=True)

    if todo:
        with sync_playwright() as p:
            ctx, page = stt.open_browser(p)
            try:
                stt.session_login(page)
            except stt.CaptchaRequired:
                print("[captcha] sign in with scrapers/tl_signin.py, then rerun", flush=True)
                ctx.close()
                sys.exit(stt.CAPTCHA_EXIT)
            for i, k in enumerate(todo, 1):
                w = want[k]
                parts = w["name"].split()
                q = f"{parts[0]} {parts[-1]}" if len(parts) > 1 else w["name"]
                try:
                    cands = [c for c in search(page, q) if stt.norm(c["name"]) == stt.norm(q) or
                             stt.norm(c["name"]) == k]
                except RuntimeError:
                    raise
                except Exception as e:
                    print(f"  [{i}/{len(todo)}] {w['name']}: [warn] {e}", flush=True)
                    continue
                pk = pick(cands, w["roster_ntrp"], REGION_STATES.get(a.code, set()))
                status = "found" if pk else ("ambiguous" if cands else "not_found")
                mine[k] = dict(w, searched_at=now.isoformat(timespec="minutes"), status=status, pick=pk,
                               candidates=cands if status == "ambiguous" else [])
                shown = f"{pk['level']} {pk.get('rating_type') or ''} {pk.get('rating_date') or ''} " \
                        f"({pk.get('city')}, {pk.get('state')})" if pk else f"{len(cands)} matches"
                print(f"  [{i}/{len(todo)}] {w['name']}: {status} {shown}", flush=True)
                cache_p.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
                time.sleep(2)
            ctx.close()

    n = 0
    for t in ros["teams"].values():
        for r in t.get("roster", []):
            c = mine.get(stt.norm(r["name"]))
            if c and c["status"] == "found":
                r["lookup"] = c["pick"]
                n += 1
            else:
                r.pop("lookup", None)
    ros_p.write_text(json.dumps(ros, indent=1, ensure_ascii=False))
    cache_p.write_text(json.dumps(cache, indent=1, ensure_ascii=False))
    st = {s: sum(1 for k in want if mine.get(k, {}).get("status") == s) for s in ("found", "ambiguous", "not_found")}
    print(f"LOOKUPS {a.code} {a.year}: {st['found']} found, {st['ambiguous']} ambiguous, "
          f"{st['not_found']} not found; {n} roster rows tagged", flush=True)


if __name__ == "__main__":
    main()
