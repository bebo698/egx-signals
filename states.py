# -*- coding: utf-8 -*-
import json, statistics
import patterns as PT
import os
P = json.load(open(os.environ.get('PRICES','/tmp/prices2.json')))
from names import NAME
src = open('filters.py').read()
code = src[src.index('MIN_TURNOVER'):src.index("d = json.load(open('report3.json'))")]
ns = {'P': P, 'NAME': NAME}; exec(code, ns)
metrics, check, notes = ns['metrics'], ns['check'], ns['notes']
R = 2.0

import os as _os
EXCL = set(json.load(open('exclude.json')).get('daily', [])) if _os.path.exists('exclude.json') else set()
rows = []
for t in P:
    if t in EXCL: continue
    if len(P[t]) < int(__import__('os').environ.get('MINBARS','60')): continue
    X = PT.prep(P[t]); i = len(P[t]) - 1
    m = metrics(t)
    sig = None; pname = None
    for name, fn in PT.PATTERNS:
        try: s = fn(X, i)
        except Exception: s = None
        if s: sig, pname = s, name; break
    fails = check(m, pname) if m else ['مفيش بيانات كفاية']
    warns = notes(m) if m else []
    close = X['c'][i]
    st = dict(t=t, name=NAME.get(t, t), px=close, chg=round((close/X['c'][i-1]-1)*100, 2))
    if sig:
        entry = close
        stop = close*0.95   # v9.7: وقف ثابت ٥٪ (قرار المستخدم) — مش قاع ٥ جلسات
        tgt = entry + R*(entry-stop)
        st.update(state='دخول' if not fails else 'ممنوع', pattern=pname, entry=round(entry,3),
                  stop=round(stop,3), target=round(tgt,3), risk=round((entry-stop)/entry*100,1), reasons=fails, warn=warns)
    elif fails:
        st.update(state='ممنوع', pattern='—', reasons=fails, warn=warns)
    else:
        near = []
        m20 = X['m20'][i]
        if m20 and abs(close/m20-1) <= 0.05: near.append(('ارتداد لمتوسط 20', round(abs(close/m20-1)*100,1)))
        if i > 252:
            hi52 = max(X['c'][i-252:i])
            if hi52 and 0 <= (hi52/close-1) <= 0.04: near.append(('اختراق قمة 52 أسبوع', round((hi52/close-1)*100,1)))
        if i > 30:
            prior = max(X['h'][i-30:i-10])
            if prior and 0 <= (prior/close-1) <= 0.04: near.append(('اختراق ثم إعادة اختبار', round((prior/close-1)*100,1)))
        if near:
            near.sort(key=lambda x: x[1])
            st.update(state='مراقبة', pattern=near[0][0], distance=near[0][1], reasons=[], warn=warns)
        else:
            st.update(state='لا نمط', pattern='—', reasons=[], warn=warns)
    rows.append(st)

order = {'دخول':0, 'مراقبة':1, 'لا نمط':2, 'ممنوع':3, 'بيانات غير صالحة':4}
rows.sort(key=lambda r: (order[r['state']], -(r.get('risk') or 0)))
json.dump(rows, open('states_today.json','w'), ensure_ascii=False, indent=1)
from collections import Counter
print(Counter(r['state'] for r in rows))
print()
for r in rows[:16]:
    print(r['state'], r['t'], r['name'][:26], r['px'], r['chg'], '|', r['pattern'], '|',
          r.get('entry'), r.get('stop'), r.get('target'), '|', (r['reasons'][:1] or [''])[0][:38])
