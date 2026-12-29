#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""preflight.py — فحص قبل أي رفع أو تحديث محرك. بيخرج 0 لو كله تمام.

    python3 scripts/preflight.py
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import engine_lib as EL            # noqa: E402
import backfill_history as BH      # noqa: E402

REQUIRED = [
    'VERSION', 'states.py', 'filters.py', 'patterns.py', 'names.py', 'dict.py',
    'prices6.json', 'qualify_v9.json', 'exclude.json', 'bibo/__init__.py', 'bibo/fetch.py',
    'bibo/exits.py', 'bibo/horizons.py', 'scripts/run_signal.py', 'scripts/session_gate.py',
    'scripts/engine_lib.py', 'scripts/fetch_sources.py', 'web/index.html', 'web/app.js',
    'web/style.css', 'web/vercel.json', 'site_config.json', '.github/workflows/signal.yml',
]
fails = []


def chk(cond, msg):
    print(('  ✔ ' if cond else '  ✘ ') + msg)
    if not cond:
        fails.append(msg)


print('١) ملفات لازم تكون موجودة')
for f in REQUIRED:
    chk(os.path.exists(os.path.join(ROOT, f)), f)

print('٢) المحرك والبيانات')
q, pattern, info = EL.qualify_info()
chk(bool(pattern), 'qualify_v9.json فيه نمط مؤهل: %s' % pattern)
prices = EL.load_prices()
last = max((r[-1][0] for r in prices.values() if r), default='')
chk(len(prices) > 100, 'عدد الأسهم في prices6.json: %d' % len(prices))
chk(bool(last), 'آخر جلسة في البيانات: %s' % last)
off = sorted(glob.glob(os.path.join(ROOT, 'official*.json')))
chk(bool(off), 'ملفات التصحيح الرسمي: %s' % ', '.join(os.path.basename(x) for x in off))

print('٣) مطابقة الموقع للمحرك')
rc = BH.verify(prices)
chk(rc == 0, 'مخرج الجسر = مخرج states.py')

print('٤) ملفات الموقع سليمة')
for f in ('web/data/signal.json', 'web/data/history.json', 'web/data/live.json'):
    p = os.path.join(ROOT, f)
    try:
        d = json.load(open(p, encoding='utf-8'))
        chk(isinstance(d, dict), '%s JSON صالح' % f)
    except Exception as e:
        chk(False, '%s JSON بايظ (%s)' % (f, e))
sig = json.load(open(os.path.join(ROOT, 'web/data/signal.json'), encoding='utf-8'))
cfg = json.load(open(os.path.join(ROOT, 'site_config.json'), encoding='utf-8'))
chk(sig.get('engine', {}).get('config', {}).get('version') == cfg.get('version'),
    'نسخة الموقع في signal.json = نسخة site_config (%s)' % cfg.get('version'))
chk(sig.get('data_date') == last, 'data_date في signal.json (%s) = آخر جلسة في البيانات' % sig.get('data_date'))
chk(cfg['hero'].get('expectancy_r') is not None, 'رقم التوقع في الواجهة موجود (%sR)' % cfg['hero'].get('expectancy_r'))
chk(cfg['measured'].get('signals_per_year') is not None, 'رقم إشارات/سنة موجود (%s)' % cfg['measured'].get('signals_per_year'))
chk(len(sig.get('signals') or []) == sig.get('classification', {}).get('qualified_signals'),
    'عدد الإشارات في الجدول = عدّاد النمط المؤهل (%d)' % len(sig.get('signals') or []))

print()
if fails:
    print('فشل %d فحص:' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('كله تمام — جاهز للرفع.')
sys.exit(0)
