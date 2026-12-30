# -*- coding: utf-8 -*-
"""جسر رفيع بين محرك bibo-egx والموقع.

القاعدة: مفيش منطق بورصة جديد هنا. كل شرط وكل خروج بيتحسب بدوال المحرك نفسها
(patterns.py · filters.py · bibo/exits.py) بنفس ترتيب states.py بالحرف.
لو المحرك اتغير، الموقع بيتغير معاه — مش بيفضل ورا.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

PRICES = os.path.join(ROOT, 'prices6.json')
WORK_PRICES = os.path.join(ROOT, 'prices_work.json')   # prices6 + السلسلة الرسمية المصححة
QUALIFY = os.path.join(ROOT, 'qualify_v9.json')
EXCLUDE = os.path.join(ROOT, 'exclude.json')
MINBARS = int(os.environ.get('MINBARS', '60'))
R = 2.0                     # هدف = الدخول + 2×(الدخول−الوقف) — نفس mk_v8/states
HORIZON = 15                # أفق نمط اختراق ٥٢ أسبوع (bibo/horizons.py)

os.environ.setdefault('PRICES', PRICES)   # patterns.py بيقرا الملف وقت الاستيراد

_PT = None


def patterns_mod():
    global _PT
    if _PT is None:
        import patterns as PT
        _PT = PT
    return _PT


def load_json(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def official_overlay():
    """السلسلة الرسمية المصححة من أي official*.json — دي المرجع للسهم اللي اتراجع."""
    out = {}
    import glob
    for fn in sorted(glob.glob(os.path.join(ROOT, 'official*.json'))):
        if '_log' in os.path.basename(fn):      # ملفات السجل مش سلاسل أسعار
            continue
        d = load_json(fn, {}) or {}
        if isinstance(d, dict):
            out.update(d)
    return out


def merged_prices(base=None, overlay=None):
    """prices6 + تصحيح السلسلة للسهم المتحقق، مع الحفاظ على أي شمعة أحدث في prices6.

    من غير الدمج ده، السهم اللي سلسلته كانت بايظة (زي AIFI) بيتقيّم على قمة غلط —
    والمحرك بيطلع نتيجة مختلفة عن كارت التحليل.
    """
    base = dict(base if base is not None else (load_json(PRICES, {}) or {}))
    overlay = official_overlay() if overlay is None else overlay
    for t, orows in overlay.items():
        if t not in base or not orows:
            continue
        last_o = orows[-1][0]
        extra = [r for r in base[t] if r[0] > last_o]
        base[t] = list(orows) + extra
    return base


def write_work_prices(prices=None):
    p = merged_prices(prices)
    with open(WORK_PRICES, 'w', encoding='utf-8') as f:
        json.dump(p, f)
    return WORK_PRICES


def load_prices():
    """الأسعار اللي المحرك والموقع الاتنين بيشتغلوا عليها (بعد التصحيح الرسمي)."""
    return merged_prices()


def qualify_info():
    q = load_json(QUALIFY, {}) or {}
    pats = q.get('patterns') or {}
    name = q.get('qualified_pattern')
    if not name and pats:
        name = max(pats.items(), key=lambda kv: kv[1].get('edge', -9))[0]
    return q, name, (pats.get(name) or {})


def excluded():
    return set((load_json(EXCLUDE, {}) or {}).get('daily', []))


def _filter_ns(P):
    """فلاتر المحرك مربوطة بعالم أسعار معيّن — نفس طريقة states.py."""
    src = open(os.path.join(ROOT, 'filters.py'), encoding='utf-8').read()
    code = src[src.index('MIN_TURNOVER'):src.index("d = json.load(open('report3.json'))")]
    import names as N
    ns = {'P': P, 'NAME': N.NAME}
    exec(compile(code, 'filters.py', 'exec'), ns)
    return ns


def states_on(prices, date_iso):
    """حالات كل الأسهم على جلسة معيّنة (أول نمط يتحقق هو اللي بيتحسب — زي states.py)."""
    PT = patterns_mod()
    sub = {}
    for t, rows in prices.items():
        idx = None
        for i in range(len(rows) - 1, -1, -1):
            if rows[i][0] == date_iso:
                idx = i
                break
        if idx is None or idx < MINBARS:
            continue
        sub[t] = rows[:idx + 1]
    if not sub:
        return []
    ns = _filter_ns(sub)
    metrics, check, notes = ns['metrics'], ns['check'], ns['notes']
    EXCL = excluded()
    out = []
    for t in sub:
        if t in EXCL:
            continue
        X = PT.prep(sub[t])
        i = len(sub[t]) - 1
        m = metrics(t)
        sig = None
        pname = None
        for name, fn in PT.PATTERNS:
            try:
                s = fn(X, i)
            except Exception:
                s = None
            if s:
                sig, pname = s, name
                break
        # v9.7: الفلترة بعد تحديد النمط، وcheck بتاخد النمط عشان تستثني شرطين للنمط المؤهل
        fails = check(m, pname) if m else ['مفيش بيانات كفاية']
        warns = notes(m) if m else []
        close = X['c'][i]
        st = dict(t=t, name=ns['NAME'].get(t, t), px=close,
                  chg=round((close / X['c'][i - 1] - 1) * 100, 2) if i >= 1 else None)
        if sig:
            entry = close
            stop = close * 0.95      # v9.7: وقف ثابت ٥٪
            tgt = entry + R * (entry - stop)
            st.update(state='دخول' if not fails else 'ممنوع', pattern=pname,
                      entry=round(entry, 3), stop=round(stop, 3), target=round(tgt, 3),
                      risk=round((entry - stop) / entry * 100, 1), reasons=fails, warn=warns)
        elif fails:
            st.update(state='ممنوع', pattern='—', reasons=fails, warn=warns)
        else:
            # نفس فرع «مراقبة» في states.py بالحرف — عشان عدّاد الحالات يطابق المحرك
            near = []
            m20 = X['m20'][i]
            if m20 and abs(close / m20 - 1) <= 0.05:
                near.append(('ارتداد لمتوسط 20', round(abs(close / m20 - 1) * 100, 1)))
            if i > 252:
                hi52 = max(X['c'][i - 252:i])
                if hi52 and 0 <= (hi52 / close - 1) <= 0.04:
                    near.append(('اختراق قمة 52 أسبوع', round((hi52 / close - 1) * 100, 1)))
            if i > 30:
                prior = max(X['h'][i - 30:i - 10])
                if prior and 0 <= (prior / close - 1) <= 0.04:
                    near.append(('اختراق ثم إعادة اختبار', round((prior / close - 1) * 100, 1)))
            if near:
                near.sort(key=lambda x: x[1])
                st.update(state='مراقبة', pattern=near[0][0], distance=near[0][1], reasons=[], warn=warns)
            else:
                st.update(state='لا نمط', pattern='—', reasons=[], warn=warns)
        out.append(st)
    return out


def near_breakout(prices, date_iso, pattern_name, max_gap=8.0):
    """أسهم قريبة من قمة ٢٥٢ جلسة، ومعاها سبب إنها مش إشارة.

    بيرجع [{t, name, px, gap, volr, fails, ready}] — ready = عدّى كل فلاتر التنفيذ.
    """
    PT = patterns_mod()
    sub = {}
    for t, rows in prices.items():
        idx = None
        for i in range(len(rows) - 1, -1, -1):
            if rows[i][0] == date_iso:
                idx = i
                break
        if idx is None or idx < 253:
            continue
        sub[t] = rows[:idx + 1]
    if not sub:
        return []
    ns = _filter_ns(sub)
    metrics, check = ns['metrics'], ns['check']
    out = []
    for t in sub:
        X = PT.prep(sub[t])
        i = len(sub[t]) - 1
        hi = max(X['c'][i - 252:i])
        if not hi:
            continue
        gap = (hi / X['c'][i] - 1) * 100
        if gap > max_gap:
            continue
        m = metrics(t)
        fails = check(m, pattern_name) if m else ['مفيش بيانات كفاية']
        v20 = X['v20'][i]
        out.append(dict(t=t, name=ns['NAME'].get(t, t), px=X['c'][i], gap=round(gap, 2),
                        volr=round(X['v'][i] / v20, 2) if v20 else None,
                        fails=fails[:2], ready=(not fails)))
    out.sort(key=lambda x: (0 if x['ready'] else 1, x['gap']))
    return out


def exit_outcome(prices, entry_row):
    """نتيجة صف مفتوح بقاعدة خروج المحرك (هدف · وقف · أفق ١٥ جلسة)."""
    from bibo import exits
    bars = [r for r in prices.get(entry_row['ticker'], []) if r[0] > entry_row['date']]
    if not bars:
        return None
    return exits.apply_exit(bars, entry_row['entry'], entry_row['stop'], entry_row['target'], HORIZON), bars
