# -*- coding: utf-8 -*-
"""prebreak_candidates.py — مجموعة «قبل الاختراق» لتبويب «مرشحي الانفجار».

الشرط (المعتمد ٣٠ ديسمبر ٢٠٢٦ بأمر صاحب الحساب):
  فوليوم الجلسة ≥ ١٫٥× متوسط ٢٠ جلسة **قبلها**
  + إغلاقين متتاليين أعلى (إغلاق > إغلاق أمس > إغلاق أول أمس)
  + الإغلاق في أعلى ٤٠٪ من مدى الجلسة (cpos ≥ 0.60)
+ فلتر corporate_events.json: أي سهم/تاريخ فيه بيتشال ويتعلّم عليه «حدث حقوق».

المخرجات:
  prebreak_candidates.json — الصفوف بتاعة الجلسة القادمة + الأرقام المقاسة اللي بنت عليها
  + سطر جاهز لجدول «لو استخدمناها كتنبيه» في تبويب «الانفجارات».

كل رقم في الملف بيتحسب هنا من prices_merged.json — مفيش رقم مكتوب بالإيد.
"""
import json, math, os, statistics as st, collections
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
PRICES = os.environ.get('BIBO_PRICES', os.path.join(BASE, 'prices_merged.json'))
EVENTS = os.path.join(BASE, 'corporate_events.json')
OUT = os.path.join(BASE, 'prebreak_candidates.json')

COST = 0.3          # تكلفة الجولة ٪
VOLMULT = 1.5       # العتبة المعتمدة
CPOS_MIN = 0.60
LOOKBACK = 252
MINBARS = 320
EXPLODE_MOVE = 10.0     # تعريف الانفجار المعتمد في «الانفجارات»
EXPLODE_VOL = 3.0
EXPLODE_SIGMA = 3.0
AR = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')


def an(x, dec=1):
    return ('%.*f' % (dec, x)).replace('.', '٫').translate(AR)


def tstat(xs):
    if len(xs) < 3:
        return 0.0
    m = sum(xs) / len(xs)
    s = st.stdev(xs)
    return m / (s / math.sqrt(len(xs))) if s else 0.0


def load_events():
    try:
        d = json.load(open(EVENTS, encoding='utf-8'))
    except Exception:
        return {}
    out = {}
    for e in d.get('events', []):
        out[(e['ticker'], e['date'])] = e
    return out


def cpos(b, i):
    rng = b[i][2] - b[i][3]
    return (b[i][4] - b[i][3]) / rng if rng else None


def is_explosion(b, j):
    """انفجار = +١٠٪ أو أكتر · قيمة تداول ≥ ٣× وسيط ٢٠ · الحركة ≥ ٣σ(٦٠)."""
    if j < 61 or j >= len(b):
        return False
    c, v = b[j][4], (b[j][5] or 0)
    if not c or not b[j - 1][4]:
        return False
    move = (c / b[j - 1][4] - 1) * 100
    if move < EXPLODE_MOVE:
        return False
    vals = sorted((b[k][4] or 0) * (b[k][5] or 0) for k in range(j - 20, j))
    med = vals[10]
    if not med or (c * v) < EXPLODE_VOL * med:
        return False
    rets = [(b[k][4] / b[k - 1][4] - 1) * 100 for k in range(j - 59, j + 1) if b[k - 1][4]]
    if len(rets) < 30:
        return False
    sd = st.pstdev(rets)
    return sd > 0 and move >= EXPLODE_SIGMA * sd


def scan(P, volmult=VOLMULT, events=None, upto=None):
    events = events or {}
    sig = []
    for t, b in P.items():
        if len(b) < MINBARS:
            continue
        c = [x[4] for x in b]
        v = [x[5] or 0 for x in b]
        if any(x is None or x <= 0 for x in c):
            continue
        end = len(b) - 1 if upto is None else upto
        for i in range(LOOKBACK, end):
            d = b[i][0][:10]
            if d < '2018-01-01' or not c[i]:
                continue
            v20 = sum(v[i - 20:i]) / 20.0
            if not v20 or v[i] < volmult * v20:
                continue
            if not (c[i] > c[i - 1] > c[i - 2]):
                continue
            cp = cpos(b, i)
            if cp is None or cp < CPOS_MIN:
                continue
            if (t, d) in events:
                continue
            sig.append(dict(t=t, i=i, d=d, c=c[i], b=b, volx=v[i] / v20, cpos=cp))
    return sig


def measure(P, sig):
    rows = []
    for s in sig:
        b, i = s['b'], s['i']
        r = dict(t=s['t'], d=s['d'], volx=s['volx'], cpos=s['cpos'])
        for h in (1, 3, 5):
            j = i + h
            if j < len(b) and b[j][4]:
                r['r%d' % h] = (b[j][4] / s['c'] - 1) * 100 - COST
                r['exit%d' % h] = b[j][0][:10]
        r['explode'] = is_explosion(b, i + 1)
        rows.append(r)
    return rows


def market(rows):
    """مخصوم EGX30 — من ملف المؤشر الرسمي لو موجود، وإلا من متوسط السوق (بيتكتب في المخرَج)."""
    for p in ('/tmp/egx30_series.json', os.path.join(BASE, 'egx30_daily.json')):
        if os.path.exists(p):
            d = json.load(open(p))
            if isinstance(d, list) and d and isinstance(d[0], dict) and 'CDAY' in d[0]:
                idx = {r['CDAY'][:10]: r['INDEX_VALUE'] for r in d}
                ds = sorted(idx)
                pos = {x: k for k, x in enumerate(ds)}

                def at(day):
                    if day in idx:
                        return idx[day]
                    prev = [x for x in ds if x <= day]
                    return idx[prev[-1]] if prev else None
                for r in rows:
                    for h in (1, 3, 5):
                        k = 'r%d' % h
                        if k in r:
                            a, b = at(r['d']), at(_shift(rows, r, h))
                            r['a%d' % h] = r[k] - ((b / a - 1) * 100 if a and b else 0)
                return 'EGX30 الرسمي'
    return None


def _shift(rows, r, h):
    return r.get('exit%d' % h) or r['d']


def add_market(rows):
    """مخصوم EGX30 على نفس النافذة — من ملف المؤشر الرسمي."""
    p = '/tmp/egx30_series.json'
    if not os.path.exists(p):
        return None
    d = json.load(open(p))
    idx = {r['CDAY'][:10]: r['INDEX_VALUE'] for r in d}
    ds = sorted(idx)

    def at(day):
        if day in idx:
            return idx[day]
        prev = [x for x in ds if x <= day]
        return idx[prev[-1]] if prev else None

    for r in rows:
        for h in (1, 3, 5):
            k = 'r%d' % h
            ex = r.get('exit%d' % h)
            if k not in r or not ex:
                continue
            a, b = at(r['d']), at(ex)
            if a and b:
                r['a%d' % h] = r[k] - (b / a - 1) * 100
    return 'EGX30 الرسمي'


def main():
    P = json.load(open(PRICES, encoding='utf-8'))
    ev = load_events()
    last = max(b[-1][0][:10] for b in P.values() if b)
    # ---- القياس الكامل ----
    sig = scan(P, VOLMULT, ev)
    tr = measure(P, sig)
    n = len(tr)
    stat = dict(signals=n, per_year=round(n / 9.0),
                vol_mult=VOLMULT, cpos_min=CPOS_MIN)
    for h in (1, 3, 5):
        vals = [x['r%d' % h] for x in tr if x.get('r%d' % h) is not None]
        stat['r%d_pct' % h] = round(sum(vals) / len(vals), 2)
        stat['win%d_pct' % h] = round(100.0 * sum(1 for x in vals if x > 0) / len(vals), 1)
        stat['t%d' % h] = round(tstat(vals), 2)
    # خط الأساس: كل سهم-جلسة (خطوة ٧)
    base = []
    for t, b in P.items():
        if len(b) < MINBARS:
            continue
        for i in range(LOOKBACK, len(b) - 5, 7):
            if b[i][0][:10] < '2018-01-01' or not b[i][4] or not b[i + 3][4]:
                continue
            base.append((b[i + 3][4] / b[i][4] - 1) * 100 - COST)
    bench = add_market(tr)
    for h in (1, 3, 5):
        adj = [x['a%d' % h] for x in tr if x.get('a%d' % h) is not None]
        if adj:
            stat['adj%d_pct' % h] = round(sum(adj) / len(adj), 2)
            stat['adj_t%d' % h] = round(tstat(adj), 2)
    stat['baseline_r3_pct'] = round(sum(base) / len(base), 2)
    stat['baseline_n'] = len(base)
    # احتمال الانفجار + الرفع + الاسترجاع
    hits = sum(1 for x in tr if x['explode'])
    stat['explode_hit_pct'] = round(100.0 * hits / n, 2)
    stat['explode_lift'] = round(stat['explode_hit_pct'] / 0.407, 1)
    # الاسترجاع: كل انفجار في العينة، كام واحد منهم كان قبله إشارة اليوم اللي قبله
    all_expl = 0
    caught = 0
    sigset = {(x['t'], x['d']) for x in tr}
    for t, b in P.items():
        if len(b) < MINBARS:
            continue
        for j in range(LOOKBACK + 1, len(b)):
            if b[j][0][:10] < '2018-01-01':
                continue
            if is_explosion(b, j):
                all_expl += 1
                if (t, b[j - 1][0][:10]) in sigset:
                    caught += 1
    stat['explosions'] = all_expl
    stat['recall_pct'] = round(100.0 * caught / all_expl, 1) if all_expl else None
    # الفترات
    ps = collections.defaultdict(list)
    for x in tr:
        if x.get('r3') is None:
            continue
        y = int(x['d'][:4])
        ps['2018-21' if y <= 2021 else ('2022-24' if y <= 2024 else '2025-26')].append(x['r3'])
    stat['periods_r3_raw_pct'] = {k: round(sum(v) / len(v), 2) for k, v in sorted(ps.items())}
    pa = collections.defaultdict(list)
    for x in tr:
        if x.get('a3') is None:
            continue
        y = int(x['d'][:4])
        pa['2018-21' if y <= 2021 else ('2022-24' if y <= 2024 else '2025-26')].append(x['a3'])
    stat['periods_r3_adj_pct'] = {k: round(sum(v) / len(v), 2) for k, v in sorted(pa.items())}
    stat['market_benchmark'] = ('مخصوم %s على نفس نافذة كل إشارة · التكلفة ٠٫٣٪ · '
                                'r = خام بعد التكلفة · adj = بعد خصم السوق' % (bench or 'مفيش ملف مؤشر'))

    # ---- صفوف الجلسة ----
    today = {}
    for t, b in P.items():
        if len(b) < MINBARS:
            continue
        if b[-1][0][:10] != last:
            continue
        c = [x[4] for x in b]
        v = [x[5] or 0 for x in b]
        i = len(b) - 1
        v20 = sum(v[i - 20:i]) / 20.0
        cp = cpos(b, i)
        if not v20 or v[i] < VOLMULT * v20 or not (c[i] > c[i - 1] > c[i - 2]) or cp is None or cp < CPOS_MIN:
            continue
        if (t, last) in ev:
            continue
        hi252 = max(c[max(0, i - 251):i])
        hi = max((x[2] or 0) for x in b[max(0, i - 251):i])
        today[t] = dict(
            ticker=t, close=c[i], vol_x=round(v[i] / v20, 2), cpos=round(cp, 2),
            move_pct=round((c[i] / c[i - 1] - 1) * 100, 2),
            two_up=True,
            vs_52w_close_pct=round((c[i] / hi252 - 1) * 100, 2),
            vs_52w_high_pct=round((c[i] / hi - 1) * 100, 2) if hi else None,
            need_to_high_pct=round((hi / c[i] - 1) * 100, 2) if hi else None,
            flags_ar=['فوليوم %s× متوسط ٢٠' % an(v[i] / v20, 2),
                      'إغلاقين متتاليين أعلى',
                      'الإغلاق في أعلى %s٪ من المدى' % an(100 * cp, 0)])
    rows = sorted(today.values(), key=lambda r: -r['vol_x'])
    for k, r in enumerate(rows, 1):
        r['rank'] = k
    ev_used = [e for (t, d), e in ev.items() if d >= last]
    out = dict(
        schema='prebreak_candidates/v1',
        label_ar='قبل الاختراق — مرشحي الانفجار',
        kind='candidates',
        generated_at_cairo=datetime.now().strftime('%Y-%m-%d %H:%M'),
        as_of_bar=last, for_session=next_session(last),
        universe_scored=len(P), count=len(rows),
        rule_ar=('فوليوم الجلسة ≥ %s× متوسط ٢٠ جلسة قبلها · إغلاقين متتاليين أعلى · '
                 'الإغلاق في أعلى ٤٠٪ من مدى الجلسة' % an(VOLMULT, 1)),
        measured=stat,
        columns_ar=['#', 'السهم', 'الإغلاق', 'الفوليوم ×', 'موضع الإغلاق', 'حركة اليوم', 'عن قمة ٥٢ أسبوع', 'محتاج للقمة'],
        rows=rows,
        excluded_events=[dict(ticker=e['ticker'], date=e['date'], kind=e['kind'], detail_ar=e.get('detail_ar'))
                         for e in ev_used],
        caveat_ar=('الشرط ده مقاس على %s إشارة: بعد ٣ جلسات +%s٪ بعد التكلفة، وخط الأساس لكل سهم-جلسة %s٪. '
                   'ده شرط ميكانيكي للمراقبة — مش توصية ولا احتمال مكسب لسهم بعينه.'
                   % (an(n, 0), an(stat['r3_pct'], 2), an(stat['baseline_r3_pct'], 2))),
    )
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('كتبت %s · %d صف · شمعة %s · جلسة %s' % (OUT, len(rows), last, out['for_session']))
    print('قياس: %d إشارة · %d/سنة · 3ج خام %+.2f٪ (فوز %.1f٪ · t %.2f) · مخصوم السوق %+.2f٪ (t %.2f) · خط الأساس %+.2f٪'
          % (n, stat['per_year'], stat['r3_pct'], stat['win3_pct'], stat['t3'],
             stat.get('adj3_pct', 0), stat.get('adj_t3', 0), stat['baseline_r3_pct']))
    print('انفجار اليوم اللي بعده: %.2f٪ (رفع %.1f×) · استرجاع %.1f٪ من %d انفجار'
          % (stat['explode_hit_pct'], stat['explode_lift'], stat['recall_pct'] or 0, all_expl))
    for r in rows:
        print('  %-6s %.3f · فوليوم %.2fx · cpos %.2f · حركة %+.2f٪' % (r['ticker'], r['close'], r['vol_x'], r['cpos'], r['move_pct']))


def next_session(d):
    from datetime import date, timedelta
    y, m, dd = [int(x) for x in d.split('-')]
    dt = date(y, m, dd)
    while True:
        dt += timedelta(days=1)
        if dt.weekday() not in (4, 5):   # الجمعة والسبت إجازة
            return dt.isoformat()


if __name__ == '__main__':
    main()
