#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""backfill_history.py — يبني سجل آخر N جلسة من بيانات الأسعار المحفوظة.

بيستخدم نفس دوال المحرك (states_on = states.py بالحرف، وbibo.exits للخروج).
    python3 scripts/backfill_history.py --sessions 20
    python3 scripts/backfill_history.py --verify      # يقارن مخرج النهاردة بـstates.py
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import engine_lib as EL            # noqa: E402
import run_signal as RS            # noqa: E402


def session_dates(prices, n):
    dates = sorted({r[0] for rows in prices.values() for r in rows})
    return dates[-n:]


def verify(prices):
    last = max(r[-1][0] for r in prices.values() if r)
    mine = EL.states_on(prices, last)
    work = EL.write_work_prices(prices)
    env = dict(os.environ, PRICES=os.path.basename(work), MINBARS=str(EL.MINBARS))
    p = subprocess.run([sys.executable, 'states.py'], cwd=ROOT, env=env, capture_output=True, text=True)
    if p.returncode != 0:
        print('FAIL: states.py مش شغال:', (p.stderr or '')[-300:])
        return 1
    eng = json.load(open(os.path.join(ROOT, 'states_today.json'), encoding='utf-8'))
    a = {r['t']: (r['state'], r.get('pattern'), r.get('entry'), r.get('stop'), r.get('target')) for r in eng}
    b = {r['t']: (r['state'], r.get('pattern'), r.get('entry'), r.get('stop'), r.get('target')) for r in mine}
    if a == b:
        print('PASS: مخرج %s مطابق لـstates.py على %d سهم (%s)' % (last, len(a), 'دخول %d' % sum(1 for v in a.values() if v[0] == 'دخول')))
        return 0
    diff = [(t, a.get(t), b.get(t)) for t in set(a) | set(b) if a.get(t) != b.get(t)]
    print('FAIL: %d اختلاف' % len(diff))
    for d in diff[:5]:
        print('  ', d)
    return 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sessions', type=int, default=20)
    ap.add_argument('--verify', action='store_true')
    a = ap.parse_args()
    prices = EL.load_prices()
    if a.verify:
        return verify(prices)
    _q, pattern, _info = EL.qualify_info()
    dates = session_dates(prices, a.sessions)
    entries = []
    for d in dates:
        for r in EL.states_on(prices, d):
            if r['state'] == 'دخول' and r.get('pattern') == pattern:
                entries.append(dict(date=d, ticker=r['t'], name=r['name'], entry=r['entry'], stop=r['stop'],
                                    target=r['target'], risk=r['risk'], outcome='مفتوح',
                                    exit_date='', exit_price=None, ret_pct=None, sessions=0))
    entries = RS.update_history(entries, prices, dates[-1], [])
    RS.write_json(RS.P_HISTORY, dict(updated=RS.stamp_text(RS.now_cairo()),
                                     entries=list(reversed(entries))))
    print('سجل: %d جلسة · %d إشارة · %s → %s' % (len(dates), len(entries), dates[0], dates[-1]))
    print(json.dumps(RS.history_summary(entries), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
