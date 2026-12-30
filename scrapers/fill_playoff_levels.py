"""Fill each playoff roster player's level from the local league team the playoff team came from (same team,
new name), using the 2026 crawl files. Fallback: the player's own 2026 league roster level in the same section."""
from __future__ import annotations
import json, re, sys, collections
from pathlib import Path
crawl_dir, path = Path(sys.argv[1]), Path(sys.argv[2])

def k(n): return re.sub(r"[^a-z]", "", n.lower())
def lvl(v):
    v = (v or "").strip()
    return f"{v}.0" if re.fullmatch(r"\d", v) else v

teams = []
for f in sorted(crawl_dir.glob("*.json")):
    for tk, t in json.loads(f.read_text())["teams"].items():
        if t.get("kind") == "league" and t.get("roster"):
            teams.append((tk, t, {k(r["name"]): lvl(r.get("ntrp")) for r in t["roster"]}))
by_name = collections.defaultdict(set)
for tk, t, ros in teams:
    for n, l in ros.items():
        if l: by_name[(t.get("section"), n)].add(l)

d = json.loads(path.read_text())
stats = collections.Counter()
for pk, p in d["teams"].items():
    names = [k(r["name"]) for r in p["roster"]]
    best = max(teams, key=lambda x: sum(n in x[2] for n in names))
    hit = sum(n in best[2] for n in names)
    ok = hit >= 0.6 * len(names)
    p["local_team"] = best[0] if ok else ""
    p["local_matched"] = f"{hit}/{len(names)}"
    stats["local found" if ok else "no local team"] += 1
    for r in p["roster"]:
        n = k(r["name"])
        r.pop("level_from", None)
        if ok and best[2].get(n):
            r["level"], r["level_from"] = best[2][n], "local team roster"
        elif len(by_name.get((p["section"] or best[1].get("section"), n), ())) == 1:
            r["level"], r["level_from"] = next(iter(by_name[(p["section"] or best[1].get("section"), n)])), "own 2026 league roster"
        else:
            r["level"] = r.get("level") if not re.search(r"mixed|tri-?level|combo", p["league_type"], re.I) else ""
            r["level_from"] = "team NTRP" if r["level"] else "not found"
        stats[r["level_from"]] += 1
p0 = next(iter(d["teams"].values()))
d.setdefault("_note", "")
d["_note"] = "level: the player's level on the local league team's roster (a playoff team is its local team under a new name); level_from says where each came from"
for p in d["teams"].values():
    p["level_source"] = "local league team roster (2026 crawl)"
path.write_text(json.dumps(d, indent=1))
print(dict(stats))
for pk, p in d["teams"].items():
    miss = [r["name"] for r in p["roster"] if r["level_from"] != "local team roster"]
    if miss or not p["local_team"]: print(p["name"], "->", p["local_team"], p["local_matched"], miss[:6])
