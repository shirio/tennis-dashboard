import re, json, urllib.request
B = "https://tennismenace.app/"
def get(p):
    r = urllib.request.urlopen(urllib.request.Request(B + p, headers={"Cache-Control": "no-cache", "User-Agent": "probe"}), timeout=60)
    return r.read().decode("utf-8")
for n in ["elaine-chong","elaine-ikeda","elaine-madson","elaine-smith","elaine-yang","noreen-connor"]:
    try:
        d = json.loads(re.search(r'id="pd">(.*?)</script>', get("players/norcal/%s.html" % n), re.S).group(1))
        po = [r for r in d.get("R", []) if r.get("l") in ("Districts","Sectionals","Nationals")]
        print(n, "keys", sorted(d.keys())[:12], "rows", len(d.get("R", [])), "playoff", len(po), "own unlinked", sum(r.get("mh",-1)<0 for r in po), "opp unlinked", sum(r.get("oh",-1)<0 for r in po))
    except Exception as e: print(n, e)
pv = get("assets/pview.js"); print("pview fallback live:", "SO.indexOf(x.season)" in pv)
def season(p):
    t = get(p); return json.loads(t[t.index("(")+1:t.rindex(")")])
try:
    import datetime
    for se in ["2026-fall","2026-winter"]:
        j = season("sitedata/nv/%s.js" % se); m = j["matches"]
        ds = sorted({x["d"] for x in m.values()}, key=lambda d: datetime.datetime.strptime(d, "%m/%d/%Y"))
        print("nv", se, "matches", len(m), "last dates", ds[-4:], "on 12/10:", sum(x["d"]=="12/10/2026" for x in m.values()))
except Exception as e: print("nv", e)
# Thu Dec 10 23:50 UTC 2026
