# -*- coding: utf-8 -*-
import json, math, statistics
src = open('flowtest.py').read()
code = src[src.index('def ema('):src.index('\nFEATS =')]
ns = {'json': json, 'math': math, 'statistics': statistics}
exec(code, ns)
inds = ns['inds']

import os
P = json.load(open(os.environ.get('PRICES','/tmp/prices2.json')))
W = json.load(open('score_now.json'))['weights']
PV = json.load(open(os.environ.get('PATTERNS','patterns_v3.json')))
S = json.load(open(os.environ.get('STATES','states_today.json')))

def pct_rank(vals, v):
    return sum(1 for x in vals if x <= v)/float(len(vals))

out = []
for r in S:
    if r['state'] not in ('دخول', 'مراقبة'): continue
    t = r['t']
    if t not in P or len(P[t]) < int(__import__('os').environ.get('MINBARS','60')): continue
    rows = P[t]
    hist = []
    for k in range(250):
        cut = len(rows)-k
        if cut < 70: break
        f = inds(rows[:cut])
        if f: hist.append(f)
    today = hist[0]
    comps = {}
    for key, w in W.items():
        vals = [h[key] for h in hist if h.get(key) is not None]
        v = today.get(key)
        if v is None or len(vals) < 30: continue
        comps[key] = dict(pct=pct_rank(vals, v), w=w)
    wsum = sum(c['w'] for c in comps.values()) or 1
    Pw = sum(c['pct']*c['w']/wsum for c in comps.values())
    pat = r['pattern']
    base = PV.get(pat, {}).get('hit')
    score = (base + 12.0*(Pw-0.5)) if base is not None else None
    d = dict(r)
    d.update(base=base, pct=round(Pw*100,1), score=round(score,1) if score is not None else None,
             n_pattern=PV.get(pat, {}).get('n'))
    out.append(d)

out.sort(key=lambda x: -(x['score'] if x['score'] is not None else -99))
json.dump(out, open('score_v3.json','w'), ensure_ascii=False, indent=1)
hdr = ('code','name','state','score','base','idx','entry','stop','target','risk')
print('%-6s %-26s %-8s %6s %6s %7s %7s %7s %6s %6s' % hdr)
for x in out:
    print('%-6s %-26s %-8s %6s %6s %7s %7s %7s %6s %6s' % (
        x['t'], x['name'][:26], x['state'], x['score'], x['base'], x['pct'],
        x.get('entry','—'), x.get('stop','—'), x.get('target','—'), x.get('risk','—')))
