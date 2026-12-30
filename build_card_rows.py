#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_card_rows.py — يولّد card_rows.json + كارت HTML (+ صورة PNG) من نفس الحساب.

مصدر واحد: نفس الدالة اللي بتحسب الفلتر هي اللي بتكتب الـJSON والكارت.
أي حقل ناقص = null + خروج بصوت عالي (كود 2). مفيش قيمة مخترعة.

التشغيل من جذر الريبو:
    python3 build_card_rows.py                  # card_rows.json + card_<date>.html
    python3 build_card_rows.py --render         # + الصورة (محتاج render2.py + chrome)

المدخلات (كلها في الريبو، مفيش ملفات محلية):
    prices6.json    عالم ١٢٩ سهم
    official*.json  السلاسل الرسمية المصححة — تُطوى فوق prices6 (ملفات *_log تُتجاهل)
    exclude.json    {"daily": [..]}
    eac_today.json  [{t,name,sector,..}] — الأسماء والقطاعات (المرجع الإنجليزي)
"""
import json, os, sys, math, argparse, statistics as st, subprocess
from datetime import date, timedelta

COST = 0.3
RISK = 5.0
MAXH = 15
MINBARS = 60
LIQ = 5e6
WATCH_MAX_DIST = -15.0
WATCH_MIN_VOL = 1.0
MIN_SIGNALS = 200
MAX_EXCLUDED_LISTED = 8

FAILS = []


def die(msg):
    print('FAIL: ' + msg, file=sys.stderr)
    sys.exit(2)


def note_missing(ctx, key):
    FAILS.append('%s.%s مفقود' % (ctx, key))
    return None


def load_inputs(prices_path):
    base_dir = os.path.dirname(os.path.abspath(prices_path)) or '.'
    if not os.path.exists(prices_path):
        die('ملف الأسعار مش موجود: %s' % prices_path)
    base = json.load(open(prices_path, encoding='utf-8'))
    if not isinstance(base, dict) or not base:
        die('ملف الأسعار فاضي أو مش قاموس: %s' % prices_path)

    off_files, covered = [], 0
    merged = dict(base)
    longer = []
    newest = {}          # أحدث شمعة لكل سهم في ملفات prices* — مصدر الإلحاق
    for f in sorted(os.listdir(base_dir)):
        if not (f.startswith('prices') and f.endswith('.json')):
            continue
        try:
            o = json.load(open(os.path.join(base_dir, f), encoding='utf-8'))
        except Exception:
            continue
        if not isinstance(o, dict):
            continue
        for t, bars in o.items():
            if not (t in base and isinstance(bars, list) and bars):
                continue
            first = bars[0]
            if not (isinstance(first, list) and len(first) >= 6 and isinstance(first[0], str)):
                continue
            if t not in newest or bars[-1][0] > newest[t][-1][0]:
                newest[t] = bars
            if (bars[-1][0], len(bars)) > (merged[t][-1][0], len(merged[t])):
                merged[t] = bars
                longer.append((t, f, len(bars)))
    for f in sorted(os.listdir(base_dir)):
        if not (f.startswith('official') and f.endswith('.json')) or '_log' in f:
            continue
        try:
            o = json.load(open(os.path.join(base_dir, f), encoding='utf-8'))
        except Exception:
            continue
        if not isinstance(o, dict):
            continue
        off_files.append(f)
        for t, bars in o.items():
            if not (t in base and isinstance(bars, list) and bars):
                continue
            first = bars[0]
            if not (isinstance(first, list) and len(first) >= 6 and isinstance(first[0], str)):
                continue
            merged[t] = bars
            covered += 1

    # إلحاق الشمعات الأحدث من prices6 لو السلسلة المصححة أقدم — بشرط تطابق المستوى
    appended = 0
    for t, bars in list(merged.items()):
        newer = newest.get(t) or base.get(t)
        if not newer or newer[-1][0] <= bars[-1][0]:
            continue
        common = {r[0]: r[4] for r in newer}
        last_official = bars[-1]
        # نقطة التحقق = أحدث تاريخ مشترك بين السلسلتين (مش بالضرورة آخر شمعة رسمية —
        # ممكن تكون فاتت جلسة في المصدر اليومي، والرسمي هو اللي شايلها).
        ref_day = last_official[0] if last_official[0] in common else None
        if ref_day is None:
            shared = [d for d in common if d <= last_official[0] and d in {r[0] for r in bars}]
            ref_day = max(shared) if shared else None
        ref = common.get(ref_day) if ref_day else None
        off_ref = next((r[4] for r in bars if r[0] == ref_day), None) if ref_day else None
        if not ref or not off_ref:
            continue
        # سماحية المستوى: ٢٫٥٪ مش ١٪ — في الأسهم الرخيصة فرق تِك واحد (٠٫٠٠٥ على ٠٫٣٣)
        # بيساوي ١٫٥٪، وكان بيمنع إلحاق شمعة اليوم. القفزة الميكانيكية بتتمسك بالحاجز اللي تحت (١٢٪).
        if abs(ref / off_ref - 1) > 0.025:              # المستوى مختلف — منلحقش
            continue
        add = [r for r in newer if r[0] > last_official[0]]
        if not add or len(add) > 10:
            continue
        # حماية من قفزة ميكانيكية (سبلت/حقوق) في الشمعات الملحقة
        _seq = [last_official] + add
        if any(_seq[k][4] and _seq[k-1][4] and abs(_seq[k][4] / _seq[k-1][4] - 1) > 0.12
               for k in range(1, len(_seq))):
            continue
        merged[t] = bars + add
        appended += 1

    excl = set()
    p = os.path.join(base_dir, 'exclude.json')
    if os.path.exists(p):
        excl = set(json.load(open(p, encoding='utf-8')).get('daily', []))
    eac = {}
    p = os.path.join(base_dir, 'eac_today.json')
    if os.path.exists(p):
        for e in json.load(open(p, encoding='utf-8')):
            eac[e['t']] = e
    if not eac:
        die('eac_today.json مش موجود — الأسماء والقطاعات مصدرها إلزامي')
    return base, merged, list(base.keys()), excl, eac, off_files, covered, longer, appended


def anum(x, dec=1):
    """رقم بصيغة عربية: أرقام هندية + فاصل عشري ٫ + فاصلة آلاف."""
    s = format(x, ',.%df' % dec).replace(',', '\u0000')
    return s.translate(str.maketrans('0123456789.', '٠١٢٣٤٥٦٧٨٩٫')).replace('\u0000', ',')


AR_MONTH = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']


def adate(d):
    """2026-12-29 → ٢٩ ديسمبر ٢٠٢٦"""
    y, m, dd = [int(x) for x in d.split('-')]
    return '%s %s %s' % (anum(dd, 0), AR_MONTH[m - 1], anum(y, 0).replace(',', ''))


def f3(x):
    return '%.3f' % x


def sgn(x, dec=2):
    """إشارة عربية: + أو − وبعدها القيمة المطلقة."""
    return ('+' if x >= 0 else '\u2212') + ('%.*f' % (dec, abs(x)))


def _clock(dt):
    return '%s %s' % (ar(dt.strftime('%I:%M').lstrip('0')), 'م' if dt.hour >= 12 else 'ص')


def rp(x):
    """تقريب السعر: منزلتين لو ≥ ١٠ · ٣ منازل تحت كده."""
    return round(x, 2) if x >= 10 else round(x, 3)


def bars_of(b):
    return ([x[4] for x in b], [x[5] or 0 for x in b], [x[2] for x in b], [x[3] for x in b])


def session_date(P):
    ds = {}
    for t, b in P.items():
        if b:
            ds[b[-1][0]] = ds.get(b[-1][0], 0) + 1
    if not ds:
        die('مفيش أي شمعة في ملف الأسعار')
    return max(ds, key=lambda d: ds[d])


def next_session(d):
    y, m, dd = [int(x) for x in d.split('-')]
    cur = date(y, m, dd) + timedelta(days=1)
    while cur.weekday() in (4, 5):          # الجمعة والسبت
        cur += timedelta(days=1)
    return cur.isoformat()


def sessions_between(a, b):
    """عدد جلسات التداول (الأحد–الخميس) بعد a لحد b. صفر لو b <= a."""
    y, m, dd = [int(x) for x in a.split('-')]
    cur = date(y, m, dd)
    y2, m2, d2 = [int(x) for x in b.split('-')]
    end = date(y2, m2, d2)
    n = 0
    while cur < end:
        cur += timedelta(days=1)
        if cur.weekday() not in (4, 5):
            n += 1
    return n


def _exec_fails(b):
    """نفس فلاتر التنفيذ (مسار النمط المؤهل في v9.7) — ترجع قائمة أسباب الفشل."""
    c, v, h, l = bars_of(b)
    i = len(b) - 1
    if i < 20:
        return ['تاريخ غير كافي']
    to = sum(c[k] * v[k] for k in range(i - 19, i + 1)) / 20
    fails = []
    if to < LIQ:
        fails.append('سيولة %.1fM أقل من 5M' % (to / 1e6))
    up = dn = 0.0
    for k in range(i - 9, i + 1):
        if k < 1:
            continue
        if c[k] > c[k - 1]:
            up += v[k]
        elif c[k] < c[k - 1]:
            dn += v[k]
    if dn > 0 and up / dn < 1.0:
        fails.append('flow %.2f أقل من 1' % (up / dn))
    rng = (h[i] - l[i]) if (h[i] is not None and l[i] is not None) else None
    if rng and rng > 0 and (c[i] - l[i]) / rng < 0.50:
        fails.append('إغلاق في النصف السفلي من المدى')
    return fails


def evaluate(P, universe, excl, eac, session):
    passed_exec, qualified, watch, excluded = 0, [], [], []
    info = {}
    for t in universe:
        if t in excl:
            excluded.append(dict(ticker=t, reason='في exclude.json (ممنوع)'))
            info[t] = dict(skip='exclude', last=(P.get(t) or [[None]])[-1][0], bars=len(P.get(t) or []))
            continue
        b = P.get(t)
        if not b or len(b) < MINBARS:
            excluded.append(dict(ticker=t, reason='أقل من %d شمعة' % MINBARS))
            info[t] = dict(skip='bars', last=(b[-1][0] if b else None), bars=len(b or []))
            continue
        c, v, h, l = bars_of(b)
        if any(x is None or x <= 0 for x in c):
            excluded.append(dict(ticker=t, reason='سعر صفر أو ناقص في السلسلة'))
            info[t] = dict(skip='zero', last=b[-1][0], bars=len(b))
            continue
        i = len(b) - 1
        last = b[i][0]
        hi = max(c[max(0, i - 252):i]) if i >= 1 else None
        a20 = sum(v[i - 19:i + 1]) / 20 if i >= 19 else 0
        if not hi or not a20:
            excluded.append(dict(ticker=t, reason='تاريخ غير كافي (252/20)'))
            info[t] = dict(skip='history', last=last, bars=len(b))
            continue
        to52 = (c[i] / hi - 1) * 100
        volr = v[i] / a20
        to = sum(c[k] * v[k] for k in range(i - 19, i + 1)) / 20
        up = dn = 0.0
        for k in range(i - 9, i + 1):
            if k < 1:
                continue
            if c[k] > c[k - 1]:
                up += v[k]
            elif c[k] < c[k - 1]:
                dn += v[k]
        flow = (up / dn) if dn > 0 else None
        rng = (h[i] - l[i]) if (h[i] is not None and l[i] is not None) else None
        cpos = ((c[i] - l[i]) / rng) if (rng and rng > 0) else None
        ma20 = sum(c[i - 19:i + 1]) / 20
        ma20p = sum(c[i - 24:i - 4]) / 20 if i >= 24 else None
        slope = ((ma20 / ma20p - 1) * 100) if ma20p else None

        stale = (last != session)
        ok_exec = (to >= LIQ
                   and (flow is None or flow >= 1.0)
                   and (cpos is None or cpos >= 0.50))
        if ok_exec and not stale:
            passed_exec += 1
        rec = dict(ticker=t, close=round(c[i], 4), high52=round(hi, 4), to52_pct=round(to52, 2),
                   vol_ratio=round(volr, 2),
                   ma20_slope_pct=(round(slope, 2) if slope is not None else None),
                   level=round(hi, 4), need_pct=round(hi / c[i] * 100 - 100, 2),
                   turnover20_m=round(to / 1e6, 1),
                   flow=(round(flow, 2) if flow is not None else None),
                   cpos=(round(cpos, 2) if cpos is not None else None), asof=last)
        is_q = ok_exec and to52 > 0 and volr >= 1.5
        info[t] = dict(skip=None, last=last, stale=stale, close=round(c[i], 4), hi=round(hi, 4),
                       to52=round(to52, 2), volr=round(volr, 2), to=round(to, 1),
                       flow=(round(flow, 2) if flow is not None else None),
                       cpos=(round(cpos, 3) if cpos is not None else None), ok_exec=ok_exec, is_q=is_q,
                       to_raw=to, flow_raw=flow, cpos_raw=cpos)
        if is_q and not stale:
            qualified.append(rec)
        elif ok_exec and to52 >= WATCH_MAX_DIST and volr >= WATCH_MIN_VOL:
            if stale:
                excluded.append(dict(ticker=t, reason='آخر شمعة %s — مش جلسة اليوم (%s)' % (last, session)))
            else:
                watch.append(rec)
    watch.sort(key=lambda r: -r['to52_pct'])
    for n, r in enumerate(watch, 1):
        r['rank'] = n
    qualified.sort(key=lambda r: -r['to52_pct'])

    for r in qualified:
        e = eac.get(r['ticker'], {})
        r['name'] = (e.get('name') or '').replace('&amp;', '&') or note_missing(r['ticker'], 'name')
        r['sector'] = (e.get('sector') or '').replace('&amp;', '&') or note_missing(r['ticker'], 'sector')
        stop_raw = r['close'] * 0.95
        stop = rp(stop_raw)
        r['entry'] = r['close']
        r['stop'] = stop
        r['target'] = rp(r['close'] + 2 * (r['close'] - stop_raw))
        r['risk_pct'] = round((r['close'] - stop_raw) / r['close'] * 100, 2)
        r['above_level_pct'] = round(r['to52_pct'], 2)
        r['bars'] = len(P[r['ticker']])
        sh = int(1000 / (r['close'] - stop)) if r['close'] > stop else None
        r['position_per_100k_1pct'] = (dict(shares=sh, value_egp=round(sh * r['close'])) if sh else None)
        if r['ma20_slope_pct'] is None:
            note_missing(r['ticker'], 'ma20_slope_pct')
        r['why'] = ('كسر %.3f (+%s٪) · فوليوم %s× المتوسط · متوسط ٢٠ صاعد +%s٪ · سيولة %s مليون · %s جلسة'
                    % (r['level'], anum(r['above_level_pct'], 1), anum(r['vol_ratio'], 2),
                       anum(r['ma20_slope_pct'] or 0.0, 1), anum(r['turnover20_m'], 1),
                       anum(r['bars'], 0)))
    for r in watch:
        e = eac.get(r['ticker'], {})
        r['name'] = (e.get('name') or '').replace('&amp;', '&') or note_missing(r['ticker'], 'name')
        r['sector'] = (e.get('sector') or '').replace('&amp;', '&') or note_missing(r['ticker'], 'sector')
    # بَكِتات التصنيف: المجموع لازم يساوي عدد أسهم العالم بعد الاستثناء
    n_exec_fail = sum(1 for t in universe
                      if t not in excl and P.get(t) and len(P[t]) >= MINBARS
                      and _exec_fails(P[t]))
    cls = dict(qualified=len(qualified), watch=len(watch),
               blocked=n_exec_fail,
               no_pattern=len(universe) - len(excl) - n_exec_fail - len(qualified) - len(watch))
    cls['total'] = len(universe) - len([t for t in universe if t in excl])
    lists, outside = bucket_lists(P, universe, excl, eac, session, info, qualified, watch)
    got = dict(qualified=len(lists['qualified']), watch=len(lists['watch']),
               no_pattern=len(lists['no_pattern']), excluded=len(lists['excluded']))
    want = dict(qualified=cls['qualified'], watch=cls['watch'],
                no_pattern=cls['no_pattern'], excluded=cls['blocked'])
    if got != want:
        die('الليستات ما طابقتش الأعداد: %s مقابل %s' % (got, want))
    if sum(got.values()) + len(outside) != len(universe):
        die('مجموع الليستات %d + خارج الليستة %d ≠ عدد الأسهم %d'
            % (sum(got.values()), len(outside), len(universe)))
    cls['lists'] = lists
    cls['outside_lists'] = outside
    return dict(passed_exec=passed_exec, qualified=qualified, watch=watch, classification=cls,
                excluded=excluded[:MAX_EXCLUDED_LISTED])


PROFILES = [
    dict(id='base_2r', name_ar='النموذج الأساسي', target_R=2.0,
         filter_ar='فوليوم ≥1.5× متوسط ٢٠ · سيولة ٢٠ج ≥5M · flow ≥1 · إغلاق في أعلى نصف المدى',
         vol_min=1.5, liq_min=LIQ, above_max=None,
         caveat_ar='أعلى محصلة، أقل دقة. ٤٥.٩٪ من الصفقات بتوصل الهدف بس كل واحدة بتاخد 2R.'),
    dict(id='base_1r', name_ar='هدف أقرب', target_R=1.0,
         filter_ar='نفس فلتر الأساسي — الهدف 1R بدل 2R',
         vol_min=1.5, liq_min=LIQ, above_max=None,
         caveat_ar='نفس الإشارات، هدف أقرب. دقة أعلى ومكسب أقل للصفقة.'),
    dict(id='high_acc', name_ar='دقة عالية', target_R=0.5,
         filter_ar='فوليوم ≥2.5× متوسط ٢٠ · ≤1٪ فوق قمة 52 · سيولة ٢٠ج ≥10M',
         vol_min=2.5, liq_min=10e6, above_max=1.0,
         caveat_ar='٧٧.٥٪ على ٨٠ صفقة في ٩ سنين — ثقة إحصائية ضعيفة (t=1.45). ٩ إشارات في السنة، وبيفضل فاضي أسابيع (آخر إشارة ١١ أكتوبر).'),
]


def scan(P, universe, vol_min=1.5, liq_min=LIQ, above_max=None, to_end=False):
    """إشارات النمط المؤهل بفلتر معيّن — ترجع dicts خام."""
    out = []
    for t in universe:
        b = P.get(t)
        if not b or len(b) < 320:
            continue
        c, v, h, l = bars_of(b)
        if any(x is None or x <= 0 for x in c):
            continue
        for i in range(260, (len(b) if to_end else len(b) - MAXH - 1)):
            d = b[i][0][:10]
            if d < '2018-01-01' or not c[i]:
                continue
            hi = max(c[i - 252:i])
            if c[i] <= hi:
                continue
            v20 = sum(v[i - 19:i + 1]) / 20
            if not v20 or v[i] < vol_min * v20:
                continue
            to = sum(c[k] * v[k] for k in range(i - 19, i + 1)) / 20
            if to < liq_min:
                continue
            if above_max is not None and (c[i] / hi - 1) * 100 > above_max:
                continue
            up = dn = 0.0
            for k in range(i - 9, i + 1):
                if k < 1:
                    continue
                if c[k] > c[k - 1]:
                    up += v[k]
                elif c[k] < c[k - 1]:
                    dn += v[k]
            if dn > 0 and up / dn < 1.0:
                continue
            rng = h[i] - l[i]
            if rng > 0 and (c[i] - l[i]) / rng < 0.50:
                continue
            out.append(dict(t=t, i=i, d=d, c=c[i], b=b, level=hi))
    return out


def profile_stats(sig, k, label, keep=False):
    if len(sig) < 30:
        die('الإعداد %s عنده %d إشارة بس — مفيش نشر إحصاء على عينة كده' % (label, len(sig)))
    tr = []
    for s in sig:
        b, i, c = s['b'], s['i'], s['c']
        stop = c * 0.95
        tgt = c + k * (c - stop)
        px = None; ex = None; kind = 'open'
        for j in range(i + 1, min(i + 1 + MAXH, len(b))):
            if b[j][3] is not None and b[j][3] <= stop:
                px = stop; ex = j; kind = 'stop'
                break
            if b[j][2] is not None and b[j][2] >= tgt:
                px = tgt; ex = j; kind = 'target'
                break
        if px is None:
            ex = min(i + MAXH, len(b) - 1); px = b[ex][4]
            kind = 'time' if i + MAXH < len(b) else 'open'
        r = (px / c - 1) * 100 - COST
        tr.append(dict(t=s['t'], d=s['d'], i=i, entry=c, stop=stop, target=tgt, level=s['level'],
                       exit_date=(b[ex][0] if ex is not None else None), exit_px=px, kind=kind,
                       days=((ex - i) if ex is not None else 0), r=r, R=r / RISK))
    R = [x['R'] for x in tr]
    w = [x['r'] for x in tr if x['r'] > 0]
    lo = [x['r'] for x in tr if x['r'] <= 0]
    bb = [x for x in tr if int(x['d'][:4]) <= 2022]
    tt = [x for x in tr if int(x['d'][:4]) >= 2023]
    ps = {}
    for x in tr:
        y = int(x['d'][:4])
        ps.setdefault('2018-21' if y <= 2021 else ('2022-24' if y <= 2024 else '2025-26'), []).append(x['R'])
    m = sum(R) / len(R)
    sd = st.stdev(R)
    return dict(win_pct=round(100 * len(w) / len(tr), 1), expectancy_R=round(m, 3),
                t=(round(m / (sd / math.sqrt(len(R))), 2) if sd else None),
                signals=len(tr), per_year=round(len(tr) / 9.0),
                periods={k2: round(sum(v2) / len(v2), 2) for k2, v2 in sorted(ps.items())},
                build=dict(signals=len(bb), win_pct=round(100 * sum(1 for x in bb if x['r'] > 0) / max(1, len(bb)), 1),
                           expectancy_R=round(sum(x['R'] for x in bb) / max(1, len(bb)), 3)),
                test=dict(signals=len(tt), win_pct=round(100 * sum(1 for x in tt if x['r'] > 0) / max(1, len(tt)), 1),
                          expectancy_R=round(sum(x['R'] for x in tt) / max(1, len(tt)), 3)),
                avg_win=round(sum(w) / len(w), 2) if w else None,
                avg_loss=round(sum(lo) / len(lo), 2) if lo else None,
                worst_trade=round(min(x['r'] for x in tr), 2),
                last_signal=max(x['d'] for x in tr),
                basis='عائد خام بعد تكلفة 0.3٪ · R = 5٪ من الدخول · دخول إغلاق الإشارة',
                _trades=(tr if keep else None))


def build_review(trades, P, session, eac, n_closed=12, today_signals=None):
    """مراجعة الجلسة السابقة من نفس صفقات المحرك — مش رأي."""
    def name(t):
        return (eac.get(t, {}).get('name') or '').replace('&amp;', '&') or None

    def last_close(t):
        b = P.get(t) or []
        return (b[-1][4] if b else None), (b[-1][0] if b else None)

    positions, closed, broken = [], [], []
    open_tr = [x for x in trades if x['kind'] == 'open']
    done = [x for x in trades if x['kind'] in ('stop', 'target', 'time')]
    done.sort(key=lambda x: (x['exit_date'] or '', x['d']))

    for x in open_tr:
        cn, cd = last_close(x['t'])
        if cn is None:
            continue
        pnl = (cn / x['entry'] - 1) * 100 - COST
        item = dict(ticker=x['t'], name=name(x['t']), signal_date=x['d'], entry=round(x['entry'], 3),
                    stop=round(x['stop'], 3), target=round(x['target'], 3), level=round(x['level'], 3),
                    close_now=round(cn, 3), close_date=cd, pnl_pct=round(pnl, 2),
                    days_held=x['days'], status='مفتوح',
                    distance_to_stop_pct=round((cn / x['stop'] - 1) * 100, 2),
                    distance_to_target_pct=round((x['target'] / cn - 1) * 100, 2))
        item['exit_reason_ar'] = ('مفتوح — قفل %s عند %.3f · %d جلسة · بعيد عن الوقف %.1f٪ وعن الهدف %.1f٪'
                                  % (cd, cn, x['days'], item['distance_to_stop_pct'], item['distance_to_target_pct']))
        positions.append(item)
        # شرط خروج اتحقق النهاردة؟ (نفس قواعد الكود: وقف · ١٥ جلسة · قفل تحت مستوى الاختراق)
        why = []
        if cn <= x['stop']:
            why.append('قفل %.3f تحت الوقف %.3f' % (cn, x['stop']))
        if x['days'] >= MAXH:
            why.append('كمّل %d جلسة (الحد %d)' % (x['days'], MAXH))
        if cn < x['level']:
            why.append('قفل %.3f تحت مستوى الاختراق %.3f بـ%.1f٪' % (cn, x['level'], (x['level'] / cn - 1) * 100))
        if why:
            b2 = dict(item); b2['status'] = 'خرج'
            b2['reason_ar'] = ' · '.join(why)
            b2['exit_reason_ar'] = 'وجب الخروج: ' + ' · '.join(why)
            broken.append(b2)

    # إشارات النهاردة = مراكز مفتوحة يوم ٠ (مش داخلة في القياس لأنه بيقفل آخر ١٦ شمعة)
    for r in (today_signals or []):
        positions.append(dict(ticker=r['ticker'], name=r['name'], signal_date=session,
                              entry=r['entry'], stop=r['stop'], target=r['target'], level=r['level'],
                              close_now=r['close'], close_date=session, pnl_pct=0.0, days_held=0,
                              status='مفتوح',
                              distance_to_stop_pct=round((r['close'] / r['stop'] - 1) * 100, 2),
                              distance_to_target_pct=round((r['target'] / r['close'] - 1) * 100, 2),
                              exit_reason_ar=('مفتوح — اتنفذت النهاردة على إغلاق %.3f · بعيد عن الوقف %.1f٪ وعن الهدف %.1f٪'
                                              % (r['close'], (r['close'] / r['stop'] - 1) * 100,
                                                 (r['target'] / r['close'] - 1) * 100))))
    for x in done[-n_closed:]:
        outcome = x['R']
        if x['kind'] == 'target':
            reason = 'لمس الهدف %.3f بعد %d جلسة · %+.2f٪ صافي بعد التكلفة' % (x['target'], x['days'], x['r'])
            status = 'هدف'
        elif x['kind'] == 'stop':
            reason = 'ضرب الوقف %.3f بعد %d جلسة · %+.2f٪ صافي' % (x['stop'], x['days'], x['r'])
            status = 'وقف'
        else:
            reason = 'انتهت الـ%d جلسة عند %.3f · %+.2f٪ صافي' % (MAXH, x['exit_px'], x['r'])
            status = 'انتهى وقت'
        closed.append(dict(ticker=x['t'], name=name(x['t']), signal_date=x['d'], entry=round(x['entry'], 3),
                           stop=round(x['stop'], 3), target=round(x['target'], 3), level=round(x['level'], 3),
                           close_now=round(x['exit_px'], 3), close_date=x['exit_date'],
                           pnl_pct=round(x['r'], 2), days_held=x['days'], status=status,
                           outcome_r=round(outcome, 3), exit_reason_ar=reason,
                           distance_to_stop_pct=round((x['exit_px'] / x['stop'] - 1) * 100, 2),
                           distance_to_target_pct=round((x['target'] / x['exit_px'] - 1) * 100, 2)))
    Rs = [x['R'] for x in done[-n_closed:]]
    return dict(last_session=session,
                positions=positions, closed=closed, broken=broken,
                summary=dict(positions=len(positions), closed_shown=len(closed), broken=len(broken),
                             targets=sum(1 for x in closed if x['status'] == 'هدف'),
                             stops=sum(1 for x in closed if x['status'] == 'وقف'),
                             timeouts=sum(1 for x in closed if x['status'] == 'انتهى وقت'),
                             avg_r_closed=(round(sum(Rs) / len(Rs), 3) if Rs else None),
                             note=('مفيش سهم اتفق عليه شرط خروج النهاردة' if not broken
                                   else 'فيه %d سهم شرط الخروج اتحقق عليهم النهاردة' % len(broken))),
                basis='نفس صفقات المحرك (base_2r) — مفيش حساب تاني ولا رأي')


SESSION_HOLDER = [None]


def build_log(P, universe, eac, n_sessions=30, legacy=None):
    """سجل آخر N جلسة — نفس إشارات base_2r، والحالة النهاردة لكل واحدة."""
    legacy = legacy or {}
    def name(t):
        return (eac.get(t, {}).get('name') or '').replace('&amp;', '&') or None
    sig = scan(P, universe, to_end=True)
    by_date = {}
    for s in sig:
        b, i, c = s['b'], s['i'], s['c']
        stop = c * 0.95; tgt = c + 2.0 * (c - stop)
        px = None; ex = None; kind = 'open'
        for j in range(i + 1, min(i + 1 + MAXH, len(b))):
            if b[j][3] is not None and b[j][3] <= stop:
                px = stop; ex = j; kind = 'stop'; break
            if b[j][2] is not None and b[j][2] >= tgt:
                px = tgt; ex = j; kind = 'target'; break
        if px is None:
            ex = min(i + MAXH, len(b) - 1); px = b[ex][4]
            kind = 'time' if i + MAXH < len(b) else 'open'
        days = ex - i if ex is not None else 0
        r = (px / c - 1) * 100 - COST
        last_px = b[-1][4]
        if kind == 'open':
            px = last_px
            if days == 0:
                r = 0.0
                reason = 'مفتوح — اتنفذت النهاردة على إغلاق %.3f · لسه مفيش نتيجة' % last_px
            else:
                r = (last_px / c - 1) * 100 - COST
                reason = 'مفتوح — آخر قفل %.3f بعد %d جلسة · %+.2f٪' % (last_px, days, r)
            status = 'مفتوح'
        elif kind == 'target':
            reason = 'لمس الهدف %.3f بعد %d جلسة · %+.2f٪ صافي' % (tgt, days, r); status = 'هدف'
        elif kind == 'stop':
            reason = 'ضرب الوقف %.3f بعد %d جلسة · %+.2f٪ صافي' % (stop, days, r); status = 'وقف'
        else:
            reason = 'انتهت الـ%d جلسة عند %.3f · %+.2f٪ صافي' % (MAXH, px, r); status = 'انتهى وقت'
        item = dict(ticker=s['t'], name=name(s['t']), data_stale=(b[-1][0] != SESSION_HOLDER[0]),
                    entry=round(c, 3), stop=round(stop, 3),
                    target=round(tgt, 3), level=round(s['level'], 3), close_now=round(px, 3),
                    pnl_pct=round(r, 2), days_held=days, status=status, exit_reason_ar=reason,
                    outcome_r=(round(r / RISK, 3) if status != 'مفتوح' else None))
        lg = legacy.get(s['d'], {}).get(s['t'])
        if lg:
            item['legacy'] = True
            item['legacy_numbers'] = lg
            item['legacy_note'] = 'كان على كارت %s بأرقام النسخة القديمة (دخول بكسر مستوى التأكيد)' % s['d']
        by_date.setdefault(s['d'], []).append(item)
    dates = sorted(by_date)[-n_sessions:]
    out = []
    for d in dates:
        items = sorted(by_date[d], key=lambda x: -x['level'])
        out.append(dict(date=d, count=len(items), signals=items))
    return out


# ---------------- الكارت (نفس أرقام الـJSON) ----------------
def anums(x, dec=3):
    """+0.280 → +٠٫٢٨٠"""
    t = ('%+.*f' % (dec, x)).replace('.', '\u066b').translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))
    return t.replace('-', '\u2212')


def ar(x):
    return str(x).translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))


# ================= «أسهم جلسة اليوم» =================
CARD_DIR = 'cards'
SEED_FILE = 'session_seed.json'
SESS_STATUS = dict(target='لمس الهدف', stopped='ضرب الوقف', open='لسه مفتوح',
                   not_filled='ما اتنفذش', no_data='بلا بيانات')
SESS_COLOR = dict(target='#34d399', stopped='#fb7185', open='#93c5fd',
                  not_filled='#f5a524', no_data='#8ba0bd')


def load_session_plan(session, outdir):
    """خطة الجلسة = الكارت اللي اشتغلت عليه: الأرشيف الآلي أولًا، وبعده البذرة اليدوية."""
    dirs = [outdir, os.path.dirname(os.path.abspath(__file__)), '.']
    for dd in dirs:
        ap = os.path.join(dd, CARD_DIR, session + '.json')
        if not os.path.exists(ap):
            continue
        try:
            j = json.load(open(ap, encoding='utf-8'))
        except Exception:
            continue
        picks = j.get('picks') or []
        if picks:
            gf = j.get('generated_from')
            return dict(kind='archive', names=picks,
                        source='كارت %s%s' % (adate(session),
                                              (' — اتولد من إغلاق %s' % adate(gf)) if gf else ''))
    for dd in dirs:
        sp = os.path.join(dd, SEED_FILE)
        if not os.path.exists(sp):
            continue
        try:
            j = json.load(open(sp, encoding='utf-8'))
        except Exception:
            continue
        e = j.get(session)
        if e and e.get('names'):
            return dict(kind='seed', names=e['names'], source=e.get('source') or 'بذرة يدوية')
    return None


def build_session_stocks(P, session, eac, outdir):
    """أسهم الجلسة: خطة الكارت + اللي حصلها في الجلسة. مش مراكز مفتوحة ومش داخلة في المرشحين."""
    blk = dict(date=session, title_ar='أسهم جلسة اليوم', source=None, source_kind=None,
               count=0, filled=0, not_filled=0, no_data=0, names=[],
               note_ar='خطط كارت الجلسة ونتيجتها — قسم منفصل، مش مراكز مفتوحة ومش داخل في مرشحي النموذج.')
    plan = load_session_plan(session, outdir)
    if not plan:
        blk['note_ar'] = 'مفيش كارت محفوظ لجلسة %s — القسم فاضي، ومفيش أرقام مخترعة.' % adate(session)
        return blk
    blk['source'], blk['source_kind'] = plan['source'], plan['kind']
    for r in plan['names']:
        t = r['ticker']
        nm = (eac.get(t) or {}).get('name') or r.get('name') or ''
        en, stp, tg = r.get('entry'), r.get('stop'), r.get('target')
        row = dict(ticker=t, name=nm, entry=en, stop=stp, target=tg, status=None, risk_pct=None,
                   fill_kind=None, fill_price=None, close=None, pnl_pct=None, pnl_net_pct=None,
                   hit_stop=False, hit_target=False, gap_pct=None, comment_ar='')
        b = P.get(t) or []
        idx = next((k for k, x in enumerate(b) if x[0] == session), None)
        if idx is None:
            row['status'] = 'no_data'
            row['comment_ar'] = 'مفيش شمعة %s — البيانات لسه على %s' % (
                adate(session), adate(b[-1][0]) if b else '—')
            blk['no_data'] += 1
            blk['names'].append(row)
            continue
        o, h, l, c = b[idx][1], b[idx][2], b[idx][3], b[idx][4]
        row['close'] = c
        if en is None:
            row['status'] = 'no_data'
            row['comment_ar'] = 'الكارت مفيهوش سعر دخول للسهم ده'
            blk['no_data'] += 1
            blk['names'].append(row)
            continue
        if o >= en:
            fill = ('افتتاح', o)
        elif h >= en:
            fill = ('لمس', en)
        else:
            fill = None
        if not fill:
            row['status'] = 'not_filled'
            row['gap_pct'] = round((h / en - 1) * 100, 2)
            row['comment_ar'] = 'ما اتنفذش — أعلى %s أقل من الدخول %s بـ%s٪' % (
                f3(h), f3(en), anum(abs(row['gap_pct']), 1))
            blk['not_filled'] += 1
            blk['names'].append(row)
            continue
        row['risk_pct'] = round((en - stp) / en * 100, 2) if (stp is not None and en) else None
        row['fill_kind'], row['fill_price'] = fill
        px = fill[1]
        ambiguous = (l <= stp and h >= tg)
        if l <= stp:
            row['status'], row['hit_stop'], ex = 'stopped', True, stp
            row['comment_ar'] = 'ضرب الوقف %s · %s٪ · اتقفل' % (stp, sgn((stp / px - 1) * 100))
        elif h >= tg:
            row['status'], row['hit_target'], ex = 'target', True, tg
            row['comment_ar'] = 'لمس الهدف %s · %s٪ · اتقفل' % (tg, sgn((tg / px - 1) * 100))
        else:
            row['status'], ex = 'open', c
            row['comment_ar'] = 'اتنفذ عند %s · قفل %s · %s٪ · لسه مفتوح (وقف %s · هدف %s)' % (
                f3(px), f3(c), sgn((c / px - 1) * 100), f3(stp), f3(tg))
        row['pnl_pct'] = round((ex / px - 1) * 100, 2)
        row['pnl_net_pct'] = round(row['pnl_pct'] - 0.3, 2)
        if ambiguous:
            row['comment_ar'] += ' · ⚠ لمس الوقف والهدف في نفس الشمعة — محسوب على الوقف'
        blk['filled'] += 1
        blk['names'].append(row)
    blk['count'] = len(blk['names'])
    return blk


FEEDBACK_FILE = 'feedback_rules.json'


def build_session_eval(ss, review, log, stats, session):
    """«تقييم الجلسة السابقة»: النتيجة بالأرقام + السياق + القواعد اللي اتغيّرت والرقم اللي فرضها."""
    names = ss.get('names') or []
    filled = [n for n in names if n.get('status') in ('open', 'target', 'stopped')]
    def _r(n, k):
        if n.get(k) is None or not n.get('risk_pct'):
            return None
        return n[k] / n['risk_pct']
    rs_g = [x for x in (_r(n, 'pnl_pct') for n in filled) if x is not None]
    rs_n = [x for x in (_r(n, 'pnl_net_pct') for n in filled) if x is not None]
    r_g = round(sum(rs_g), 3) if rs_g else None
    r_n = round(sum(rs_n), 3) if rs_n else None
    pct_g = round(sum(n['pnl_pct'] for n in filled) / len(filled), 3) if filled else None
    pct_n = round(sum(n['pnl_net_pct'] for n in filled) / len(filled), 3) if filled else None
    closed_now = [n for n in names if n.get('status') in ('target', 'stopped')]
    if r_n is None:
        verdict = 'مفيش صفقة اتنفذت — مفيش فوز ولا خسارة'
    elif r_n > 0:
        verdict = 'فوز'
    else:
        verdict = 'خسارة'
    if r_n is not None and not closed_now:
        verdict += ' — صغيرة وغير محسومة: ولا صفقة اتقفلت، الأرقام تسعير على الإغلاق'
    counts = dict(total=len(names), filled=len(filled),
                  target=sum(1 for n in names if n.get('status') == 'target'),
                  stop=sum(1 for n in names if n.get('status') == 'stopped'),
                  not_filled=sum(1 for n in names if n.get('status') == 'not_filled'),
                  no_data=sum(1 for n in names if n.get('status') == 'no_data'))
    cl = [x['outcome_r'] for x in (review.get('closed') or []) if x.get('outcome_r') is not None]
    last12 = dict(n=len(cl), win=sum(1 for v in cl if v > 0), loss=sum(1 for v in cl if v <= 0),
                  avg_r=round(sum(cl) / len(cl), 3) if cl else None)
    sig = [x for d in (log or []) for x in d.get('signals', [])]
    log30 = dict(sessions=len(log or []), signals=len(sig),
                 target=sum(1 for x in sig if x.get('status') == 'هدف'),
                 stop=sum(1 for x in sig if x.get('status') == 'وقف'),
                 open=sum(1 for x in sig if x.get('status') == 'مفتوح'),
                 time=sum(1 for x in sig if x.get('status') == 'انتهى وقت'))
    full = dict(signals=stats['signals'], win_pct=stats['win_pct'], expectancy_R=stats['expectancy_R'],
                t=stats['t'], per_year=stats['per_year'], periods=stats['periods'])
    fb = []
    for dd in ('.', os.path.dirname(os.path.abspath(__file__))):
        fp = os.path.join(dd, FEEDBACK_FILE)
        if os.path.exists(fp):
            try:
                fb = [x for x in json.load(open(fp, encoding='utf-8')) if x.get('date') == session]
            except Exception:
                fb = []
            break
    ctx = ('آخر ١٢ مقفولة %s فوز/%s خسارة بمتوسط %sR · السجل الكامل %s إشارة بفوز %s٪ و%sR (t=%s)'
           % (ar(last12['win']), ar(last12['loss']), sgn(last12['avg_r'], 3) if last12['avg_r'] is not None else '—',
              anum(full['signals'], 0), anum(full['win_pct'], 1), sgn(full['expectancy_R'], 3), '%.2f' % full['t']))
    return dict(date=session, basis=('كارت الجلسة (%d سهم) · R لكل سهم = (دخول − وقف) ÷ دخول · '
                                     'التكلفة ٠.٣٪ · التسعير على إغلاق الجلسة' % len(names)),
                source=ss.get('source'),
                counts=counts,
                net=dict(r_gross=r_g, r_net=r_n, pct_gross=pct_g, pct_net=pct_n,
                         per_trade_note='R محسوب بمخاطرة كل سهم نفسه، مش ٥٪ مفترضة'),
                verdict_ar=verdict,
                context=dict(last_12=last12, log_30=log30, full=full, context_ar=ctx),
                feedback=fb, rules_changed=len(fb),
                feedback_note_ar=('الجلسة ما غيّرت ولا قاعدة — الخسارة جوه المدى الطبيعي.'
                                  if not fb else 'كل قاعدة اتغيّرت ومعاها الرقم اللي فرضها.'),
                not_attributed_ar=('مراجعة وقف ATR متجدولة ١١ يناير بطلب من المستخدم ٢٨ ديسمبر — '
                                   'مش رد فعل على نتيجة آخر ١٢.'))


EXEC_ORDER = ('liquidity_20d', 'flow', 'close_in_lower_half')


def bucket_lists(P, universe, excl, eac, session, info, qualified, watch):
    """ليستة لكل بَكِت: نفس التصنيف سهم سهم، وكل سبب مرقّم. مفيش سهم بلا تفسير."""
    bmap = {r['ticker']: 'qualified' for r in qualified}
    bmap.update({r['ticker']: 'watch' for r in watch})
    lists = dict(qualified=[], watch=[], no_pattern=[], excluded=[])
    outside = []
    for t in universe:
        nm = ((eac.get(t) or {}).get('name') or '').replace('&amp;', '&')
        f = info.get(t) or {}
        if f.get('skip') == 'exclude':
            outside.append(dict(ticker=t, name=nm, reason_code='exclude.json',
                                reason_ar='مستثنى بقرار المستخدم ٢٨ ديسمبر — مساره شهري مش يومي',
                                asof=f.get('last')))
            continue
        if f.get('skip'):
            code = f['skip']
            txt = {'bars': 'تاريخه أقل من %d شمعة (%d)' % (MINBARS, f.get('bars') or 0),
                   'zero': 'سعر صفر أو ناقص في السلسلة',
                   'history': 'تاريخ غير كافي (محتاج ٢٥٢ + ٢٠)'}[code]
            lists['no_pattern'].append(dict(ticker=t, name=nm, asof=f.get('last'), data_stale=True,
                                            passed_filters=[], failed_filter=code, failed_filters=[code],
                                            reason_ar=txt))
            continue
        passed, failed, why = [], [], []
        if f['to_raw'] >= LIQ:
            passed.append('liquidity_20d ≥ 5M (%.1fM)' % (f['to'] / 1e6))
        else:
            failed.append('liquidity_20d'); why.append('سيولة ٢٠ج %.1fM أقل من ٥M' % (f['to'] / 1e6))
        if f['flow_raw'] is None or f['flow_raw'] >= 1.0:
            passed.append('flow ≥ 1 (%s)' % ('—' if f['flow'] is None else '%.2f' % f['flow']))
        else:
            failed.append('flow'); why.append('flow %.2f أقل من ١' % f['flow'])
        if f['cpos_raw'] is None or f['cpos_raw'] >= 0.50:
            passed.append('close_in_upper_half ≥ 0.50 (%s)' % ('—' if f['cpos'] is None else '%.2f' % f['cpos']))
        else:
            failed.append('close_in_lower_half'); why.append('الإغلاق في %.0f٪ من المدى أقل من ٥٠٪' % (f['cpos'] * 100))
        bucket = bmap.get(t) or ('excluded' if failed else 'no_pattern')
        if bucket == 'qualified':
            passed += ['above_52w_high (+%.2f%%)' % f['to52'], 'volume ≥ 1.5× (%.2f×)' % f['volr']]
            reason = ('قفل %s فوق قمة %s بـ+%s٪ · فوليوم %s× (متوسط ٢٠ شامل الجلسة) · سيولة %sM'
                      % (f3(f['close']), f3(f['hi']), anum(f['to52'], 1), anum(f['volr'], 2), anum(f['to'] / 1e6, 1)))
        elif bucket == 'watch':
            need = (f['hi'] / f['close'] - 1) * 100
            reason = ('بعيد %s٪ تحت القمة · فوليوم %s× (متوسط ٢٠ شامل الجلسة) · محتاج +%s٪ للوصول للمستوى %s'
                      % (anum(abs(f['to52']), 1), anum(f['volr'], 2), anum(need, 1), f3(f['hi'])))
        elif bucket == 'excluded':
            reason = ' · '.join(why)
            if f.get('stale'):
                reason = 'شمعة %s (مش جلسة اليوم) · %s' % (adate(f['last']), reason)
        elif f.get('stale'):
            reason = ('شمعة مش النهاردة: آخر شمعة %s — الجلسة %s · عدّى التنفيذ بس مش متقيّم على شمعة الجلسة'
                      % (adate(f['last']), adate(session)))
        else:
            # الشرطين اللي بيفرقوا في النمط: فوق أعلى إغلاق ٢٥٢ · فوليوم ≥١٫٥×.
            # السبب يتكتب من اللي فشل فعلًا — القالب الثابت كان بيقول العكس لما الفوليوم يعدّي.
            _above = (f.get('to52') or 0) > 0
            _volok = (f.get('volr') or 0) >= 1.5
            _bits = []
            if not _above:
                _bits.append('مش فوق أعلى إغلاق ٢٥٢ (%s) — بعيد %s٪'
                             % (f3(f['hi']), anum(abs(f['to52']), 1)))
            if not _volok:
                _bits.append('فوليوم %s× أقل من ١٫٥× (متوسط ٢٠ شامل الجلسة)' % anum(f['volr'], 2))
            reason = 'عدّى التنفيذ · ' + ' · '.join(_bits) if _bits else 'عدّى التنفيذ · الشرط مش مكتمل'
            f['pattern_failed'] = ([] if _above else ['pattern_above_52w']) + ([] if _volok else ['pattern_volume'])
        _stale = bool(f.get('stale'))
        _ff = (['stale_bar'] + failed) if _stale else failed
        lists[bucket].append(dict(ticker=t, name=nm, bucket=bucket, asof=f.get('last'), data_stale=_stale,
                                  close=f.get('close'), passed_filters=passed,
                                  failed_filter=(_ff[0] if _ff else None),
                                  failed_filters=_ff,
                                  exec_failed_filters=failed,
                                  pattern_failed_filters=f.get('pattern_failed') or [],
                                  reason_ar=reason))
    order = {k: n for n, k in enumerate(EXEC_ORDER)}
    for k in lists:
        lists[k].sort(key=lambda r: (-(r.get('close') or 0)))
    lists['excluded'].sort(key=lambda r: order.get(r.get('failed_filter'), 9))
    return lists, outside


def card_html(out):
    f, stt, q, w = out['funnel'], out['stats'], out['qualified'], out['watch']['items']

    def fill(tpl, rep):
        for k, v in rep.items():
            tpl = tpl.replace(k, v)
        return tpl

    QCARD = """
  <div style="flex:1;background:linear-gradient(180deg,#0b1c2c,#0a1622);border:1px solid #2a4a68;border-radius:12px;padding:8px 13px">
    <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px">
      <div style="font-size:25px;font-weight:800">[[TICK]]</div>
      <div style="font-size:12px;color:#8ba0bd;text-align:left">آخر سعر <b style="color:#eaf1fa">[[CLOSE]]</b><br>[[STAMP]]</div>
    </div>
    <div style="display:flex;gap:7px">
      <div style="flex:1;background:#081422;border:1px solid #1e3350;border-radius:8px;padding:7px 8px"><div style="font-size:10.5px;color:#7cc4f0">دخول</div><div style="font-size:19px;font-weight:800">[[ENTRY]]</div></div>
      <div style="flex:1;background:#081422;border:1px solid #1e3350;border-radius:8px;padding:7px 8px"><div style="font-size:10.5px;color:#7cc4f0">وقف</div><div style="font-size:19px;font-weight:800;color:#fb7185">[[STOP]]</div></div>
      <div style="flex:1;background:#081422;border:1px solid #1e3350;border-radius:8px;padding:7px 8px"><div style="font-size:10.5px;color:#7cc4f0">هدف</div><div style="font-size:19px;font-weight:800;color:#34d399">[[TGT]]</div></div>
    </div>
    <div style="font-size:10.5px;color:#9fb3cc;margin-top:4px;line-height:1.35">لماذا: <b style="color:#eaf1fa">[[WHY]]</b></div>
    <div style="font-size:10.5px;color:#9fb3cc;line-height:1.35">الخطر: <b style="color:#eaf1fa">[[RISKLINE]]</b></div>
    <div style="font-size:10px;color:#8ba0bd;margin-top:1px">متوسط ٢٠ <b style="color:#34d399">+[[SLOPE]]٪</b> · <b style="color:#eaf1fa">[[SHARES]] سهم</b>/١٠٠ ألف ≈ [[VALUE]] ج</div>
  </div>"""

    def qcard(r):
        return fill(QCARD, {
            '[[TICK]]': r['ticker'], '[[CLOSE]]': f3(r['close']),
            '[[STAMP]]': (out.get('price_stamp') or {}).get('label_ar', ''),
            '[[ABOVE]]': ar(round(r['above_level_pct'], 1)).replace('.', '٫'),
            '[[ENTRY]]': f3(r['entry']), '[[STOP]]': f3(r['stop']), '[[TGT]]': f3(r['target']),
            '[[LEVEL]]': f3(r['level']), '[[VOL]]': ar(r['vol_ratio']).replace('.', '٫'),
            '[[SLOPE]]': ar(round(r['ma20_slope_pct'], 1)).replace('.', '٫'),
            '[[TO]]': ar(round(r['turnover20_m'], 1)).replace('.', '٫'),
            '[[RISK]]': ar(round(r['risk_pct'], 1)).replace('.', '٫'),
            '[[WHY]]': r.get('why_line_ar', ''), '[[RISKLINE]]': r.get('risk_line_ar', ''),
            '[[SHARES]]': format(r['position_per_100k_1pct']['shares'], ','),
            '[[VALUE]]': format(r['position_per_100k_1pct']['value_egp'], ',')})

    WROW = """    <tr style="border-top:1px solid #16283d">
      <td style="padding:2px 0"><b style="font-size:15px">[[T]]</b> <span style="font-size:12px;color:#9fb3cc">[[N]]</span></td>
      <td style="text-align:center;font-weight:700;font-size:14.5px" dir="ltr">[[C]]</td>
      <td style="text-align:center;color:#f5a524;font-weight:700" dir="ltr">−[[D]]%</td>
      <td style="text-align:center;font-weight:700" dir="ltr">[[V]]×</td>
      <td style="text-align:left" dir="ltr"><b>[[L]]</b> <span style="color:#9fb3cc;font-size:12px">(+[[ND]]٪)</span></td>
    </tr>"""

    SROW = """    <tr style="border-top:1px solid #16283d">
      <td style="padding:1px 0"><b style="font-size:13px">[[T]]</b> <span style="font-size:10px;color:#8ba0bd">[[N]]</span></td>
      <td style="text-align:center;font-size:10.5px;color:#9fb3cc" dir="ltr">[[PLAN]]</td>
      <td style="text-align:center;font-size:11.5px;font-weight:800;color:[[SC]]">[[SL]]</td>
      <td style="text-align:left;font-size:9.5px;color:#8ba0bd">[[CM]]</td>
    </tr>"""

    qcards = '\n'.join(qcard(r) for r in q[:2]) or '<div style="flex:1;color:#9fb3cc;font-size:15px">مفيش سهم مؤهل النهاردة.</div>'
    wrows = '\n'.join(fill(WROW, {
        '[[T]]': r['ticker'], '[[N]]': r['name'] or '', '[[C]]': f3(r['close']),
        '[[D]]': anum(abs(r['to52_pct']), 1),
        '[[V]]': anum(r['vol_ratio'], 2), '[[L]]': f3(r['level']),
        '[[ND]]': anum(r['need_pct'], 1)}) for r in w)
    ss = out.get('session_stocks') or {}
    srows = ''
    for r in ss.get('names') or []:
        def _v(x):
            return f3(x) if isinstance(x, (int, float)) else '—'
        srows += fill(SROW, {
            '[[T]]': r['ticker'], '[[N]]': (r.get('name') or '')[:22],
            '[[PLAN]]': '%s / %s / %s' % (_v(r.get('entry')), _v(r.get('stop')), _v(r.get('target'))),
            '[[SL]]': SESS_STATUS.get(r['status'], r['status']),
            '[[SC]]': SESS_COLOR.get(r['status'], '#c9d8ea'),
            '[[CM]]': r.get('comment_ar') or ''})
    ssum = ' · '.join(x for x in [
        ('%s اتنفذوا' % ar(ss.get('filled', 0))) if ss.get('filled') else '',
        ('%s ما اتنفذوش' % ar(ss.get('not_filled', 0))) if ss.get('not_filled') else '',
        ('%s بلا بيانات' % ar(ss.get('no_data', 0))) if ss.get('no_data') else ''] if x) or 'مفيش أسهم'
    sess_block = ''
    if ss.get('count'):
        sess_block = """<div style="background:linear-gradient(180deg,#0b1c2c,#0a1622);border:1px solid #2a4a68;border-radius:12px;padding:6px 14px;margin-bottom:6px">
  <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:1px">
    <div style="font-size:15px;color:#5eb8ff;font-weight:700">أسهم جلسة اليوم — [[SDATE]]</div>
    <div style="font-size:11px;color:#8ba0bd">[[SSUM]]</div>
  </div>
  <table style="width:100%;border-collapse:collapse;font-size:14px">
[[SROWS]]
  </table>
</div>

"""
    _t = out.get('target') or {}
    late_note = ''
    if _t.get('target_session_stale'):
        late_note = ('<div style="background:#3a1520;border:1px solid #7f1d3a;border-radius:10px;'
                     'padding:5px 14px;margin-bottom:5px;font-size:12px;color:#fca5b5;font-weight:700">'
                     '⚠ البيانات متأخرة — الجلسة المستهدفة %s عدّت من %s جلسة · الأرقام على إغلاق %s</div>'
                     % (adate(_t['target_session']), anum(_t['sessions_late'], 0), adate(_t['bar_date'])))
    excl_note = ''
    if out['watch']['excluded']:
        def short(e):
            r = e['reason']
            if 'exclude' in r: return '%s ممنوع' % e['ticker']
            if 'آخر شمعة' in r: return '%s شمعته ناقصة' % e['ticker']
            if 'شمعة' in r: return '%s تاريخه قصير' % e['ticker']
            return '%s مستبعد' % e['ticker']
        excl_note = '<div style="font-size:10.5px;color:#8ba0bd;margin-top:5px">مش في الليستة: %s</div>' % ' · '.join(
            short(e) for e in out['watch']['excluded'][:3])
    per_txt = ' · '.join('<b>%+.2f</b>' % v for v in stt['periods'].values())
    prof_txt = ' · '.join('%s <b>%s٪</b> / <b>%+.3fR</b> (%s النهاردة)' % (
        pr['name_ar'], anum(pr['stats']['win_pct'], 1), pr['stats']['expectancy_R'], ar(pr['count']))
        for pr in out['profiles'])
    title = ('سهمين فوق قمتهم السنوية' if len(q) >= 2
             else ('سهم فوق قمته السنوية' if len(q) == 1 else 'مفيش سهم فوق قمته'))

    tpl = """<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><style>
*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1080px;overflow:hidden}
body{background:#070c17;color:#eaf1fa;font-family:"Noto Naskh Arabic","DejaVu Sans",sans-serif;padding:10px 26px 4px;display:flex;flex-direction:column;
background-image:radial-gradient(700px 420px at 84% 0%,rgba(56,120,255,.13),transparent 70%),radial-gradient(600px 400px at 6% 100%,rgba(52,211,153,.09),transparent 70%)}
.top{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:6px;gap:12px}
.kick{font-size:13.5px;color:#7cc4f0;font-weight:700;letter-spacing:.6px;margin-bottom:4px}
h1{font-size:26px;font-weight:800;line-height:1.2}
h1 b{color:#34d399}
.sub{font-size:12.5px;color:#8ba0bd;margin-top:3px}
.dots{display:flex;gap:8px;padding-top:8px}.dots i{width:12px;height:12px;border-radius:50%;display:block}
.dots i:nth-child(1){background:#ef4444}.dots i:nth-child(2){background:#f5a524}.dots i:nth-child(3){background:#34d399}
.fun{background:linear-gradient(180deg,#0b1c2c,#0a1622);border:1px solid #2a4a68;border-radius:14px;padding:7px 18px;margin-bottom:5px}
.fun h3{font-size:13px;color:#5eb8ff;font-weight:700;margin-bottom:3px}
.row{display:flex;align-items:center;gap:14px;margin-bottom:3px}
.row .lab{width:200px;font-size:16px;color:#c9d8ea;font-weight:600;flex:0 0 200px}
.row .track{flex:1;height:23px;background:#081422;border:1px solid #1e3350;border-radius:10px;position:relative;overflow:hidden}
.row .fill{height:100%;border-radius:9px}
.f1{width:100%;background:linear-gradient(90deg,#1d4ed8,#3b82f6)}
.f2{background:linear-gradient(90deg,#0f766e,#34d399)}
.row .num{width:88px;flex:0 0 88px;font-size:26px;font-weight:800;font-variant-numeric:tabular-nums;text-align:left}
.n1{color:#93c5fd}.n2{color:#34d399}
.x{background:#0b1727;border:1px solid #1e3350;border-radius:12px;padding:4px 16px;margin-bottom:5px}
.x p{font-size:12.5px;color:#b8c9dd;line-height:1.3}.x p b{color:#eaf1fa}
.close{margin-top:auto;background:#0b1727;border:1px solid #1e3350;border-radius:11px;padding:3px 12px 1px;font-size:10.5px;color:#93a8c4;line-height:1.55}
.close b{color:#f5a524}
.brand{text-align:left;font-size:10px;color:#46587a;letter-spacing:.8px;margin-top:3px;font-weight:600}
</style></head><body>
<div class="top"><div><div class="kick">مرشحي جلسة [[TS]] · بيبو v9.9</div>
<h1>[[TITLE]] <b>بفوليوم عالي</b></h1>
<div class="sub">شرط واحد مؤهل · أسعار إغلاق [[BAR]] · الدخول على الإغلاق</div></div>
<div class="dots"><i></i><i></i><i></i></div></div>

[[LATE]]
<div class="fun">
  <h3>القمع بالأرقام — النهاردة</h3>
  <div class="row"><div class="lab">أسهم في السوق</div><div class="track"><div class="fill f1"></div></div><div class="num n1">[[UNIV]]</div></div>
  <div class="row"><div class="lab">عدّوا فلاتر التنفيذ</div><div class="track"><div class="fill f2" style="width:[[PW]]%"></div></div><div class="num n2">[[PASS]]</div></div>
  <div class="row" style="margin-bottom:0"><div class="lab">حقّقوا شرط النمط</div><div class="track"><div class="fill" style="width:[[QW]]%;background:linear-gradient(90deg,#0f766e,#34d399)"></div></div><div class="num n2">[[QUAL]]</div></div>
</div>

<div style="display:flex;gap:10px;margin-bottom:7px">
[[QCARDS]]
</div>

[[SESSBLOCK]]

<div style="background:linear-gradient(180deg,#0b1c2c,#0a1622);border:1px solid #2a4a68;border-radius:12px;padding:9px 16px;margin-bottom:7px">
  <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:6px">
    <div style="font-size:15px;color:#5eb8ff;font-weight:700">تحت المراقبة — أقرب [[WN]] للشرط</div>
    <div style="font-size:11px;color:#8ba0bd">عدّوا فلتر التنفيذ · فوليوم ≥١× متوسط ٢٠ شامل الجلسة · ≤١٥٪ تحت القمة · مرتّبين بالأقرب</div>
  </div>
  <table style="width:100%;border-collapse:collapse;font-size:13.5px">
    <tr style="color:#7cc4f0;font-size:11.5px;line-height:1.15">
      <td style="padding:0 0 3px">السهم</td><td style="text-align:center;padding-bottom:3px">الإغلاق</td><td style="text-align:center;padding-bottom:3px">من القمة</td><td style="text-align:center;padding-bottom:3px">الفوليوم</td><td style="text-align:left;padding-bottom:3px">المستوى المطلوب</td>
    </tr>
[[WROWS]]
  </table>
  [[EXCL]]
</div>

<div class="x">
  <p><b style="color:#5eb8ff">باكتيست</b> — <b>[[SIG]] إشارة</b> على [[YEARS]] سنين: فوز <b>[[WIN]]٪</b> · توقع <b>[[EXP]]R</b> · <b>[[PY]]</b>/سنة · t=<b>[[TT]]</b> · الفترات ([[PER]])<br>
  <span style="font-size:12.5px;color:#8ba0bd">كسر ٥٢ أسبوع + فلاتر التنفيذ · وقف ٥٪ · هدف 2R · خروج ١٥ جلسة · بيخرج لو قفل <b style="color:#cfe0f0">تحت الوقف</b> أو الفوليوم نزل تحت <b style="color:#cfe0f0">١.٥×</b> قبل التأكيد</span></p>
  <p style="margin-top:4px"><b style="color:#f5a524">السجل الحي</b> — <b>[[LIVE_N]] صفقة مقفولة</b> + [[LIVE_O]] مفتوحة (من [[LIVE_D]]): فوز <b>[[LIVE_W]]٪</b> · <b>[[LIVE_R]]R</b> — ده رقمك إنت، مش الباكتيست<br>
  <span style="font-size:12.5px;color:#8ba0bd">نفس الفترة في الباكتيست: [[SAME_N]] إشارة · [[SAME_W]]٪ · [[SAME_R]]R — المحرك مش بايظ، الأربع شهور دي هي الضعيفة</span></p>
</div>

<div class="close">الأرقام دي مش توصية بيع ولا شراء — شرط مرشّح للمراجعة، والدخول بيحتاج تأكيد على شاندر.<br>
<span style="font-size:11.5px;color:#7f93b0">كل الأرقام على قاعدة <b style="color:#f5a524">دخول الإغلاق</b> — نفس الموقع ونفس التقرير · تحديث آلي من نفس المصدر.</span>
<div class="brand" id="bbrand">بيبو v9.9 · قالب موحّد</div></div>
</body></html>"""
    L = out.get('live_record') or {}
    SW = L.get('same') or {}
    return fill(tpl, {
        '[[TS]]': adate(out['target_session']), '[[BAR]]': adate(out['bar_date']),
        '[[TITLE]]': title, '[[DATE]]': adate(out['date']),
        '[[UNIV]]': ar(f['universe']),
        '[[PW]]': str(int(100 * f['passed_exec'] / max(1, f['universe']))),
        '[[PASS]]': ar(f['passed_exec']),
        '[[QW]]': '%.1f' % (100.0 * f['qualified'] / max(1, f['universe'])),
        '[[QUAL]]': ar(f['qualified']), '[[QCARDS]]': qcards,
        '[[WN]]': ar(len(w)), '[[WROWS]]': wrows, '[[EXCL]]': excl_note,
        '[[LATE]]': late_note, '[[SESSBLOCK]]': sess_block, '[[SROWS]]': srows, '[[SSUM]]': ssum,
        '[[SDATE]]': adate(ss.get('date') or out['date']), '[[SSRC]]': ss.get('source') or '',
        '[[SIG]]': format(stt['signals'], ','), '[[YEARS]]': ar(stt['years']),
        '[[WIN]]': ar(stt['win_pct']).replace('.', '٫'),
        '[[EXP]]': '%+.3f' % stt['expectancy_R'], '[[PY]]': ar(stt['per_year']),
        '[[TT]]': '%.2f' % stt['t'], '[[PER]]': per_txt, '[[PROFS]]': prof_txt,
        '[[LIVE_N]]': ar(L.get('n') or 0), '[[LIVE_O]]': ar(L.get('open') or 0),
        '[[LIVE_D]]': (adate(L['first']) if L.get('first') else '—'),
        '[[LIVE_W]]': (anum(L['win_pct'], 1) if L.get('win_pct') is not None else '—'),
        '[[LIVE_R]]': (anums(L.get('R')) if L.get('R') is not None else '—'),
        '[[SAME_N]]': (ar(SW['signals']) if SW else '—'),
        '[[SAME_W]]': (anum(SW['win_pct'], 1) if SW else '—'),
        '[[SAME_R]]': (anums(SW.get('expectancy_R')) if SW else '—')})


def build(prices_path='prices6.json', outdir='.'):
    base, P, universe, excl, eac, off_files, covered, longer, appended = load_inputs(prices_path)
    session = session_date(P)
    SESSION_HOLDER[0] = session
    from datetime import datetime as _dt
    _now = _dt.now()
    _hm = _now.hour * 60 + _now.minute
    _in_sess = _now.weekday() not in (4, 5) and (10 * 60 <= _hm <= 14 * 60 + 30)
    # وقت الاقتباس = وقت السعر نفسه (إغلاق الجلسة ١٤:٣٠)، مش وقت ما المولّد شاف الرقم.
    _today = _now.date().isoformat()
    _q_at = session + 'T14:30:00+02:00'
    if _in_sess and session == _today:
        _kind, _label = 'live', 'لحظي %s' % _clock(_now)
    elif session == _today:
        _kind, _label = 'close', 'إغلاق %s · ١٤:٣٠' % adate(session)
    else:
        _kind = 'close'
        _label = 'إغلاق %s · ١٤:٣٠%s' % (adate(session), ' — مش سعر لحظي' if _in_sess else '')
    _ts = next_session(session)
    _late = sessions_between(_ts, _now.date().isoformat())
    tgt_meta = dict(target_session=_ts, bar_date=session,
               target_session_label_ar='مرشحي جلسة %s' % adate(_ts),
               bar_date_label_ar='أسعار إغلاق %s' % adate(session),
               target_session_stale=bool(_late > 0), sessions_late=_late,
               rule_ar='الجلسة المستهدفة = أول جلسة تداول (أحد–خميس) بعد شمعة الإغلاق — محسوبة مش مكتوبة')
    stamp = dict(asof=session, quote_at=_q_at, quote_time='14:30', kind=_kind, label_ar=_label,
                 generated_at=_now.isoformat(timespec='seconds'), in_session=_in_sess,
                 rule_ar='وقت السعر هو وقته هو (١٤:٣٠ إغلاق الجلسة) — مش وقت ما الشغل شاف الرقم')
    ev = evaluate(P, universe, excl, eac, session)
    legacy = {}
    _dirs = [os.path.dirname(os.path.abspath(prices_path)), outdir, os.path.dirname(os.path.abspath(__file__))]
    for cand in ('card29.json_rows.json', 'card_prev.json'):
        lp = next((os.path.join(dd, cand) for dd in _dirs if os.path.exists(os.path.join(dd, cand))), None)
        if lp:
            try:
                rows = json.load(open(lp, encoding='utf-8'))
                d = rows[0].get('date') if rows and isinstance(rows[0], dict) and rows[0].get('date') else None
                d = d or os.environ.get('LEGACY_DATE') or ('2026-12-29' if '29' in cand else None)
                if d:
                    legacy[d] = {r['t']: dict(entry=r.get('entry'), stop=r.get('stop'), target=r.get('target'),
                                              risk=r.get('risk'), source=cand) for r in rows}
            except Exception:
                pass
            break
    profs = []
    base_trades = None
    for pr in PROFILES:
        sig = scan(P, universe, pr['vol_min'], pr['liq_min'], pr['above_max'])
        st_ = profile_stats(sig, pr['target_R'], pr['id'], keep=(pr['id'] == 'base_2r'))
        if pr['id'] == 'base_2r':
            base_trades = st_.pop('_trades')
        # إشارات النهاردة لنفس الإعداد
        today = [r for r in ev['qualified']
                 if r['vol_ratio'] >= pr['vol_min'] and r['turnover20_m'] >= pr['liq_min'] / 1e6
                 and (pr['above_max'] is None or r['above_level_pct'] <= pr['above_max'])]
        sigs = []
        for r in today:
            stop_raw = r['close'] * 0.95
            tgt = rp(r['close'] + pr['target_R'] * (r['close'] - stop_raw))
            sigs.append(dict(ticker=r['ticker'], name=r['name'], close=r['close'], entry=r['close'],
                             stop=rp(stop_raw), target=tgt, why=r['why']))
        profs.append(dict(id=pr['id'], name_ar=pr['name_ar'], filter=pr['filter_ar'],
                          target_R=pr['target_R'], stop_pct=5.0, stats=st_,
                          signals=sigs, count=len(sigs),
                          last_signal=st_['last_signal'] if not sigs else sigs and st_['last_signal'],
                          caveat_ar=pr['caveat_ar']))
    _sig_all = scan(P, universe)
    stt = dict(profile_stats(_sig_all, 2.0, 'base_2r'))
    stt.pop('_trades', None)
    stt['basis'] = 'عائد خام بعد تكلفة 0.3٪ · R = 5٪ من سعر الدخول · دخول على إغلاق الإشارة'
    stt['years'] = 9
    for _r in ev['qualified']:
        _b = P.get(_r['ticker']) or []
        _i = len(_b) - 1
        _en = _r['entry']
        # المقاومة = أعلى قمة سابقة (هاي) في ٢٥٢ جلسة **من غير شمعة النهاردة**.
        # ليه مش «أقرب قمة»: في اختراق قمة سنوية، أقرب قمة بتبقى غالبًا فتلة الشمعة اللي قبل الإشارة
        # (نفس موجة الصعود) — مش عرض بيع فوق السهم. الرقم الوحيد اللي ليه معنى هو أعلى قمة سابقة.
        _prior = [x[2] for x in _b[max(0, _i - 252):_i] if x[2]]
        _hi = max(_prior) if _prior else None
        _r['high252'] = _hi
        _r['invalidation_level'] = _r['level']
        _r['invalidation_rule_ar'] = 'يقفل تحت %s (مستوى الاختراق) — الشرط اللي بقى مش متحقق' % f3(_r['level'])
        _r['resistance'] = _hi if (_hi is not None and _hi > _en * 1.0001) else None
        _r['resistance_pct'] = (round((_hi / _en - 1) * 100, 2)
                                if _r['resistance'] is not None else None)
        _r['why_line_ar'] = 'كسر %s (+%s٪) · فوليوم %s× متوسط ٢٠ شامل الجلسة · سيولة %s مليون' % (
            f3(_r['level']), anum(_r['above_level_pct'], 1), anum(_r['vol_ratio'], 2), anum(_r['turnover20_m'], 1))
        if _r['resistance'] is not None:
            _r['risk_line_ar'] = 'وقف −5.0٪ · أعلى قمة سابقة %s (+%s٪) · يبطل لو قفل تحت %s' % (
                f3(_hi), anum(_r['resistance_pct'], 1), f3(_r['level']))
        else:
            _r['risk_line_ar'] = 'وقف −5.0٪ · مفيش قمة سابقة فوق الدخول (أعلى قمة ٢٥٢ %s) · يبطل لو قفل تحت %s' % (
                f3(_hi) if _hi is not None else '—', f3(_r['level']))
        _r['last_price'] = _r['close']
        _r['last_price_at'] = stamp['quote_at']          # وقت السعر نفسه
        _r['last_price_generated_at'] = stamp['generated_at']  # وقت الالتقاط (للتشخيص بس)
        _r['last_price_kind'] = stamp['kind']
        _r['last_price_label_ar'] = stamp['label_ar']
    _log = build_log(P, universe, eac, n_sessions=30, legacy=legacy)
    # ---- السجل الحي: كل رقم بمرجعه (قاعدة واحدة لكل سطر) ----
    _live = [s for e in _log for s in e['signals'] if s.get('outcome_r') is not None]
    _live_open = sum(1 for e in _log for s in e['signals'] if s.get('status') == 'مفتوح')
    _ldates = [e['date'] for e in _log for s in e['signals']]
    _live_first = min(_ldates) if _ldates else session
    _live_win = (100.0 * sum(1 for s in _live if s['outcome_r'] > 0) / len(_live)) if _live else None
    _live_R = (sum(s['outcome_r'] for s in _live) / len(_live)) if _live else None
    try:
        _same = profile_stats([s for s in _sig_all if _live_first <= s['d'] <= session], 2.0, 'same_window')
        _same.pop('_trades', None)
    except SystemExit:
        _same = None
    out = dict(
        date=session, bar_date=session, session=_ts, target_session=_ts,
        target=tgt_meta, engine='v9.9',
        price_stamp=stamp,
        funnel=dict(universe=len(universe), passed_exec=ev['passed_exec'], qualified=len(ev['qualified']),
                    outside_universe=len(ev['classification']['outside_lists']),
                    classified=ev['classification']['total'],
                    with_today_bar=sum(1 for t in universe
                                       if (P.get(t) or [[None]])[-1][0] == session),
                    reconciliation_ar=('السوق %d سهم · مستثنى بقرارك %d (%s) · داخل التصنيف %d = %d + %d + %d + %d'
                                       % (len(universe), len(ev['classification']['outside_lists']),
                                          ' · '.join(x['ticker'] for x in ev['classification']['outside_lists']) or '—',
                                          ev['classification']['total'],
                                          ev['classification']['qualified'],
                                          ev['classification']['watch'],
                                          ev['classification']['no_pattern'],
                                          ev['classification']['blocked']))),
        classification=dict(
            total=ev['classification']['total'],
            qualified=dict(count=ev['classification']['qualified'],
                           rule='نمط «اختراق قمة 52 أسبوع بفوليوم 1.5×»: إغلاق > أعلى إغلاق في ٢٥٢ جلسة + فوليوم ≥1.5× متوسط 20 + سيولة 20ج ≥5M + flow ≥1 + الإغلاق في أعلى نصف المدى ≥0.50'),
            watch=dict(count=ev['classification']['watch'],
                       rule='عدّى فلاتر التنفيذ + فوليوم ≥1× متوسط 20 + ≤15٪ تحت قمة 52 — نفس ليستة watch.items، مش رقم تاني'),
            no_pattern=dict(count=ev['classification']['no_pattern'],
                            rule='عدّى فلاتر التنفيذ بس مفيش نمط مؤهل النهاردة ومش في المراقبة'),
            excluded=dict(count=ev['classification']['blocked'],
                          rule='فشل في فلتر تنفيذ واحد على الأقل: سيولة 20ج <5M · flow <1 · الإغلاق في النصف السفلي من المدى',
                          alias_note='كان اسمه blocked قبل v9.9 — اسم واحد للمعنى من غير مرادف'),
            lists=ev['classification']['lists'],
            outside_lists=ev['classification']['outside_lists'],
            note='«قرب» و«لم يطابق» مش موجودين في الكود — مش بنعرضهم. القرب من متوسط ٢٠ اللي في states.py مش معروض للمستخدم: النموذج قاسه −0.25R بـt=−6.71.'),
        stats=stt,
        live_record=dict(n=len(_live), open=_live_open, first=_live_first, win_pct=_live_win, R=_live_R,
                         same=({k: _same[k] for k in ('signals', 'win_pct', 'expectancy_R')} if _same else None)),
        profiles=profs,
        session_stocks=build_session_stocks(P, session, eac, outdir),
        review=build_review(base_trades or [], P, session, eac, today_signals=ev['qualified']),
        log=_log,
        qualified=[{k: r[k] for k in ('ticker', 'name', 'sector', 'asof', 'close', 'entry', 'stop', 'target',
                                      'risk_pct', 'level', 'above_level_pct', 'vol_ratio',
                                      'ma20_slope_pct', 'turnover20_m', 'bars',
                                      'position_per_100k_1pct', 'why',
                                      'resistance', 'resistance_pct', 'high252', 'invalidation_level',
                                      'invalidation_rule_ar', 'why_line_ar', 'risk_line_ar',
                                      'last_price', 'last_price_at', 'last_price_kind',
                                      'last_price_label_ar', 'last_price_generated_at')} for r in ev['qualified']],
        watch=dict(
            rule=('عدّى فلتر التنفيذ (سيولة 20ج ≥5M · بلا جلسة صفرية · flow ≥1 · إغلاق في أعلى نصف المدى)'
                  ' + فوليوم ≥1× متوسط 20 + بعيد عن قمة 52 ≤15% + مش في exclude + مش من المرشحين المؤهلين'
                  ' — مرتّب بالمسافة من القمة تصاعديًا'),
            rule_note='العدد متغيّر بالقاعدة — مش رقم ثابت، وبيطلع من البيانات كل جلسة',
            volume_rule='فوليوم ×متوسط = فوليوم الجلسة ÷ متوسط ٢٠ جلسة شامل الجلسة نفسها — التعريف الوحيد المستخدم في الكارت والتصنيف والفحص',
            count=len(ev['watch']),
            items=[{k: r[k] for k in ('rank', 'ticker', 'name', 'sector', 'close', 'high52', 'to52_pct',
                                      'vol_ratio', 'ma20_slope_pct', 'level', 'need_pct',
                                      'turnover20_m', 'flow', 'asof')} for r in ev['watch']],
            excluded=ev['excluded']),
        field_notes=dict(
            level='أعلى إغلاق في آخر ٢٥٢ جلسة قبل اليوم — نفس الرقم اللي الفلتر بيقارن بيه',
            above_level_pct='(الإغلاق ÷ level − ١) × ١٠٠ — شرط النمط ≥ ٠',
            vol_ratio='فوليوم اليوم ÷ متوسط ٢٠ جلسة — شرط النمط ≥ ١.٥',
            to52_pct='للمراقبة: المسافة تحت القمة (سالبة) · need_pct = الحركة المطلوبة للوصول',
            why='نص جاهز للعرض مبني على نفس الحقول — مش حساب تاني'),
        inputs=dict(prices=prices_path, official_files=off_files, official_covered=covered,
                    longer_series_used=len(longer), last_bar_appended=appended,
                    universe_file=len(base), eac=bool(eac)),
        notes='الدخول على إغلاق الإشارة (قاعدة موحّدة ٢٩ ديسمبر). مفيش أرقام غير مقاسة.')
    out['session_stocks']['price_stamp'] = stamp
    out['session_eval'] = build_session_eval(out['session_stocks'], out['review'], out['log'], stt, session)
    cl = out['classification']
    tot = (cl['qualified']['count'] + cl['watch']['count'] + cl['no_pattern']['count'] + cl['excluded']['count'])
    if tot != cl['total']:
        die('مجموع التصنيف %d لا يساوي عدد العالم %d — التصنيف مش مغطّي كل الأسهم' % (tot, cl['total']))
    # فحص الليستات: كل ليستة بطول رقمها، والمجموع = عدد العالم، والخارج بالاسم
    for _k in ('qualified', 'watch', 'no_pattern', 'excluded'):
        if len(cl['lists'][_k]) != cl[_k]['count']:
            die('ليستة %s طولها %d ورقمها %d' % (_k, len(cl['lists'][_k]), cl[_k]['count']))
    _sum = sum(len(cl['lists'][_k]) for _k in ('qualified', 'watch', 'no_pattern', 'excluded'))
    if _sum != cl['total']:
        die('مجموع الليستات %d ≠ %d' % (_sum, cl['total']))
    _stale_in = [e['ticker'] for k in ('qualified', 'watch') for e in cl['lists'][k] if e.get('data_stale')]
    if _stale_in:
        die('سهم بشمعة مش النهاردة دخل مؤهل/مراقبة: %s' % ', '.join(_stale_in))
    if _sum + len(cl['outside_lists']) != len(universe):
        die('ليستات %d + خارج %d ≠ سوق %d' % (_sum, len(cl['outside_lists']), len(universe)))
    if cl['watch']['count'] != out['watch']['count']:
        die('عدد watch في التصنيف لا يساوي طول ليستة watch')
    os.makedirs(outdir, exist_ok=True)
    jp = os.path.join(outdir, 'card_rows.json')
    hp = os.path.join(outdir, 'card_%s.html' % session)
    json.dump(out, open(jp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    # الملف المدموج — states.py وبيبو ياخدوا منه، مصدر واحد للأسعار كمان
    mp = os.path.join(outdir, 'prices_merged.json')
    json.dump(P, open(mp, 'w'), ensure_ascii=False)
    # أرشيف الكارت: الجلسة الجاية بتقرا منه «أسهم جلسة اليوم» — مفيش كتابة يدوية
    cd = os.path.join(outdir, CARD_DIR)
    os.makedirs(cd, exist_ok=True)
    json.dump(dict(generated_from=session, for_session=out['session'],
                   picks=[{k: r[k] for k in ('ticker', 'name', 'entry', 'stop', 'target')}
                          for r in out['qualified']]),
              open(os.path.join(cd, out['session'] + '.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    open(hp, 'w', encoding='utf-8').write(card_html(out))
    print('كتبت %s و %s و %s' % (jp, hp, os.path.join(outdir, 'prices_merged.json')))
    print('جلسة %s · قمع %d→%d→%d · مراقبة %d · قياس %d إشارة · توقع %+.3fR'
          % (session, out['funnel']['universe'], out['funnel']['passed_exec'],
             out['funnel']['qualified'], out['watch']['count'], stt['signals'], stt['expectancy_R']))
    print('تصنيف: مؤهل %d · مراقبة %d · بلا نمط %d · مستبعد %d = %d'
          % (cl['qualified']['count'], cl['watch']['count'], cl['no_pattern']['count'],
             cl['excluded']['count'], cl['total']))
    return out, hp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prices', default='prices6.json')
    ap.add_argument('--outdir', default='.')
    ap.add_argument('--render', action='store_true')
    ap.add_argument('--renderer', default='render2.py')
    a = ap.parse_args()
    out, hp = build(a.prices, a.outdir)
    if a.render:
        if not os.path.exists(a.renderer):
            print('WARN: الريندرر مش موجود (%s) — الـHTML جاهز بس' % a.renderer, file=sys.stderr)
        else:
            png = os.path.join(a.outdir, 'card_%s.png' % out['date'])
            subprocess.run([sys.executable, a.renderer, hp, png], check=False)
    if FAILS:
        print('FAIL — حقول ناقصة (مفيش قيم مخترعة):', file=sys.stderr)
        for f in FAILS:
            print('  - ' + f, file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
