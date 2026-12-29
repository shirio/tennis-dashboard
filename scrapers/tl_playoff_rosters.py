#!/usr/bin/env python3
"""Playoff team rosters from a championship scorecard's Player Roster tab.
Clicking the team name opens the local league team, so this reads the tab instead.
The tab lists each playoff team's players and its level (League Type/NTRP/Gender);
it has no per-player level, so `level` is the team's NTRP. Resumable.
    python scrapers/tl_playoff_rosters.py --targets T --out O
"""
from __future__ import annotations
import argparse, json, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from playwright.sync_api import sync_playwright  # noqa: E402
import scrapers.scrape_tl_teams as stt  # noqa: E402

TAB = "#ctl00_mainContent_lnkCPMatchAnchorPlayerRoster"
_DQ = re.compile(r"\s*-?\s*\(DQ\)\s*\*?\s*$", re.I)


def key(n):
    return re.sub(r"[^a-z]", "", stt.norm(_DQ.sub("", n)).lower())


def blocks(txt):
    out = []
    for b in txt.split("Individual Team Roster")[1:]:
        b = b.split("Learn More")[0]
        ls = [l.strip() for l in b.splitlines() if l.strip()]
        rec = {"team": "", "start": "", "section": "", "championship": "", "champ_level": "",
               "league_type": "", "ntrp": "", "facility": "", "captains": [], "roster": []}
        try:
            i = ls.index(next(l for l in ls if l.startswith("Team Name")))
            p = ls[i + 1].split("\t")
            rec["team"], rec["start"] = p[0].strip(), (p[2].strip() if len(p) > 2 else "")
        except (StopIteration, IndexError):
            continue
        for j, l in enumerate(ls):
            if l.split("\t")[0] == "Section" and j + 1 < len(ls):
                q = [x.strip() for x in ls[j + 1].split("\t")]
                rec["section"], rec["district"] = q[0], (q[1] if len(q) > 1 and "District" in l else "")
            if l.startswith("Championship") and "League Type" in l and j + 1 < len(ls):
                p = [x.strip() for x in ls[j + 1].split("\t")]
                rec["championship"], rec["champ_level"] = p[0], (p[1] if len(p) > 1 else "")
                lt = p[2] if len(p) > 2 else ""
                rec["league_type"] = lt
                q = [x.strip() for x in lt.split("/")]
                rec["ntrp"] = q[1] if len(q) > 1 else ""
            if l.startswith("Facility Name") and j + 1 < len(ls):
                rec["facility"] = ls[j + 1].split("\t")[0]
        try:
            c = ls.index("Captain Name"); pl = next(k for k, l in enumerate(ls) if l.startswith("Player\tPlayer Number"))
            rec["captains"] = ls[c + 1:pl]
            for l in ls[pl + 1:]:
                p = l.split("\t")
                if len(p) >= 2 and re.fullmatch(r"\d+", p[-1].strip()):
                    nm = p[0].strip()
                    rec["roster"].append({"name": _DQ.sub("", nm).strip(), "dq": bool(_DQ.search(nm))})
        except (ValueError, StopIteration):
            pass
        out.append(rec)
    return out


def lvl(v):
    return f"{v}.0" if re.fullmatch(r"\d", v or "") else (v or "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--targets", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    tg = json.loads(Path(a.targets).read_text())
    op = Path(a.out)
    out = json.loads(op.read_text()) if op.exists() else {"teams": {}, "failed": {}}
    todo = [t for t in tg["teams"] if t["team_key"] not in out["teams"]]
    if a.limit:
        todo = todo[:a.limit]
    print(f"{len(todo)} teams to read ({len(out['teams'])} done)", flush=True)
    if not todo:
        return
    cache = {}
    with sync_playwright() as p:
        ctx, page = stt.open_browser(p)
        try:
            stt.session_login(page)
        except stt.CaptchaRequired:
            print("[captcha] stop"); ctx.close(); sys.exit(stt.CAPTCHA_EXIT)
        t0 = time.time()
        for i, t in enumerate(todo, 1):
            want = {key(n) for n in t.get("players") or []}
            best, why = None, ""
            for m in t["matches"][:3]:
                year, mk = m.split(":")
                if mk[0] != "C":
                    why = f"{m}: not a championship card"; continue
                if m not in cache:
                    stt.goto(page, f"{stt.SS_URL}?t=12&par1={mk[1:]}&par2={year}&par3=0")
                    stt._check_blocked(page)
                    stt.click(page, TAB)
                    bs = []
                    for _ in range(12):
                        bs = blocks(page.inner_text("body"))
                        if bs and all(b["roster"] for b in bs):
                            break
                        page.wait_for_timeout(1000)
                    stt._check_blocked(page)
                    cache[m] = bs
                bs = cache[m]
                if not bs:
                    why = f"{m}: no roster tab"; continue
                tn = key(t["name"])
                sc = []
                for b in bs:
                    got = sum(key(r["name"]) in want for r in b["roster"])
                    sc.append((got, key(b["team"])[:6] == tn[:6], b))
                got, _, b = max(sc, key=lambda x: (x[0], x[1]))
                if got == 0:
                    why = f"{m}: wanted players on none of {[x['team'] for x in bs]}"; continue
                one_level = not re.search(r"mixed|tri-?level|combo", b["league_type"], re.I) or False
                best = {"team_key": t["team_key"], "name": t["name"], "tl_match_id": m,
                        "playoff_team": b["team"], "section": b["section"], "district": b.get("district", ""), "championship": b["championship"],
                        "champ_level": b["champ_level"], "league_type": b["league_type"],
                        "champ_start": b["start"], "facility": b["facility"], "captains": b["captains"],
                        "level_source": "team NTRP from the Player Roster tab (no per-player level there); blank on mixed, tri-level and combo teams",
                        "team_ntrp": lvl(b["ntrp"]),
                        "roster": [{"name": r["name"], "level": "" if one_level is False else lvl(b["ntrp"]), **({"dq": True} if r["dq"] else {})}
                                   for r in b["roster"]],
                        "matched": got, "wanted": len(want)}
                break
            if best:
                out["teams"][t["team_key"]] = best; out["failed"].pop(t["team_key"], None)
            else:
                out["failed"][t["team_key"]] = why
            op.write_text(json.dumps(out, indent=1))
            print(f"  {i}/{len(todo)} {(time.time()-t0)/i:.1f}s/team {t['name']} -> "
                  f"{best and best['playoff_team']} {best and best['league_type']} {best and best['matched']}/{len(want)} {why if not best else ''}", flush=True)
        ctx.close()
    full = sum(1 for x in out["teams"].values() if x["matched"] >= x["wanted"])
    print(f"done: {len(out['teams'])} teams with a roster ({full} with every wanted player), {len(out['failed'])} failed")


if __name__ == "__main__":
    main()
