"""Mid-Atlantic flight pages didn't yield section/district/flight in header_row, so league teams were
saved as '|LEAGUE||NAME'. Rebuild each team's id and section/district/flight from its own matches
(match headers carry them) or, failing that, from the league list. Usage: fix_midatl_ids.py STORE LEAGUES OUT"""
import json, sys
from collections import Counter
src, leagues, out = sys.argv[1:4]
d = json.load(open(src)); L = json.load(open(leagues))
lg_up = {k.upper(): v for k, v in L.items()}
remap = {}; nomatch = 0
for tid, t in d["teams"].items():
    if not tid.startswith("|"): continue
    name_up = tid.split("|")[-1]
    cands = Counter()
    for mid in t.get("match_ids", []):
        m = d["matches"].get("L" + mid) or d["matches"].get(mid)
        if not m: continue
        for x in m.get("teams", []):
            if x.split("|")[-1] == name_up and x.split("|")[1] == tid.split("|")[1]:
                cands[(x, m.get("section"), m.get("district"), m.get("flight"))] += 1
    if cands:
        (new, sec, dist, fl), _ = cands.most_common(1)[0]
        t.update(section=sec, district=dist, flight=fl)
    else:
        nomatch += 1
        info = lg_up.get(tid.split("|")[1], {})
        dist = info.get("district", ""); area = info.get("area") or dist
        t.update(section="USTA/MID ATLANTIC", district=dist if area == dist else f"{dist} - {area}")
        new = f"{dist}||{tid.split('|',1)[1]}".replace("|||", "||", 0)
        new = dist + tid  # DISTRICT|LEAGUE||NAME (flight unknown)
    remap[tid] = new
R = lambda x: remap.get(x, x)
d["teams"] = {R(k): v for k, v in d["teams"].items()}
for p in d.get("players", {}).values():
    p["team_ids"] = [R(x) for x in p.get("team_ids", [])]
for c in d.get("champ_flights", {}).values():
    if "from_team" in c: c["from_team"] = R(c["from_team"])
pr = d.get("_progress", {})
if "teams_done" in pr: pr["teams_done"] = [R(x) for x in pr["teams_done"]]
json.dump(d, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
print(f"remapped {len(remap)} team ids ({nomatch} from the league list, no matches)")
