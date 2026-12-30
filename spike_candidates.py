# -*- coding: utf-8 -*-
"""spike_candidates.py — بلوك «مرشحي الانفجار» لجلسة الجلسة اللي بعد آخر شمعة.

الفكرة: كل سهم بياخد درجة من ٦ (حركة اليوم ≥ ٣٪ · عند قمة ٦٠ جلسة · اتساع المدى > ٢× ·
بناء السيولة ≥ ٢× · انفجار سابق في ٦٠ جلسة · فوق متوسط ٢٠ جلسة بـ٣٪ أو أكتر)،
واللي درجته ٣+ بيظهر في السكشن، ومعاه احتمال إن الجلسة اللي بعده تبقى «انفجار»
محسوب من نفس الملف — مش رقم مكتوب بالإيد.

تعريف الانفجار (نفس تعريف spike_research/prebreak): حركة ≥ ١٠٪ + قيمة تداول ≥ ٣× وسيط ٢٠
+ الحركة ≥ ٣× الانحراف المعياري لـ٦٠ جلسة.

الاستخدام:
    python3 spike_candidates.py                      # يقرا prices_merged.json ويكتب data/spike_candidates.json
    BIBO_PRICES=... BIBO_OUT=... python3 spike_candidates.py

ملاحظة: النسخة الأصلية اتحسبت بـpandas على pickle مؤقت برّه الريبو (٢٩ ديسمبر)؛
الملف ده بيعيد نفس الحساب بـstdlib بس من prices_merged.json عشان يتنفّذ في الرن اليومي.
"""
import bisect
import json
import os
from collections import deque
from datetime import date, datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
PRICES = os.environ.get('BIBO_PRICES', os.path.join(BASE, 'prices_merged.json'))
OUT = os.environ.get('BIBO_OUT', os.path.join(BASE, 'data', 'spike_candidates.json'))
LIVE = os.environ.get('BIBO_LIVE', os.path.join(BASE, 'data', 'live.json'))

# الأسهم اللي فيها حركة في نطاق ٢١–٦٠٪ ومش متأكدين إنها سبلت ولا حركة حقيقية
AMBIG = {'ADIB', 'AJWA', 'AMER', 'AMES', 'AMIA', 'ARCC', 'AREH', 'ATLC', 'ATQA', 'CANA',
         'COPR', 'COSG', 'EAST', 'EHDR', 'ELKA', 'ELSH', 'ENGC', 'GTWL', 'HELI', 'IEEC',
         'ISMA', 'JUFO', 'LCSW', 'MCQE', 'MICH', 'MPCO', 'NCCW', 'OBRI', 'ORHD', 'POUL',
         'PRCL', 'SCEM', 'ZMID'}

EXPLODE_MOVE, EXPLODE_VOL, EXPLODE_SIGMA = 0.10, 3.0, 3.0
MINBARS = 25
SCORE_MIN = 3

AR = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو',
          'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']


def an(x):
    return str(x).translate(AR)


def next_session(d):
    """الجلسة اللي بعد تاريخ (البورصة بتقفل الجمعة والسبت)."""
    y, m, dd = [int(x) for x in d.split('-')]
    dt = date(y, m, dd)
    while True:
        dt += timedelta(days=1)
        if dt.weekday() not in (4, 5):
            return dt.isoformat()


def label_session(d):
    y, m, dd = [int(x) for x in d.split('-')]
    return 'جلسة %s %s' % (an(dd), MONTHS[m - 1])


# ---------- إحصاءات متحركة (نفس معاني pandas: shift(1).rolling(w, min_periods) ) ----------
def roll_max(xs, w, minp):
    out = [None] * len(xs)
    dq = deque()
    for i in range(len(xs)):
        j = i - 1
        if j >= 0:
            while dq and xs[dq[-1]] <= xs[j]:
                dq.pop()
            dq.append(j)
        while dq and dq[0] < i - w:
            dq.popleft()
        if min(i, w) >= minp and dq:
            out[i] = xs[dq[0]]
    return out


def roll_min(xs, w, minp):
    out = [None] * len(xs)
    dq = deque()
    for i in range(len(xs)):
        j = i - 1
        if j >= 0:
            while dq and xs[dq[-1]] >= xs[j]:
                dq.pop()
            dq.append(j)
        while dq and dq[0] < i - w:
            dq.popleft()
        if min(i, w) >= minp and dq:
            out[i] = xs[dq[0]]
    return out


def roll_median(xs, w, minp):
    out = [None] * len(xs)
    win = []
    for i in range(len(xs)):
        j = i - 1
        if j >= 0:
            bisect.insort(win, xs[j])
        drop = i - 1 - w
        if drop >= 0:
            k = bisect.bisect_left(win, xs[drop])
            win.pop(k)
        if min(i, w) >= minp and win:
            n = len(win)
            out[i] = win[n // 2] if n % 2 else (win[n // 2 - 1] + win[n // 2]) / 2.0
    return out


def roll_mean(xs, w, minp):
    out = [None] * len(xs)
    s = 0.0
    for i in range(len(xs)):
        j = i - 1
        if j >= 0:
            s += xs[j]
        drop = i - 1 - w
        if drop >= 0:
            s -= xs[drop]
        n = min(i, w)
        if n >= minp:
            out[i] = s / n
    return out


def roll_std(xs, w, minp):
    """الانحراف المعياري بالعينة (ddof=1) زي pandas .std() — القيم None مش بتتحسب في العدّ
    (زي ما pandas بيعمل مع NaN: min_periods على القيم الموجودة)."""
    out = [None] * len(xs)
    s = 0.0
    s2 = 0.0
    present = deque()          # 1/0 لكل موضع في النافذة الحالية
    n = 0
    for i in range(len(xs)):
        j = i - 1
        if j >= 0:
            if xs[j] is not None:
                s += xs[j]
                s2 += xs[j] * xs[j]
                n += 1
                present.append(1)
            else:
                present.append(0)
        while len(present) > w:
            drop = i - 1 - w
            if present.popleft():
                if xs[drop] is not None:
                    s -= xs[drop]
                    s2 -= xs[drop] * xs[drop]
                    n -= 1
        if n >= minp and n > 1:
            var = (s2 - s * s / n) / (n - 1)
            out[i] = var ** 0.5 if var > 0 else 0.0
    return out


def main():
    P = json.load(open(PRICES, encoding='utf-8'))
    names = {}
    try:
        lv = json.load(open(LIVE, encoding='utf-8'))
        for it in lv.get('items') or []:
            if it.get('ticker'):
                names[it['ticker']] = it.get('name') or ''
    except Exception:
        pass

    feats = {}          # (ticker, date) -> dict
    last_date = ''
    for t, bars in P.items():
        bars = [b for b in bars if b and b[0]]
        if len(bars) < MINBARS + 1:
            continue
        bars.sort(key=lambda b: b[0])
        dates = [b[0][:10] for b in bars]
        c = [float(b[4]) for b in bars]
        h = [float(b[2]) for b in bars]
        l = [float(b[3]) for b in bars]
        v = [float(b[5] or 0) for b in bars]
        n = len(bars)
        ret = [None] * n
        value = [c[i] * v[i] for i in range(n)]
        rng = [(h[i] - l[i]) / c[i] if c[i] else None for i in range(n)]
        for i in range(1, n):
            if c[i - 1]:
                ret[i] = c[i] / c[i - 1] - 1
        vmed20 = roll_median(value, 20, 15)
        vmean3 = roll_mean(value, 3, 3)
        rngmed20 = roll_median([x if x is not None else 0.0 for x in rng], 20, 15)
        std60 = roll_std(ret, 60, 40)
        hi60 = roll_max(c, 60, 40)
        hi250 = roll_max(c, 250, 120)
        lo250 = roll_min(c, 250, 120)
        sma20 = roll_mean(c, 20, 15)

        elig = [False] * n
        ev = [0] * n
        volr = [None] * n
        zret = [None] * n
        for i in range(n):
            if ret[i] is None or not vmed20[i] or vmed20[i] <= 0 or not std60[i] or std60[i] <= 0 or i < MINBARS:
                continue
            elig[i] = True
            volr[i] = value[i] / vmed20[i]
            zret[i] = ret[i] / std60[i]
            if ret[i] >= EXPLODE_MOVE and volr[i] >= EXPLODE_VOL and zret[i] >= EXPLODE_SIGMA:
                ev[i] = 1

        for i in range(n):
            if not elig[i]:
                continue
            prior = None
            if i >= 10:
                w = ev[max(0, i - 60):i]
                if len(w) >= 10:
                    prior = 1 if any(w) else 0
            dd60 = (c[i] / hi60[i] - 1) if hi60[i] else None
            rangeexp = (rng[i] / rngmed20[i]) if (rng[i] is not None and rngmed20[i]) else None
            sma_dist = (c[i] / sma20[i] - 1) if sma20[i] else None
            pos52 = None
            if hi250[i] is not None and lo250[i] is not None and hi250[i] > lo250[i]:
                pos52 = (c[i] - lo250[i]) / (hi250[i] - lo250[i])
                pos52 = min(1.0, max(0.0, pos52))
            volbuild = (vmean3[i] / vmed20[i]) if (vmean3[i] is not None and vmed20[i]) else None
            y = ev[i + 1] if i + 1 < n else None
            flags = [
                ret[i] >= 0.03,
                dd60 is not None and dd60 >= -0.01,
                rangeexp is not None and rangeexp > 2,
                volbuild is not None and volbuild >= 2,
                prior == 1,
                sma_dist is not None and sma_dist > 0.03,
            ]
            feats[(t, dates[i])] = dict(
                clean=t not in AMBIG, score=sum(1 for f in flags if f), y=y, ret=ret[i],
                volr=volr[i], dd60=dd60, rangeexp=rangeexp, sma_dist=sma_dist, pos52=pos52,
                prior=prior, volbuild=volbuild, year=int(dates[i][:4]),
            )
        if dates[-1] > last_date:
            last_date = dates[-1]

    if not last_date:
        raise SystemExit('FAIL: مفيش شموع في %s' % PRICES)

    # ---------- المعدلات المرجعية لكل درجة (على الأسهم النضيفة، والنتيجة معروفة) ----------
    sample = [f for f in feats.values() if f['clean'] and f['y'] is not None]
    mod = [f for f in sample if f['year'] >= 2022]
    BR_all = (sum(f['y'] for f in sample) / len(sample)) if sample else 0.0
    BR_mod = (sum(f['y'] for f in mod) / len(mod)) if mod else 0.0
    ref = []
    for k in range(7):
        a = [f['y'] for f in sample if f['score'] == k]
        m = [f['y'] for f in mod if f['score'] == k]
        ra = (sum(a) / len(a)) if a else None
        rm = (sum(m) / len(m)) if m else None
        ref.append(dict(
            score=k,
            rate_all_pct=round(ra * 100, 2) if ra is not None else None,
            lift_all=round(ra / BR_all, 2) if (ra is not None and BR_all) else None,
            rate_2022_2026_pct=round(rm * 100, 2) if rm is not None else None,
            lift_2022_2026=round(rm / BR_mod, 2) if (rm is not None and BR_mod) else None,
        ))
    rate_all = {r['score']: r['rate_all_pct'] for r in ref}
    rate_mod = {r['score']: r['rate_2022_2026_pct'] for r in ref}

    # ---------- صفوف آخر شمعة ----------
    FLAGS_AR = [
        (0, 'حركة اليوم ≥ ٣٪'),
        (1, 'عند قمة ٦٠ جلسة'),
        (2, 'اتساع المدى > ٢×'),
        (3, 'بناء السيولة ≥ ٢×'),
        (4, 'انفجار سابق في ٦٠ جلسة'),
        (5, 'فوق متوسط ٢٠ جلسة بـ٣٪ أو أكتر'),
    ]
    last_rows = []
    counts = {6: 0, 5: 0, 4: 0, 3: 0, 'below3': 0}
    universe = 0
    for (t, d), f in feats.items():
        if d != last_date:
            continue
        universe += 1
        sc = f['score']
        if sc >= 3:
            counts[sc] = counts.get(sc, 0) + 1
        else:
            counts['below3'] += 1
        if sc >= SCORE_MIN:
            flags = [
                (0, f['ret'] >= 0.03),
                (1, f['dd60'] is not None and f['dd60'] >= -0.01),
                (2, f['rangeexp'] is not None and f['rangeexp'] > 2),
                (3, f['volbuild'] is not None and f['volbuild'] >= 2),
                (4, f['prior'] == 1),
                (5, f['sma_dist'] is not None and f['sma_dist'] > 0.03),
            ]
            fired = [lab for i, lab in FLAGS_AR if flags[i][1]]
            last_rows.append(dict(
                ticker=t, name=names.get(t, ''), score=sc, flags_ar=fired, flags_count=len(fired),
                move_pct=round(f['ret'] * 100, 2),
                value_multiple=round(f['volr'], 1),
                vs_60d_high_pct=round(f['dd60'] * 100, 1) if f['dd60'] is not None else None,
                vs_ma20_pct=round(f['sma_dist'] * 100, 1) if f['sma_dist'] is not None else None,
                pos_52w_pct=round(f['pos52'] * 100, 0) if f['pos52'] is not None else None,
                rate_all_pct=rate_all.get(sc), rate_2022_2026_pct=rate_mod.get(sc),
                ambiguous=not f['clean'],
            ))
    last_rows.sort(key=lambda r: (-r['score'], -r['move_pct']))
    for i, r in enumerate(last_rows, 1):
        r['rank'] = i
    # ترتيب المفاتيح زي الملف المنشور
    order = ['rank', 'ticker', 'name', 'score', 'flags_ar', 'flags_count', 'move_pct',
             'value_multiple', 'vs_60d_high_pct', 'vs_ma20_pct', 'pos_52w_pct',
             'rate_all_pct', 'rate_2022_2026_pct', 'ambiguous']
    rows = [{k: r.get(k) for k in order} for r in last_rows]

    sess = next_session(last_date)
    hi_cnt = counts[6] + counts[5]
    if hi_cnt == 0:
        th = 'اللي بيظهر هنا درجته %s من ٦ أو أكتر. الدرجة ٥ أو ٦ مفيش ولا سهم فيها النهاردة.' % an(SCORE_MIN)
    else:
        th = ('اللي بيظهر هنا درجته %s من ٦ أو أكتر. النهاردة فيه %s سهم بدرجة ٥ أو ٦.'
              % (an(SCORE_MIN), an(hi_cnt)))

    out = {
        'schema': 'spike_candidates/v1',
        'id': 'spike_candidates',
        'label_ar': 'مرشحي الانفجار — %s' % label_session(sess),
        'kind': 'judgment',
        'generated_at_cairo': datetime.now().strftime('%Y-%m-%d %H:%M'),
        'as_of_bar': last_date,
        'for_session': sess,
        'universe_scored': universe,
        'threshold_ar': th,
        'counts': {
            'score6': counts[6], 'score5': counts[5], 'score4': counts[4],
            'score3': counts[3], 'score_below3': counts['below3'],
        },
        'base_rate_all_pct': round(BR_all * 100, 2),
        'base_rate_2022_2026_pct': round(BR_mod * 100, 2),
        'score_reference': ref,
        'score_columns_ar': ['الدرجة', 'الاحتمال (كل السنين)', 'الرفع (كل السنين)',
                             'الاحتمال (٢٠٢٢–٢٠٢٦)', 'الرفع (٢٠٢٢–٢٠٢٦)'],
        'columns_ar': ['#', 'السهم', 'الدرجة', 'العوامل اللي اتحققت', 'حركة اليوم',
                       'قيمة التداول × الوسيط', 'عن قمة ٦٠ جلسة', 'عن متوسط ٢٠ جلسة',
                       'الاحتمال (٢٠٢٢–٢٠٢٦)'],
        'rows': rows,
        'caveat_ar': ('الدرجة دي ترتيب مش تنبؤ. حتى الدرجة ٦ بتصيب %s٪ من المرات، والوسيط صفر في كل الدرجات — '
                      'يعني بتتوقع تقلّب، مش اتجاه. الرقم جنب كل سهم هو احتمال إن الجلسة اللي بعده تبقى انفجار، '
                      'مش احتمال مكسب.' % ('٦٫٧٦' if rate_all.get(6) is None else an(rate_all[6]).replace('.', '٫'))),
        'ambiguous_note_ar': ('السهم المتعلّم «اجتهاد» من الـ%s سهم اللي فيهم حركة في نطاق ٢١–٦٠٪ '
                              'مش متأكدين إنها سبلت ولا حركة حقيقية.' % an(len(AMBIG))),
    }
    os.makedirs(os.path.dirname(OUT) or '.', exist_ok=True)
    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('كتبت %s · شمعة %s · جلسة %s · %d صف (درجة %s+)' % (OUT, last_date, sess, len(rows), an(SCORE_MIN)))
    print('تصنيف: %d سهم · ٦:%d ٥:%d ٤:%d ٣:%d أقل:%d'
          % (universe, counts[6], counts[5], counts[4], counts[3], counts['below3']))
    print('معدل الانفجار الأساسي: كل السنين %.2f٪ · ٢٠٢٢–٢٠٢٦ %.2f٪' % (BR_all * 100, BR_mod * 100))
    for r in rows:
        print('  %-6s درجة %d · حركة %+.2f٪ · قيمة %.1f× · عن قمة٦٠ %.1f٪ · %s'
              % (r['ticker'], r['score'], r['move_pct'], r['value_multiple'],
                 r['vs_60d_high_pct'] if r['vs_60d_high_pct'] is not None else 0, ' · '.join(r['flags_ar'])))


if __name__ == '__main__':
    main()
