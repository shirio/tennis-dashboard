import json, re, sys
G = json.load(open(sys.argv[2] if len(sys.argv) > 2 else 'usgeo.json'))
def rnd(d, k=0):
    # round coordinates and drop consecutive duplicate points
    out=[]; prev=None
    for cmd, x, y in re.findall(r'([MLZ]?)\s*(-?[\d.]+),(-?[\d.]+)', d):
        p=(round(float(x),k), round(float(y),k))
        if p==prev and not cmd=='M': continue
        fx=lambda v: str(int(v)) if k==0 else f"{v:.{k}f}".rstrip('0').rstrip('.')
        out.append((cmd or 'L')+fx(p[0])+','+fx(p[1])); prev=p
    s=''.join(out)
    return s
def simp(d,k=0):
    # keep subpaths: split on M
    parts=re.split(r'(?=M)', d.replace('Z','Z '))
    res=[]
    for part in parts:
        if not part.strip(): continue
        z='Z' in part
        r=rnd(part.replace('Z',''),k)
        if r.count('L')>=2: res.append(r+('Z' if z else ''))
    return ''.join(res)
U=G['us']
def avg(*pts): return [sum(p[0] for p in pts)/len(pts), sum(p[1] for p in pts)/len(pts)]
lab={k:v['c'] for k,v in G['sec'].items()}
lab['Pacific Northwest']=avg(U['WA']['c'],U['OR']['c'])
lab['Northern California']=[U['CA']['c'][0]-14,U['CA']['c'][1]-28]; lab['Southern California']=[U['CA']['c'][0]+22,U['CA']['c'][1]+40]
lab['Hawaii Pacific']=[U['HI']['c'][0]+10,U['HI']['c'][1]+22]
lab['Intermountain'][1]+=4; lab['Southern'][0]+=6
M={'sec':{s:{'d':simp(v['d']),'c':[round(x) for x in lab[s]]} for s,v in G['sec'].items()},
   'ca':[[round(a) for a in p] for p in G['caLine']],
   'im':{s:{'d':simp(v['d'],1),'c':[round(x) for x in v['c']]} for s,v in G['im'].items()},
   'east':{'New England':[790,70],'Eastern':[790,118],'Middle States':[790,160],'Mid-Atlantic':[790,204]}}
js='/* USTA section and Intermountain state outlines for the Section / State pickers (from us-atlas; Shirin, 2026-11-27 board MapPickers) */\nwindow.TM_MAPS='+json.dumps(M,separators=(',',':'))+';\n'
open(sys.argv[1],'w').write(js); print(len(js))
