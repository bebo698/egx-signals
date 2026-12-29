# -*- coding: utf-8 -*-
import json
P = json.load(open('/tmp/prices2.json'))
from names import NAME

MIN_TURNOVER = 5_000_000   # EGP/day, 20-session average
MAX_MA20_DIST = 8.0        # % above MA20
MAX_RSI = 70.0
MAX_RET5 = 10.0            # % over 5 sessions
MIN_FLOW = 1.0             # up-day volume / down-day volume, 10 sessions
MIN_CLOSE_POS = 0.50       # today's close position inside the day's range
MIN_VOLR_TODAY = 0.50     # فلتر تنفيذ: تداول اليوم مش أقل من نص متوسط ٢٠ جلسة

def ma(xs, n): return sum(xs[-n:])/n if len(xs) >= n else None

def rsi(cl, n=14):
    if len(cl) < n+1: return None
    g = l = 0.0
    for i in range(1, n+1):
        d = cl[i]-cl[i-1]; g += max(d, 0); l += max(-d, 0)
    ag, al = g/n, l/n
    for i in range(n+1, len(cl)):
        d = cl[i]-cl[i-1]; ag = (ag*(n-1)+max(d, 0))/n; al = (al*(n-1)+max(-d, 0))/n
    return 100 - 100/(1+ag/al) if al else 100.0

def metrics(t):
    rows = P[t]; cl = [r[4] for r in rows]; vol = [(r[5] or 0) for r in rows]
    if len(cl) < 60: return None
    px = cl[-1]; m20 = ma(cl, 20); m50 = ma(cl, 50)
    to = [cl[i]*vol[i] for i in range(len(cl))]
    avg_to = sum(to[-20:])/20
    zero_vol = sum(1 for v in vol[-20:] if v == 0)
    volr = vol[-1]/(sum(vol[-20:])/20) if sum(vol[-20:]) > 0 else None
    up = down = 0.0
    for i in range(len(cl)-10, len(cl)):
        if i < 1: continue
        if cl[i] > cl[i-1]: up += vol[i]
        elif cl[i] < cl[i-1]: down += vol[i]
    flow = up/down if down > 0 else None
    h, l, c = rows[-1][2], rows[-1][3], rows[-1][4]
    cpos = (c-l)/(h-l) if h > l else None
    ret5 = (cl[-1]/cl[-6]-1)*100 if len(cl) > 6 else None
    h20 = max(r[2] for r in rows[-20:]); l10 = min(r[3] for r in rows[-10:])
    return dict(t=t, name=NAME.get(t, ''), px=px, m20=m20, m50=m50, rsi=rsi(cl[-60:]),
                avg_to=avg_to, zero_vol=zero_vol, volr=volr, flow=flow, cpos=cpos,
                ret5=ret5, h20=h20, l10=l10, ma20_dist=(px/m20-1)*100 if m20 else None)

QUALIFIED_PATTERN = 'اختراق قمة 52 أسبوع بفوليوم 1.5×'

def check(m, for_pattern=None):
    """فلاتر التنفيذ. النمط المؤهل بس بيستثنى من فلترين — بدليل خارج العينة (CHANGES §١٨)."""
    skip_ext = (for_pattern == QUALIFIED_PATTERN)
    fails = []
    if m['avg_to'] < MIN_TURNOVER: fails.append(f"سيولة ضعيفة: متوسط التداول اليومي {m['avg_to']/1e6:.2f} مليون جنيه (الحد {MIN_TURNOVER/1e6:.0f} مليون)")
    if m['zero_vol'] > 0 and not skip_ext: fails.append(f"فيه {m['zero_vol']} جلسة بدون تداول في آخر 20")
    if m['flow'] is not None and m['flow'] < MIN_FLOW: fails.append(f"التدفق سالب: فوليوم أيام الصعود {m['flow']:.2f}× فوليوم أيام الهبوط")
    if m['ma20_dist'] is not None and m['ma20_dist'] > MAX_MA20_DIST and not skip_ext: fails.append(f"ممتد: {m['ma20_dist']:.1f}% فوق MA20 (الحد {MAX_MA20_DIST:.0f}%)")
    if m['cpos'] is not None and m['cpos'] < MIN_CLOSE_POS: fails.append(f"قفل في النص السفلي من المدى ({m['cpos']*100:.0f}%)")
    if m['volr'] is not None and m['volr'] < MIN_VOLR_TODAY: fails.append(f"تداول اليوم {m['volr']:.2f}× متوسطه (الحد {MIN_VOLR_TODAY:.1f}×) — فلتر تنفيذ")
    return fails


def notes(m):
    """قياس فقط — مش بيمنع الإشارة (v9): الفلترين دول قِسوا على 25,841 إشارة وطلعوا بيقصّوا الأفضلية."""
    out = []
    if m['rsi'] is not None and m['rsi'] > MAX_RSI: out.append(f"RSI {m['rsi']:.0f} فوق {MAX_RSI:.0f} (كان هيتشال بالفلتر القديم)")
    if m['ret5'] is not None and m['ret5'] > MAX_RET5: out.append(f"طلع {m['ret5']:.1f}% في 5 جلسات (كان هيتشال بالفلتر القديم)")
    return out

d = json.load(open('report3.json'))
prev = [x['t'] for x in d['part0']]
keep, dropped = [], []
for x in d['part0']:
    m = metrics(x['t'])
    if not m: dropped.append((x['t'], x['name'], ['مفيش بيانات كفاية'])); continue
    f = check(m)
    if f: dropped.append((x['t'], x['name'], f))
    else: keep.append(dict(x, **{'liq_to': round(m['avg_to']/1e6, 2), 'flow': round(m['flow'], 2) if m['flow'] else None,
                                 'cpos': round(m['cpos']*100, 0) if m['cpos'] is not None else None,
                                 'volr': round(m['volr'], 2) if m['volr'] else None,
                                 'rsi': round(m['rsi'], 0), 'ret5': round(m['ret5'], 1),
                                 'ma20_dist': round(m['ma20_dist'], 1)}))
d['part0'] = keep
d['dropped'] = [dict(t=x[0], name=x[1], reasons=x[2]) for x in dropped]
json.dump(d, open('report3.json', 'w'), ensure_ascii=False)
print('kept', [x['t'] for x in keep])
print('dropped')
for x in dropped: print(' ', x[0], x[1], ' | '.join(x[2]))
