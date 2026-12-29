# -*- coding: utf-8 -*-
"""bibo.pipeline — تشغيل خطوات المحرك (حالات · درجات · كارت · صورة) من بايثون."""
import json, os, subprocess, sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable or 'python3'


def _run(cmd, env=None, timeout=600):
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run(cmd, cwd=BASE, env=e, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError('فشل: %s\n%s\n%s' % (' '.join(cmd), r.stdout[-800:], r.stderr[-800:]))
    return r.stdout


def patterns(days=0):
    """يعيد قياس كتالوج الأنماط على عالم v7 (ثقيل — مرة أسبوعيًا)."""
    _run([PY, 'patterns.py'], {'PRICES': 'prices6.json', 'MINBARS': '60'}, timeout=900)
    os.replace(os.path.join(BASE, 'patterns_v3.json'), os.path.join(BASE, 'patterns_126.json'))
    return 'patterns_126.json'


def states():
    out = _run([PY, 'states.py'], {'PRICES': 'prices6.json', 'MINBARS': '60'})
    os.replace(os.path.join(BASE, 'states_today.json'), os.path.join(BASE, 'states_126.json'))
    return out.strip().splitlines()[0] if out.strip() else 'states ok'


def score():
    _run([PY, 'score_univ.py'], {'PRICES': 'prices6.json', 'PATTERNS': 'patterns_126.json',
                                 'STATES': 'states_126.json', 'MINBARS': '60'}, timeout=900)
    os.replace(os.path.join(BASE, 'score_v3.json'), os.path.join(BASE, 'score_126.json'))
    return 'score_126.json'


def card(day, out_prefix='cand8', ver='v8'):
    out = _run([PY, 'mk_v8.py'], {'VER': ver, 'DAY': day, 'OUT': out_prefix})
    return out.strip()


def render(html, png, height=2160):
    _run([PY, 'render2.py', html, png, str(height)])
    return png


def queue_card():
    _run([PY, 'queue52.py'])
    _run([PY, 'mk_queue52.py'])
    render('queue52.html', '/downloads/queue52.png')
    return '/downloads/queue52.png'


def dual_log(date):
    _run([PY, 'dual_log2.py'], {'DATE': date, 'STATES': 'states_126.json', 'SCORE': 'score_126.json',
                                'PRICES': 'prices6.json'})
    return 'predictions_dual.csv'


def crst():
    _run([PY, 'crst_monthly.py'])
    _run([PY, 'mk_crst_monthly.py'])
    render('crst_card.html', '/downloads/crst_monthly.png')
    return '/downloads/crst_monthly.png'
