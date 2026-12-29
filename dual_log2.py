# -*- coding: utf-8 -*-
"""dual_log2.py — يضيف إشارات جلسة معيّنة للسجل المزدوج مع عمودي التأكيد.
env: STATES SCORE V5 V6 DATE PRICES"""
import json, os, csv
CSV = 'predictions_dual.csv'
DATE = os.environ.get('DATE', '2026-12-28')
STATES = os.environ.get('STATES', 'states_28.json')
SCORE  = os.environ.get('SCORE',  'score_28.json')
V5F    = os.environ.get('V5', 'score_v5_28.json')
V6F    = os.environ.get('V6', 'v6_28.json')
PRICES = os.environ.get('PRICES', 'prices4.json')
BUF = 0.005
HDR = ['date','ticker','name','state','pattern','v3','v5','v6','entry','conf','entry_cf',
       'stop','target','target_cf','result_10d','ret_pct','result_cf','ret_cf','notes',
       'atr14','atr_stop_15','atr_stop_20','risk_atr15_pct','risk_atr20_pct']

def tick(x):
    return round(x, 2) if x >= 10 else round(x, 3)

S = json.load(open(STATES)); SC = {r['t']: r for r in json.load(open(SCORE))}
V5 = {r['t']: r for r in json.load(open(V5F))}
V6 = json.load(open(V6F)); P = json.load(open(PRICES))
ATR = {}
if os.path.exists('atr_levels.json'):
    ATR = {r['t']: r for r in json.load(open('atr_levels.json'))}

old = list(csv.DictReader(open(CSV, encoding='utf-8'))) if os.path.exists(CSV) else []
have = {(r['date'], r['ticker']) for r in old}
rows = []
for r in S:
    if r['state'] != 'دخول': continue
    t = r['t']
    if (DATE, t) in have: continue
    b = P.get(t)
    if not b: continue
    conf = tick(b[-1][2]); entry_cf = tick(conf * (1 + BUF)); stop = r['stop']
    if entry_cf <= stop: continue
    a = ATR.get(t, {})
    rows.append(dict(date=DATE, ticker=t, name=r['name'], state=r['state'], pattern=r['pattern'],
                     v3=SC.get(t, {}).get('score'), v5=V5.get(t, {}).get('v5'),
                     v6=(V6.get(t) or [None])[0],
                     entry=r.get('entry'), conf=conf, entry_cf=entry_cf, stop=stop,
                     target=r.get('target'), target_cf=tick(entry_cf + 2 * (entry_cf - stop)),
                     atr14=a.get('atr14'), atr_stop_15=a.get('atr_stop_15'),
                     atr_stop_20=a.get('atr_stop_20'),
                     risk_atr15_pct=a.get('risk_atr15_pct'), risk_atr20_pct=a.get('risk_atr20_pct')))

fields = HDR + [k for k in old[0].keys() if k not in HDR] if old else HDR
allrows = old + rows
with open(CSV, 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
    w.writeheader()
    for r in allrows: w.writerow(r)
print('أضفت %d صف · السجل بقى %d' % (len(rows), len(allrows)))
for r in rows:
    print('%-6s دخول %s · تأكيد %s · دخول مؤكد %s · وقف %s · هدف %s/%s · v3 %s v5 %s v6 %s' % (
        r['ticker'], r['entry'], r['conf'], r['entry_cf'], r['stop'], r['target'], r['target_cf'],
        r['v3'], r['v5'], r['v6']))
