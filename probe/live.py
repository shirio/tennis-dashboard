import json, re, urllib.request, hashlib
B = "https://tennismenace.app/"
def get(p):
    r = urllib.request.urlopen(urllib.request.Request(B + p, headers={"Cache-Control": "no-cache", "User-Agent": "probe"}), timeout=60)
    return r.read().decode("utf-8")
s = get("sitedata/nv/2024-spring.js")
D = json.loads(s[s.index("{"):s.rindex("}") + 1])
C = D["champs"]["spring-18-w-3.5-nationals"]
print("217 nationals teams[3]:", C["teams"][3])
for x in C["mids"][-4:]:
    m = D["matches"][x]; print("217", x, m.get("x"), m.get("hk"), m.get("ak"), m.get("r"), m.get("rd"))
print("217 far:", D["teams"]["spring-18-w-3.5-nevada-v.-witherspoon"].get("far"))
print("217 districts row0:", D["champs"]["spring-18-w-3.5-districts"]["teams"][0])
bad = sum(1 for cid, C2 in D["champs"].items() for x in C2["mids"] if D["matches"].get(x, {}).get("x") not in (None, cid))
print("217 misfiled in 2024-spring:", bad)
js = get("assets/site.js"); css = get("assets/site.css")
print("site.js md5", hashlib.md5(js.encode()).hexdigest()[:10], "css md5", hashlib.md5(css.encode()).hexdigest()[:10])
for k in ["function clubName", "tl-sub", "function lineOrder", "L.div === 'X' && L.tag === '18+'", "tie = !m.r[2]", "lab tnum\"> ' + wl"]:
    print("site.js has", repr(k), k in js)
for k in [".ro .chipsrow { flex-wrap: nowrap; }", ".ro { --namecap: 112px; }", ".mt-title .tl-sub"]:
    print("site.css has", repr(k), k in css)
idx = get("index.html")
print("index tags", re.findall(r"site\.(?:js|css)\?v=[0-9a-f]+", idx))
