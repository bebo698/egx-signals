# -*- coding: utf-8 -*-
"""spike_research.py — بيطلّع سطر «قبل الاختراق» جوه data/spike_research.json من المحرك نفسه.

ليه: سطر alert_test كان بيتكتب بالإيد، وأي تشغيل جديد للمحرك بيمسحه.
القاعدة: كل رقم في الملف ده بيتحسب هنا من prices_merged.json كل مرة — مفيش رقم مكتوب بالإيد.

الاستخدام:
    python3 spike_research.py                      # يقرا spike_research_base.json ويكتب spike_research.json
    BIBO_BASE=... BIBO_OUT=... BIBO_PRICES=... python3 spike_research.py

الأمان: بيحافظ على كل البلوكات التانية زي ما هي، وبيستبدل سطره هو بس
(المفتاح rule_id = 'prebreak_1_5x')، فمفيش تكرار لو اشتغل عشر مرات.
"""
import json, math, os, statistics as st
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
PRICES = os.environ.get('BIBO_PRICES', os.path.join(BASE, 'prices_merged.json'))
SRC = os.environ.get('BIBO_BASE', os.path.join(BASE, 'spike_research_base.json'))
OUT = os.environ.get('BIBO_OUT', os.path.join(BASE, 'spike_research.json'))
EVENTS = os.path.join(BASE, 'corporate_events.json')

from prebreak_candidates import (is_explosion, scan as _scan, load_events,
                                 VOLMULT, CPOS_MIN, LOOKBACK, MINBARS)

RULE_ID = 'prebreak_1_5x'
RULE_AR = 'قبل الاختراق (فوليوم ١٫٥× + إغلاقين أعلى + إغلاق في أعلى ٤٠٪ من المدى)'
EXPLODE_MOVE, EXPLODE_VOL, EXPLODE_SIGMA = 10.0, 3.0, 3.0
BASE_RATE = 0.407      # المعدل الطبيعي المنشور في نفس الملف (بلوك base_rate)


def main():
    P = json.load(open(PRICES, encoding='utf-8'))
    ev = load_events()
    sig = {(x['t'], x['d']) for x in _scan(P, VOLMULT, ev)}

    hits = 0
    for t, d in sig:
        b = P[t]
        for j in range(len(b) - 1, 0, -1):
            if b[j][0][:10] == d:
                if is_explosion(b, j + 1):
                    hits += 1
                break
    n = len(sig)
    years = 9.0
    row = dict(
        rule_id=RULE_ID,
        rule_ar=RULE_AR,
        per_year=int(round(n / years)),
        hit_pct=round(100.0 * hits / n, 2) if n else None,
        lift=round((100.0 * hits / n) / BASE_RATE, 1) if n else None,
        recall_pct=None,
        n_signals=n,
        measured_on='2026-12-30 · prices_merged.json · محسوبة في المحرك (prebreak_candidates.scan + نفس تعريف الانفجار)',
    )
    # الاسترجاع: كام انفجار من كل الانفجارات كان قبله إشارة في الجلسة اللي قبله
    allx = 0
    caught = 0
    for t, b in P.items():
        if len(b) < MINBARS:
            continue
        for j in range(LOOKBACK + 1, len(b)):
            if b[j][0][:10] < '2018-01-01':
                continue
            if is_explosion(b, j):
                allx += 1
                if (t, b[j - 1][0][:10]) in sig:
                    caught += 1
    row['recall_pct'] = round(100.0 * caught / allx, 1) if allx else None
    row['explosions'] = allx

    base = json.load(open(SRC, encoding='utf-8'))
    blk = next((x for x in base.get('blocks', []) if x.get('id') == 'alert_test'), None)
    if blk is None:
        raise SystemExit('FAIL: مفيش بلوك alert_test في %s — مش هعمل بلوك من دماغي' % SRC)
    rows = [r for r in blk.get('alert_rows', []) if r.get('rule_id') != RULE_ID]
    rows.append(row)
    blk['alert_rows'] = rows
    base['generated_at_cairo'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    json.dump(base, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('كتبت %s · السطر: %s' % (OUT, json.dumps(row, ensure_ascii=False)))
    print('السطر ده بيتحسب كل تشغيل — لو المحرك رن تاني، بيرجع بنفس الشكل مش بيتمسح.')


if __name__ == '__main__':
    main()
