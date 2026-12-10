import re, urllib.request, hashlib
B = "https://tennismenace.app/"
def get(p):
    r = urllib.request.urlopen(urllib.request.Request(B + p, headers={"Cache-Control": "no-cache", "User-Agent": "probe"}), timeout=60)
    return r.status, r.read().decode("utf-8")
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()[:10]
for a, want in [("site.js", "0dafb40b55"), ("site.css", "8e1e187617"), ("pview.js", "af83ec29f8"), ("schedule.js", "452668a6dc")]:
    try:
        _, b = get("assets/" + a); print(a, md5(b), "main" if md5(b) == want else "DIFF (main %s)" % want)
    except Exception as e: print(a, "ERR", e)
for p in ["explorer.html?st=nv", "explorer.html", "sitedata/nv/xp-2026.js", "sitedata/sf/people.js", "sitedata/id/schedule.js", "schedule.html"]:
    try:
        s, b = get(p); print(p, s, len(b))
    except Exception as e: print(p, "ERR", e)
_, ix = get("index.html"); print("index site.js tag", re.findall(r"site\.js\?v=\w+", ix)[:1], "css", re.findall(r"site\.css\?v=\w+", ix)[:1])
try:
    _, t = get("players/norcal/tim-bavaro.html"); print("tim sub:", re.search(r'class="sub">([^<]*)', t).group(1), "| usta:", re.search(r'<span class="l">USTA</span><span class="v">([^<]*)', t).group(1))
except Exception as e: print("tim", e)
try:
    _, t = get("players/socal/aaron-robles.html"); print("aaron sub:", re.search(r'class="sub">([^<]*)', t).group(1))
except Exception as e: print("aaron", e)
print("pview teamsort (261)", "sameLg" in get("assets/pview.js")[1] or "same league" in get("assets/pview.js")[1])
try:
    _, t = get("players/norcal/elaine-smith.html"); print("elaine u:", sorted(set(re.findall(r'"u":\[[^]]*\]', t))), "pid", re.findall(r'"pid":"[^"]*"', t)[:1])
except Exception as e: print("elaine", e)
print("site.js folStName (271)", "folStName" in get("assets/site.js")[1])
try:
    _, t = get("sitedata/sf/2026-spring.js"); print("sf spring has C3189432", "C3189432" in t)
except Exception as e: print("sf spring", e)
# Thu Dec 10 00:27:44 2026
