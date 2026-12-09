import re, urllib.request, hashlib
B = "https://tennismenace.app/"
def get(p):
    r = urllib.request.urlopen(urllib.request.Request(B + p, headers={"Cache-Control": "no-cache", "User-Agent": "probe"}), timeout=60)
    return r.status, r.read().decode("utf-8")
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()[:10]
_, js = get("assets/site.js"); _, css = get("assets/site.css")
print("live site.js", md5(js), "css", md5(css))
print("NorCal in site.js", "AREA_SEC = { SF: 'Northern California' }" in js)
for p in ["sitedata/sf/index.js", "sf_directory.html", "sitedata/sf/2026-spring.js", "sitedata/sf/people.js"]:
    try:
        s, b = get(p); print(p, s, len(b))
    except Exception as e: print(p, "ERR", e)
_, ix = get("index.html"); print("index TM_STATES", re.findall(r"TM_STATES=[^;<]*", ix)[:1])
try:
    _, sx = get("sitedata/sf/index.js"); m = re.search(r'"winter-40-m-3.0":\{[^}]*"win":\[[^\]]*\]', sx); print("SF 40+ M 3.0 win", m.group(0)[-90:] if m else None)
except Exception as e: print("sf idx", e)
try:
    s, b = get("players/sf/"); print("players/sf dir", s)
except Exception as e: print("players/sf", e)
