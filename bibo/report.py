# -*- coding: utf-8 -*-
"""bibo.report — يبني نص التقرير المسائي من الملفات (بدون أي كتابة يدوية)."""
import json, os, statistics

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, default=None):
    p = os.path.join(BASE, name)
    if not os.path.exists(p):
        return default
    return json.load(open(p))


def market_read():
    E = _load('eac_today.json', [])
    E = [r for r in E if r.get('last') and r.get('prev')]
    if not E:
        return dict(n=0)
    ch = [(r['last'] / r['prev'] - 1) * 100 for r in E]
    big = [r for r in E if (r.get('turnover') or 0) > 50e6]
    small = [r for r in E if (r.get('turnover') or 0) <= 5e6]
    return dict(n=len(E), mean=round(statistics.mean(ch), 2),
                up=round(100 * sum(1 for c in ch if c > 0) / len(ch), 1),
                turnover=round(sum((r.get('turnover') or 0) for r in E) / 1e6, 1),
                big_n=len(big), big_mean=round(statistics.mean([(r['last'] / r['prev'] - 1) * 100 for r in big]), 2) if big else None,
                small_n=len(small), small_mean=round(statistics.mean([(r['last'] / r['prev'] - 1) * 100 for r in small]), 2) if small else None)


def states_summary():
    S = _load('states_126.json', [])
    from collections import Counter
    c = Counter(r['state'] for r in S)
    entries = [r['t'] for r in S if r['state'] == 'دخول']
    return dict(n=len(S), counts=dict(c), entries=entries)


def results_summary():
    import csv
    p = os.path.join(BASE, 'predictions_dual.csv')
    if not os.path.exists(p):
        return dict(rows=0)
    rows = list(csv.DictReader(open(p, encoding='utf-8')))
    final = [r for r in rows if (r.get('exit_kind') or '') in ('هدف', 'وقف', 'منتهي بالزمن')]
    kinds = {}
    for r in final:
        kinds[r['exit_kind']] = kinds.get(r['exit_kind'], 0) + 1
    rets = [float(r['ret_pct']) for r in final if r.get('ret_pct') not in (None, '')]
    return dict(rows=len(rows), final=len(final), open=len(rows) - len(final), kinds=kinds,
                mean_ret=round(statistics.mean(rets), 2) if rets else None)


def build(date=None):
    m = market_read()
    s = states_summary()
    r = results_summary()
    cands = _load('cand8_rows.json', []) or []
    lines = []
    lines.append('تقرير المساء — %s' % (date or ''))
    if m.get('n'):
        lines.append('السوق: %d سهم · متوسط %+.2f%% · موجبين %.1f%% · قيمة التداول %.1f مليون' % (
            m['n'], m['mean'], m['up'], m['turnover']))
        if m.get('big_n'):
            lines.append('  فوق ٥٠ مليون: %d سهم بمتوسط %+.2f%% · تحت ٥ مليون: %d سهم بمتوسط %+.2f%%' % (
                m['big_n'], m['big_mean'], m['small_n'], m['small_mean']))
    if s.get('n'):
        lines.append('الحالات: %s · دخول %d: %s' % (
            ' · '.join('%s %d' % (k, v) for k, v in s['counts'].items()), len(s['entries']), ' '.join(s['entries'])))
    if cands:
        lines.append('مرشحو الجلسة القادمة (%d): %s' % (len(cands), ' · '.join(
            '%s: دخول %.3f · تأكيد %.3f · وقف %.3f · هدف %.3f' % (c['t'], c['entry'], c['conf'], c['stop'], c['target'])
            for c in cands)))
    else:
        lines.append('مرشحو الجلسة القادمة: مفيش سهم عدّى فلاتر v8.')
    lines.append('السجل: %d صف · نهائي %d · مفتوح %d%s' % (
        r['rows'], r.get('final', 0), r.get('open', 0),
        (' · متوسط العائد النهائي %+.2f%%' % r['mean_ret']) if r.get('mean_ret') is not None else ''))
    txt = '\n'.join(lines)
    out = os.path.join(BASE, 'report_today.txt')
    open(out, 'w').write(txt)
    return txt
