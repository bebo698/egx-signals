# -*- coding: utf-8 -*-
"""run_nightly.py — الرن اليومي الواحد للمحرك.

الترتيب:
  0) fetch (bibo.fetch.append_bar) → شمعة الجلسة في prices6.json + eac_today.json      (اختياري، بس لو فشل الأسعار هتوقف)
  1) build_card_rows.py   → card_rows.json + card_<date>.html + prices_merged.json   (إجباري)
  2) prebreak_candidates.py → prebreak_candidates.json                                (اختياري)
  3) spike_research.py      → spike_research.json                                     (اختياري)

قاعدة الفشل: خطوة إجبارية تفشل = الرن يقف بكود ٢ (الكارت مش موجود، مفيش حاجة تنشر).
خطوة اختيارية تفشل = الرن يكمّل ويكتب الفشل في اللوج، والموقع يشتغل من غير المجموعة النهاردة.
كل خطوة بتتسجل في run_log.json بنتيجتها ومخرجاتها.

    python3 run_nightly.py                 # كارت بدون صورة
    python3 run_nightly.py --render        # + صورة الكارت
"""
import json, os, subprocess, sys
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable or 'python3'


def _step(name, cmd, required, env=None):
    e = dict(os.environ)
    e.update(env or {})
    t0 = datetime.now()
    try:
        r = subprocess.run(cmd, cwd=BASE, env=e, capture_output=True, text=True, timeout=900)
        ok = r.returncode == 0
        out = (r.stdout or '').strip().splitlines()
        err = (r.stderr or '').strip().splitlines()
    except Exception as ex:                     # timeout أو أي استثناء
        ok, out, err = False, [], ['%s: %s' % (type(ex).__name__, ex)]
    rec = dict(step=name, required=required, ok=ok,
               seconds=round((datetime.now() - t0).total_seconds(), 1),
               last=(out[-1] if out else (err[-1] if err else '')))
    print('[%s] %s%s' % ('OK' if ok else 'FAIL', name, '' if ok else ' — ' + rec['last']))
    if not ok and err:
        print('   ' + err[-1][:300])
    return rec


def main():
    render = '--render' in sys.argv
    steps = []
    # ٠) شمعة الجلسة: من غيرها prices_merged.json بيفضل على آخر شمعة قديمة.
    #     حاجز الوقت: eac بيرجّع السعر اللحظي، ولو اتسجل قبل الإغلاق بيدخل شمعة ناقصة كأنها إغلاق.
    import datetime as _dt
    _now = _dt.datetime.now()
    _hm = _now.hour * 60 + _now.minute
    _open_day = _now.weekday() not in (4, 5)
    if not _open_day or _hm < 14 * 60 + 35:
        steps.append(dict(step='fetch', required=False, ok=True, skipped=True, seconds=0.0,
                          last='متخطّى: السوق لسه مفتوح (%02d:%02d) — eac بيرجّع سعر لحظي، مش إغلاق' % (_now.hour, _now.minute)))
        print('[SKIP] fetch — السوق لسه مفتوح، مش هنسجّل شمعة ناقصة')
    else:
      steps.append(_step('fetch', [PY, '-c',
        'import sys; sys.path.insert(0, ".");'
        'from bibo.fetch import append_bar;'
        'a, s, d, st = append_bar();'
        'print("append_bar: added=%d skipped=%d stale=%d date=%s" % (a, s, st, d))'], False))
    card_cmd = [PY, 'build_card_rows.py', '--prices', 'prices_merged.json', '--outdir', '.'] + (['--render'] if render else [])
    rec = _step('card', card_cmd, True)
    steps.append(rec)
    if not rec['ok']:
        # الكارت إجباري: بنقف هنا وبنكتب اللوج، مفيش نشر
        log = dict(when=datetime.now().strftime('%Y-%m-%d %H:%M'), ok=False, steps=steps)
        json.dump(log, open(os.path.join(BASE, 'run_log.json'), 'w'), ensure_ascii=False, indent=1)
        print('الرن وقف: الكارت نفسه فشل — مفيش حاجة تتنشر النهاردة.')
        sys.exit(2)

    # بعد ما prices_merged.json اتكتب في خطوة الكارت
    steps.append(_step('prebreak', [PY, 'prebreak_candidates.py'], False))
    steps.append(_step('spike_research', [PY, 'spike_research.py'], False))
    # مرشحي الانفجار: نفس شمعة الجلسة، بيتحسب من prices_merged.json اللي الكارت كتبه فوق
    steps.append(_step('spike_candidates', [PY, 'spike_candidates.py'], True))

    failed = [s['step'] for s in steps if not s['ok']]
    log = dict(when=datetime.now().strftime('%Y-%m-%d %H:%M'),
               ok=not failed, steps=steps,
               outputs=['card_rows.json', 'prices_merged.json']
                       + ([] if any(s['step'] == 'prebreak' and not s['ok'] for s in steps) else ['prebreak_candidates.json'])
                       + ([] if any(s['step'] == 'spike_research' and not s['ok'] for s in steps) else ['spike_research.json'])
                       + ([] if any(s['step'] == 'spike_candidates' and not s['ok'] for s in steps) else ['data/spike_candidates.json']))
    json.dump(log, open(os.path.join(BASE, 'run_log.json'), 'w'), ensure_ascii=False, indent=1)
    if failed:
        print('خلص مع فشل في: %s — الكارت اتبني، والموقع هيشتغل من غير المجموعة دي النهاردة.'
              % ' · '.join(failed))
    else:
        print('خلص كله تمام.')
    print('اللوج: run_log.json')


if __name__ == '__main__':
    main()
