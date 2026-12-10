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
    _, t = get("players/norcal/elaine-smith.html"); i = t.find('"tt":['); import json as _j; TT=_j.loads(t[i+5:t.find(']]', i)+2]); print("elaine tt:", [x for x in TT if 'nationals' in x[3] or 'goldman-tc-18aw4.5b' in x[3]])
    print("elaine nat rows:", re.findall(r'"l":"Nationals"[^{}]*?"u":\[[^]]*\]', t)[:2], len(re.findall(r'"l":"Nationals"', t)))
except Exception as e: print("elaine", e)
print("site.js folStName (271)", "folStName" in get("assets/site.js")[1])
try:
    _, t = get("sitedata/sf/2026-spring.js"); j = _j.loads(t[t.index("(")+1:t.rindex(")")])
    for st in ("districts", "sectionals", "nationals"):
        C = j["champs"].get("spring-18-w-4.5-" + st)
        print("goldman", st, None if not C else [k for k, r in enumerate(C["teams"]) if r.get("t") == "spring-18-w-4.5-goldman-tc-18aw4.5b"], None if not C else [r.get("n") for r in C["teams"] if r.get("n") in ("Houston", "Abilene", "Wild Dallas")])
except Exception as e: print("goldman", e)
# Thu Dec 10 06:31:49 UTC 2026
