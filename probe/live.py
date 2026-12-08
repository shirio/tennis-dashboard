import re, urllib.request, hashlib
B = "https://tennismenace.app/"
def get(p):
    r = urllib.request.urlopen(urllib.request.Request(B + p, headers={"Cache-Control": "no-cache", "User-Agent": "probe"}), timeout=60)
    return r.read().decode("utf-8")
md5 = lambda s: hashlib.md5(s.encode()).hexdigest()[:10]
js, css, pv = get("assets/site.js"), get("assets/site.css"), get("assets/pview.js")
print("main 120b9249 expects site.js a7c66ea3de css 69c90e9151 pview 3e8116d67c schedule c21b818f00")
print("live site.js", md5(js), "css", md5(css), "pview", md5(pv), "schedule", md5(get("assets/schedule.js")))
sh = get("schedule.html"); print("schedule.html tags", re.findall(r"(?:site|schedule)\.(?:js|css)\?v=[0-9a-f]*", sh))
d = get("nv_directory.html")
checks = {
  "221/222 wrapped title rule": ".gl.wr { white-space: normal; box-sizing: border-box; padding: 0 6px; }" in d,
  "222 caret centered": "svg.caret { margin-left: -2px; margin-right: -2px; }" in d,
  "222 caret reset": "svg.style.left = '';" in d,
  "223 .dpill trigger": ".colbtn, .dpill')" in js,
  "224 me line always": "always shows, rating and change only when known" in pv,
  "210 W–L + All time picker": "aria-controls=\"rmenu\"" in d,
  "226 combo shade (site.js)": "if (x > 5) x = x / 2;" in js,
  "226 combo shade (pview)": "lvIx(x > 5 ? x / 2 : x)" in pv,
  "225 site menu on phones": "Gender and Rating too: the phone's own picker" in d and "menu dmenu dsp'" in d,
}
for k, v in checks.items(): print(k, v)
for p in ["index.html", "nv_directory.html", "leagues.html"]:
    print(p, "tags", re.findall(r"site\.(?:js|css)\?v=[0-9a-f]*", get(p)))
