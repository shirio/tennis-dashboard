import re, json, urllib.request
B = "https://tennismenace.app/"
def get(p):
    r = urllib.request.urlopen(urllib.request.Request(B + p, headers={"Cache-Control": "no-cache", "User-Agent": "probe"}), timeout=60)
    return r.read().decode("utf-8")
def season(p):
    t = get(p); return json.loads(t[t.index("(")+1:t.rindex(")")])
try:
    j = season("sitedata/sf/2026-spring.js")
    print("283 areas 18-w-4.5:", j["leagues"]["spring-18-w-4.5"]["champs"].get("areas"))
except Exception as e: print("283", e)
try:
    t = get("sitedata/ut/2026-spring.js") if False else None
    ix = get("sitedata/ut/index.js")
    print("ut index len", len(ix))
    j = season("sitedata/ut/2026-spring.js"); caps = sum(1 for x in j["teams"].values() if x.get("cap") or x.get("c")); print("285 UT spring teams", len(j["teams"]), "with captain field", caps, list(next(iter(j["teams"].values())).keys()))
except Exception as e: print("285 ut", e)
try:
    t = get("sitedata/sf/dir-1.js") if False else get("sf_directory.html"); print("285 SF WTN rows", len(re.findall(r'\],null,\[\d', t)), "first", re.search(r'\["Aaron Crawford"[^\]]*\][^\]]*\][^\]]*\]', t).group(0)[:160])
except Exception as e: print("sfwtn", e)
# Thu Dec 10 22:10 UTC 2026
