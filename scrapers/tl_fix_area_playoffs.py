#!/usr/bin/env python3
"""
scrapers/tl_fix_area_playoffs.py
Re-crawl championship flights that were saved under a short link name.

NorCal area playoffs are linked from team pages as "SF", "EB", "MA", "- MA - 1"
and so on, and every league and level playing on the same day uses the same
name. The crawl used to key flights by "<link>|<date>", so those flights
overwrote each other and most teams' own area playoff was never fetched.

For every league team of --district whose champs entry still uses a short
link name (no "link" field and a name that differs from the stored flight's
full event name) that more than one league + flight uses, open its team page once per league + flight + link + date,
collect the flight under "<full event name>|<date>", point the teams at it,
and (re)fetch every scorecard of the re-collected flights. Then drop the old
short-name flights and playoff teams nothing refers to any more.

    ~/.venvs/tennis-dashboard/bin/python scrapers/tl_fix_area_playoffs.py --year 2026 [--district "NO. CALIFORNIA"] [--dry-run]

Then: scrapers/resolve_tl_players.py --year Y and scripts/split_crawl.py Y.
"""
import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright  # noqa: E402
import scrapers.scrape_tl_teams as stt  # noqa: E402


def affected(d, district):
    """{pre_key: (link, date, [(tid, champs index)])} for short-name entries."""
    groups = {}
    for tid, t in d["teams"].items():
        if t.get("kind") != "league" or stt.norm_area(t.get("district", "")) != district:
            continue
        for i, c in enumerate(t.get("champs") or []):
            if c.get("link"):
                continue
            cf = d["champ_flights"].get(f"{c['name']}|{c['date']}")
            if cf and cf.get("name", "") == c["name"]:
                continue  # already keyed by its full name
            pre = stt.champ_pre_key(t, c["name"], c["date"])
            groups.setdefault(pre, (c["name"], c["date"], []))[2].append((tid, i))
    # a short key only one league + flight uses holds that flight: leave it
    users = {}
    for link, date, _ in groups.values():
        users[f"{link}|{date}"] = users.get(f"{link}|{date}", 0) + 1
    return {pre: g for pre, g in groups.items() if users[f"{g[0]}|{g[1]}"] > 1}


def cleanup(d, old_keys):
    used = {f"{c['name']}|{c['date']}" for t in d["teams"].values() for c in t.get("champs") or []}
    gone = [k for k in old_keys if k not in used and k in d["champ_flights"]]
    for k in gone:
        del d["champ_flights"][k]
    keep = {mid for cf in d["champ_flights"].values() for mid in cf.get("match_ids", [])}
    stale = [k for k, m in d["matches"].items()
             if m.get("kind") == "champ" and k[1:] not in keep
             and any(tid.startswith("CHAMP|") and "|".join(tid.split("|")[1:3]) in gone
                     for tid in m.get("teams", []))]
    for k in stale:
        del d["matches"][k]
    refs = {tid for m in d["matches"].values() for tid in m.get("teams", [])}
    teams = [tid for tid, t in d["teams"].items()
             if t.get("kind") == "champ" and tid not in refs]
    for tid in teams:
        del d["teams"][tid]
    print(f"removed {len(gone)} old flights, {len(stale)} orphan scorecards, "
          f"{len(teams)} unused playoff teams", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--district", default="NO. CALIFORNIA")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    stt.set_year(a.year)
    d = stt.load_store()
    district = stt.norm_area(a.district)
    groups = affected(d, district)
    old_keys = {f"{link}|{date}" for link, date, _ in groups.values()}
    print(f"{a.year} {district}: {sum(len(g[2]) for g in groups.values())} team entries "
          f"in {len(groups)} league/flight playoff groups; {len(old_keys)} short keys", flush=True)
    if a.dry_run:
        for pre, (link, date, refs) in sorted(groups.items()):
            print(f"  {pre}: {len(refs)} teams")
        return
    keys = d["_progress"].setdefault("champ_keys", {})
    q = d["_progress"]["match_queue"]
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired:
            print("[captcha] sign in with scrapers/tl_signin.py, then rerun")
            ctx.close()
            sys.exit(stt.CAPTCHA_EXIT)
        try:
            t0 = time.time()
            for n, (pre, (link, date, refs)) in enumerate(sorted(groups.items()), 1):
                ckey = keys.get(pre)
                if not ckey:
                    for tid, _ in refs:  # first team whose page has the link
                        url = d["teams"][tid].get("url")
                        if not url:
                            continue
                        try:
                            ckey = stt.crawl_champ(page, d, None, {"name": link, "date": date}, tid, url)
                        except RuntimeError:
                            raise
                        except Exception as e:
                            print(f"  [warn] {pre} via {tid}: {e}", flush=True)
                        if ckey:
                            break
                    if not ckey:
                        print(f"  [warn] {pre}: not found", flush=True)
                        continue
                    keys[pre] = ckey
                    for mid in d["champ_flights"][ckey]["match_ids"]:
                        d["matches"].pop(f"C{mid}", None)  # refetch under the new key
                        q[f"C{mid}"] = {"tl_id": mid, "t": 12, "champ": ckey}
                for tid, i in refs:
                    d["teams"][tid]["champs"][i] = stt.champ_ref(ckey, link)
                print(f"  [{n}/{len(groups)}] {pre} -> {ckey}: "
                      f"{len(d['champ_flights'][ckey]['match_ids'])} matches "
                      f"({(time.time() - t0) / n:.1f}s each)", flush=True)
                if n % 10 == 0:
                    stt.save_store(d)
            stt.save_store(d)
            todo = [(k, v) for k, v in q.items() if k[0] == "C" and v.get("champ") in set(keys.values())
                    and not d["matches"].get(k, {}).get("lines")]
            print(f"fetching {len(todo)} scorecards", flush=True)
            for j, (k, v) in enumerate(todo, 1):
                try:
                    stt.fetch_match(page, d, k, v)
                except RuntimeError:
                    raise
                except Exception as e:
                    print(f"  [warn] {k}: {e}", flush=True)
                if j % 25 == 0:
                    print(f"  {j}/{len(todo)} scorecards", flush=True)
                    stt.save_store(d)
        finally:
            stt.save_store(d)
            ctx.close()
    cleanup(d, old_keys)
    stt.clean_store(d)
    stt.save_store(d)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
