# -*- coding: utf-8 -*-
"""bibo.run_daily — نقطة التشغيل اليومية: بتقفل كل صف في سجل التوقعات بنتيجة نهائية.

الاستخدام:
    python3 -m bibo.run_daily            (من /workspace/remon)
    from bibo.run_daily import run_daily; run_daily()
"""
import os
from . import exits, store, horizons

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_daily(csv_path=None, prices_path=None, sessions=None, verbose=True):
    csv_path = csv_path or os.path.join(BASE, 'predictions_dual.csv')
    prices_path = prices_path or store.newest_prices(
        os.path.join(BASE, 'prices6.json'), os.path.join(BASE, 'prices4.json'),
        os.path.join(BASE, 'prices3.json'), '/tmp/prices3.json')
    prices = store.load_prices(prices_path)
    rows = store.load_csv(csv_path)

    done = openc = missing = 0
    for r in rows:
        t = r['ticker']
        if t not in prices:
            missing += 1
            continue
        if (r.get('exit_kind') or '') in ('هدف', 'وقف', 'منتهي بالزمن'):
            continue
        bars = store.bars_after(prices, t, r['date'])
        if not bars:
            openc += 1
            continue
        hz = horizons.for_pattern(r.get('pattern', '')) if sessions is None else sessions
        res = exits.apply_exit(bars, float(r['entry']), float(r['stop']), float(r['target']), hz)
        if not exits.is_final(res['kind']):
            openc += 1
            continue
        r['exit_kind'] = res['kind']
        r['exit_day'] = res['day']
        r['exit_price'] = round(res['price'], 4) if res['price'] else ''
        r['result_10d'] = res['kind']
        r['ret_pct'] = round(res['ret'], 2)
        r['notes'] = 'خروج %s بعد %d جلسة (أفق النمط) · تكلفة 0.3%% مش مخصومة' % (res['kind'], res['day'])
        done += 1

    store.save_csv(csv_path, rows)
    total = len(rows)
    finals = sum(1 for r in rows if (r.get('exit_kind') or '') in ('هدف', 'وقف', 'منتهي بالزمن'))
    summary = dict(rows=total, closed_now=done, final=finals, still_open=total - finals - missing,
                   missing=missing, prices=os.path.basename(prices_path),
                   sessions='حسب النمط' if sessions is None else sessions)
    if verbose:
        print('run_daily: صفوف %(rows)d · اتقفلت الآن %(closed_now)d · نهائية %(final)d · لسه مفتوحة %(still_open)d · كود ناقص %(missing)d' % summary)
        print('  الأسعار: %(prices)s · قاعدة الخروج: %(sessions)s' % summary)
    return summary


if __name__ == '__main__':
    run_daily()
