# -*- coding: utf-8 -*-
"""momentum.py — عيلة الأنماط الجديدة (قوة + مدى واسع + إغلاق عند القمة).
بتتسجل في السجل بس — ممنوع تدخل الكارت لحد ٣٠ إشارة متتبعة.

    python3 momentum.py            # يكتشف إشارات آخر إغلاق ويحدّث النتائج
    python3 momentum.py --report   # ملخص التتبع
"""
import json, os, sys, csv, math, statistics as st, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
P = json.load(open(os.path.join(BASE, 'prices6.json')))
LOG = os.path.join(BASE, 'momentum_log.csv')
IDX = json.load(open(os.path.join(BASE, 'egx30_daily.json')))
idx = {r['CDAY'][:10]: r['INDEX_VALUE'] for r in IDX}
idates = sorted(idx); ipos = {d: i for i, d in enumerate(idates)}
COST = 0.3
FIELDS = ['sig_date', 'ticker', 'pattern', 'entry', 'stop', 'target', 'volr', 'rsi', 'rng', 'clv',
          'r3', 'edge3', 'r10', 'edge10', 'result3', 'result10', 'detected']
SEED_FROM = '2026-12-15'

def ix_ret(d, n):
    i = ipos.get(d)
    if i is None or i+n >= len(idates): return None
    return (idx[idates[i+n]]/idx[idates[i]]-1)*100

def bars(t):
    b = P.get(t) or {}
    return b.get('bars') if isinstance(b, dict) else b
def g(x, k, i): return x.get(k) if isinstance(x, dict) else x[i]

def rsi(cl, n=14):
    if len(cl) < n+1: return None
    gs = ls = 0.0
    for i in range(1, n+1):
        d = cl[i]-cl[i-1]; gs += max(d, 0); ls += max(-d, 0)
    ag, al = gs/n, ls/n
    for i in range(n+1, len(cl)):
        d = cl[i]-cl[i-1]; ag = (ag*(n-1)+max(d, 0))/n; al = (al*(n-1)+max(-d, 0))/n
    return 100 - 100/(1+ag/al) if al else 100.0

PATS = {
    'قوة+مدى واسع+إغلاق القمة': lambda r: (r['rsi'] or 0) > 70 and r['rng'] > 5 and r['clv'] >= 0.8,
    'قريب ٥٢أ+فوليوم>٢×+إغلاق القمة': lambda r: r['dist52'] > -5 and r['volr'] > 2 and r['clv'] >= 0.8,
    'صاعد ٢٠+فوليوم>٢×+إغلاق القمة': lambda r: r['ret20'] > 10 and r['volr'] > 2 and r['clv'] >= 0.8,
}

def features(t):
    b = bars(t)
    if not b or len(b) < 60: return None
    cl = [g(x, 'c', 4) for x in b]; hi = [g(x, 'h', 2) for x in b]
    lo = [g(x, 'l', 3) for x in b]; vol = [g(x, 'v', 5) or 0 for x in b]
    i = len(b)-1; c = cl[i]
    if not c: return None
    av20 = sum(vol[i-19:i+1])/20
    h52 = max(hi[max(0, i-251):i+1])
    return dict(t=t, d=g(b[i], 'd', 0), i=i, c=c, low=lo[i],
                rsi=rsi(cl[max(0, i-59):i+1]), ret20=(c/cl[i-20]-1)*100 if cl[i-20] else 0,
                volr=(vol[i]/av20 if av20 else 0), rng=((hi[i]-lo[i])/c*100 if hi[i] > lo[i] else 0),
                clv=((c-lo[i])/(hi[i]-lo[i]) if hi[i] > lo[i] else 0.5), dist52=(c/h52-1)*100,
                n_bars=len(b))

def load():
    if not os.path.exists(LOG): return []
    with open(LOG) as f: return list(csv.DictReader(f))

def save(rows):
    with open(LOG, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader()
        for r in rows: w.writerow({k: r.get(k, '') for k in FIELDS})

def update_results(rows):
    for r in rows:
        b = bars(r['ticker'])
        if not b: continue
        dt = [g(x, 'd', 0) for x in b]
        if r['sig_date'] not in dt: continue
        i = dt.index(r['sig_date']); c0 = float(r['entry'])
        for n, kk in ((3, 'r3'), (10, 'r10')):
            if i+n < len(b):
                c1 = g(b[i+n], 'c', 4)
                if c1:
                    rr = (c1/c0-1)*100
                    r[kk] = round(rr, 2)
                    ixr = ix_ret(r['sig_date'], n)
                    r['edge'+kk[1:]] = round(rr-ixr, 2) if ixr is not None else ''
                    stop = float(r['stop']); tgt = float(r['target'])
                    # نتيجة الصفقة بوقف/هدف على مدى n جلسات
                    res = 'open'
                    for j in range(i+1, min(i+n+1, len(b))):
                        lw = g(b[j], 'l', 3); hg = g(b[j], 'h', 2)
                        if lw is not None and lw <= stop: res = 'وقف'; break
                        if hg is not None and hg >= tgt: res = 'هدف'; break
                    if res == 'open' and i+n < len(b): res = 'انتهت المدة'
                    r['result'+str(n)] = res
    return rows

def scan_bar(t, b, i):
    cl=[g(x,'c',4) for x in b]; hi=[g(x,'h',2) for x in b]
    lo=[g(x,'l',3) for x in b]; vol=[g(x,'v',5) or 0 for x in b]
    c = cl[i]
    if not c: return None
    av20 = sum(vol[i-19:i+1])/20; h52 = max(hi[max(0, i-251):i+1])
    return dict(t=t, d=g(b[i],'d',0), c=c, low=lo[i], rsi=rsi(cl[max(0,i-59):i+1]),
                ret20=(c/cl[i-20]-1)*100 if cl[i-20] else 0, volr=(vol[i]/av20 if av20 else 0),
                rng=((hi[i]-lo[i])/c*100 if hi[i] > lo[i] else 0),
                clv=((c-lo[i])/(hi[i]-lo[i]) if hi[i] > lo[i] else 0.5), dist52=(c/h52-1)*100)


def seed(rows):
    """يحسب إشارات من SEED_FROM لحد آخر شمعة (backfill) مرة واحدة."""
    seen = {(r['sig_date'], r['ticker'], r['pattern']) for r in rows}
    added = 0
    for t in P:
        b = bars(t)
        if not b or len(b) < 60: continue
        for i in range(len(b)-1, 40, -1):
            d = g(b[i], 'd', 0)
            if d < SEED_FROM: break
            f = scan_bar(t, b, i)
            if not f: continue
            for name, fn in PATS.items():
                if fn(f) and (d, t, name) not in seen:
                    stop = f['low']*0.995; risk = f['c']-stop
                    rows.append(dict(sig_date=d, ticker=t, pattern=name, entry=round(f['c'],3),
                                     stop=round(stop,3), target=round(f['c']+2*risk,3),
                                     volr=round(f['volr'],2), rsi=round(f['rsi'] or 0,1),
                                     rng=round(f['rng'],1), clv=round(f['clv'],2),
                                     r3='', edge3='', r10='', edge10='', result3='', result10='',
                                     detected='backfill'))
                    seen.add((d, t, name)); added += 1
    return rows, added


def main():
    rows = load()
    if not rows:
        rows, added = seed(rows)
        print('تأسيس السجل من %s: %d إشارة' % (SEED_FROM, added))
    seen = {(r['sig_date'], r['ticker'], r['pattern']) for r in rows}
    new = []
    for t in P:
        f = features(t)
        if not f: continue
        for name, fn in PATS.items():
            if fn(f) and (f['d'], t, name) not in seen:
                stop = f['low']*0.995
                risk = f['c']-stop
                new.append(dict(sig_date=f['d'], ticker=t, pattern=name, entry=round(f['c'], 3),
                                stop=round(stop, 3), target=round(f['c']+2*risk, 3),
                                volr=round(f['volr'], 2), rsi=round(f['rsi'] or 0, 1),
                                rng=round(f['rng'], 1), clv=round(f['clv'], 2),
                                r3='', edge3='', r10='', edge10='', result3='', result10=''))
    rows += new
    rows = update_results(rows)
    save(rows)
    print('إشارات جديدة: %d · إجمالي السجل: %d' % (len(new), len(rows)))
    for n in new: print('  %s %-6s %-28s دخول %.3f · وقف %.3f · هدف %.3f' % (
        n['sig_date'], n['ticker'], n['pattern'], n['entry'], n['stop'], n['target']))
    done3 = [r for r in rows if r.get('r3') not in ('', None)]
    print('مقاسة على ٣ جلسات: %d من ٣٠ المطلوبة' % len(done3))
    if '--report' in sys.argv and done3:
        def stat(xs):
            xs = [x for x in xs if x not in ('', None)]
            xs = [float(x) for x in xs]
            if len(xs) < 2: return len(xs), 0.0, 0.0
            m = sum(xs)/len(xs); sd = st.stdev(xs)
            return len(xs), m, (m/(sd/math.sqrt(len(xs))) if sd else 0)
        n, m3, t3 = stat([r['r3'] for r in done3])
        _, e3, te = stat([r['edge3'] for r in done3])
        _, m10, _ = stat([r['r10'] for r in done3])
        _, e10, _ = stat([r['edge10'] for r in done3])
        hit = sum(1 for r in done3 if float(r['r3']) > 0)/n*100
        print('\nالتقرير: n=%d · احتمال ٣ جلسات %.1f%% · صافي ٣ %+.2f · أفضلية %+.2f (t %.2f) · صافي ١٠ %+.2f · أفضلية ١٠ %+.2f' % (
            n, hit, m3-COST, e3, te, m10-COST, e10))
        from collections import Counter
        print('نتائج ٣ جلسات: %s' % Counter(r['result3'] for r in done3).most_common())

if __name__ == '__main__':
    main()
