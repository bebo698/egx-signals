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
    'scripts/engine_lib.py', 'scripts/fetch_sources.py', 'card_rows.json', 'scripts/verify_card_rows.py', 'index.html', 'app.js', 'style.css', 'vercel.json', 'site_config.json', '.github/workflows/signal.yml',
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

print('٣-ب) تناقض داخلي: نفس السهم بنفس الأرقام في كل الجداول')
sig = json.load(open(os.path.join(ROOT, 'data/signal.json'), encoding='utf-8'))
hist = json.load(open(os.path.join(ROOT, 'data/history.json'), encoding='utf-8'))
live = json.load(open(os.path.join(ROOT, 'data/live.json'), encoding='utf-8'))
d = sig.get('data_date')
seen = {}
bad = []
for r in (sig.get('signals') or []):
    seen.setdefault(r['ticker'], []).append(('إشارات', r))
for h in (hist.get('entries') or []):
    if h['date'] == d:
        seen.setdefault(h['ticker'], []).append(('سجل', h))
for it in (live.get('items') or []):
    if 'entry' in it:
        seen.setdefault(it['ticker'], []).append(('لحظي', it))
for t, rows in seen.items():
    vals = {(round(float(r['entry']), 4), round(float(r['stop']), 4), round(float(r['target']), 4))
            for _, r in rows if 'entry' in r and 'stop' in r and 'target' in r}
    if len(vals) > 1:
        bad.append('%s: %s' % (t, ' · '.join('%s=%s' % (src, (r['entry'], r['stop'], r['target'])) for src, r in rows)))
chk(not bad, 'مفيش سهم برقمين مختلفين في أي جدول' + ('' if not bad else ': ' + ' | '.join(bad)))
watch = sig.get('watch')
chk(watch is None or isinstance(watch, dict), 'قسم المراقبة (لو موجود) جاي من ملف التحليل')

print('٣-ج) كل رقم معروض في الموقع = نفس الرقم في card_rows.json (المصدر الوحيد)')
card = json.load(open(os.path.join(ROOT, 'card_rows.json'), encoding='utf-8'))
chk(sig.get('data_date') == card.get('date'), 'تاريخ الموقع (%s) = تاريخ ملف التحليل (%s)' % (sig.get('data_date'), card.get('date')))
qs = {q['ticker']: q for q in (card.get('qualified') or [])}
ss = {r['ticker']: r for r in (sig.get('signals') or [])}
chk(sorted(qs) == sorted(ss), 'نفس الأسهم: الملف %s · الموقع %s' % (sorted(qs), sorted(ss)))
drift = []
for t in sorted(set(qs) & set(ss)):
    q, r = qs[t], ss[t]
    for kf, ks in (('close', 'close'), ('entry', 'entry'), ('stop', 'stop'), ('target', 'target'), ('risk_pct', 'risk')):
        if abs(float(q[kf]) - float(r[ks])) > 1e-9:
            drift.append('%s %s: الملف %s ≠ الموقع %s' % (t, kf, q[kf], r[ks]))
    if (q.get('why') or '') != (r.get('why') or ''):
        drift.append('%s: نص السبب مختلف' % t)
    if (q.get('position_per_100k_1pct') or {}).get('shares') != (r.get('position') or {}).get('shares'):
        drift.append('%s: حجم المركز مختلف' % t)
chk(not drift, 'أرقام الإشارات منقولة حرفيًا من الملف' + ('' if not drift else ': ' + ' · '.join(drift)))
sd, st = card.get('stats') or {}, sig.get('stats') or {}
for k in ('signals', 'years', 'per_year', 'win_pct', 'expectancy_R', 't'):
    chk(sd.get(k) == st.get(k), 'stats.%s: الملف %s = الموقع %s' % (k, sd.get(k), st.get(k)))
for k in (sd.get('periods') or {}):
    chk((sd['periods'] or {}).get(k) == (st.get('periods') or {}).get(k), 'stats.periods[%s] = %s' % (k, sd['periods'].get(k)))
chk(card.get('funnel') == sig.get('funnel'), 'مسار الفلترة منقول زي ما هو: %s' % (sig.get('funnel'),))
cw, sw = card.get('watch') or {}, sig.get('watch') or {}
chk((cw.get('items') or []) == (sw.get('items') or []), 'ليستة المراقبة منقولة زي ما هي (%d)' % len(cw.get('items') or []))
chk(cw.get('rule') == sw.get('rule') and cw.get('rule_note') == sw.get('rule_note'), 'قاعدة وملاحظة المراقبة منقولة زي ما هي')
chk(cw.get('excluded') == sw.get('excluded'), 'المستثنى من المراقبة منقول زي ما هو')



print('٣-د) الإعدادات (profiles): كل سكشن وعدده وأرقامه من الملف')
profs = card.get('profiles') or []
chk(bool(profs), 'الملف فيه profiles (%d)' % len(profs))
sp = {p.get('id'): p for p in (sig.get('profiles') or [])}
chk(sorted(sp) == sorted([p.get('id') for p in profs]), 'نفس الإعدادات: الملف %s · الموقع %s' % (sorted([p.get('id') for p in profs]), sorted(sp)))
for p in profs:
    pid = p.get('id')
    q = sp.get(pid) or {}
    chk((p.get('count') if p.get('count') is not None else len(p.get('signals') or [])) == len(p.get('signals') or []),
        '%s: count = طول signals (%d)' % (pid, len(p.get('signals') or [])))
    chk({k: v for k, v in q.items() if k != 'signals'} == {k: v for k, v in p.items() if k != 'signals'},
        '%s: منقول حرفيًا للموقع (غير إشاراته)' % pid)
    chk(len(q.get('signals') or []) == len(p.get('signals') or []), '%s: نفس عدد الإشارات' % pid)
    off_keys = set((EL.official_overlay() or {}).keys())
    badv = [x['ticker'] for x in (q.get('signals') or [])
            if bool(x.get('verified')) != (x['ticker'] in off_keys)]
    chk(not badv, '%s: شارة التحقق مطابقة للملفات الرسمية' % pid + ('' if not badv else ': ' + ', '.join(badv)))
    if not (p.get('signals') or []):
        chk(bool(p.get('caveat_ar')) and bool((p.get('stats') or {}).get('last_signal')),
            '%s: فاضي — عنده caveat_ar و last_signal' % pid)

print('٤) ملفات الموقع سليمة')
for f in ('data/signal.json', 'data/history.json', 'data/live.json'):
    p = os.path.join(ROOT, f)
    try:
        d = json.load(open(p, encoding='utf-8'))
        chk(isinstance(d, dict), '%s JSON صالح' % f)
    except Exception as e:
        chk(False, '%s JSON بايظ (%s)' % (f, e))
sig = json.load(open(os.path.join(ROOT, 'data/signal.json'), encoding='utf-8'))
cfg = json.load(open(os.path.join(ROOT, 'site_config.json'), encoding='utf-8'))
chk(sig.get('engine', {}).get('config', {}).get('version') == cfg.get('version'),
    'نسخة الموقع في signal.json = نسخة site_config (%s)' % cfg.get('version'))
chk(sig.get('data_date') == last, 'data_date في signal.json (%s) = آخر جلسة في البيانات' % sig.get('data_date'))
chk(cfg['measured'].get('planning_r') is not None, 'رقم التوقع للتخطيط موجود (%sR) — مصدر واحد للهيرو والجدول' % cfg['measured'].get('planning_r'))
chk((sig.get('stats') or {}).get('per_year') is not None, 'رقم إشارات/سنة جاي من ملف التحليل (%s)' % (sig.get('stats') or {}).get('per_year'))
hist = json.load(open(os.path.join(ROOT, 'data/history.json'), encoding='utf-8'))
hrows = {(h['date'], h['ticker']): h for h in (hist.get('entries') or [])}
mismatch = []
for srow in (sig.get('signals') or []):
    h = hrows.get((sig.get('data_date'), srow['ticker']))
    if not h:
        mismatch.append('%s مش في السجل' % srow['ticker'])
        continue
    for k in ('entry', 'stop', 'target', 'risk'):
        if abs(float(h[k]) - float(srow[k])) > 1e-9:
            mismatch.append('%s %s: السجل %s ≠ الإشارة %s' % (srow['ticker'], k, h[k], srow[k]))
chk(not mismatch, 'أرقام السجل = أرقام جدول الإشارات' + ('' if not mismatch else ': ' + ' · '.join(mismatch)))
cl = sig.get('classification') or {}
chk(len(sig.get('signals') or []) == ((cl.get('qualified') or {}).get('count')),
    'عدد الإشارات في الجدول = بَكِت qualified في ملف التحليل (%d)' % len(sig.get('signals') or []))
chk(cl == (card.get('classification') or {}), 'بانل التصنيف منقول حرفيًا من ملف التحليل')
if cl:
    bsum = sum((cl.get(k) or {}).get('count') or 0 for k in ('qualified', 'watch', 'no_pattern', 'excluded'))
    chk(bsum == cl.get('total'), 'مجموع البَكِتات = %s (المجموع المحسوب %d)' % (cl.get('total'), bsum))
    chk((cl.get('watch') or {}).get('count') == len((card.get('watch') or {}).get('items') or []),
        'عدد «مراقبة» = طول ليستة تحت المراقبة (%d)' % len((card.get('watch') or {}).get('items') or []))

# ٣-هـ) السجل والمراجعة: منقولين حرفيًا من الملف، وكل صف فيه سبب خروج
lg = sig.get('log')
chk(isinstance(lg, list) and len(lg) > 0, 'السجل (log) منقول من ملف التحليل (%s جلسة)' % (len(lg) if isinstance(lg, list) else 0))
if isinstance(lg, list) and lg:
    chk(lg == (card.get('log') or []), 'السجل مطابق حرفيًا لملف التحليل')
    miss = [x.get('ticker') for s_ in lg for x in (s_.get('signals') or []) if not x.get('exit_reason_ar')]
    chk(not miss, 'كل صف في السجل فيه exit_reason_ar (%d ناقص)' % len(miss))
    empty = [s_.get('date') for s_ in lg if not (s_.get('signals') or [])]
    chk(all(isinstance(d, str) and len(d) == 10 for d in (s_.get('date') for s_ in lg)), 'كل جلسة في السجل ليها تاريخ كامل')
    print('    جلسات %d · إشارات %d · جلسات فاضية %d' % (len(lg), sum(len(s_.get('signals') or []) for s_ in lg), len(empty)))
rv = sig.get('review')
chk(isinstance(rv, dict) and rv, 'بلوك المراجعة (review) منقول من ملف التحليل')
if isinstance(rv, dict) and rv:
    chk(rv == (card.get('review') or {}), 'المراجعة مطابقة حرفيًا لملف التحليل')
    sm = rv.get('summary') or {}
    chk(sm.get('avg_r_closed') == (card.get('review') or {}).get('summary', {}).get('avg_r_closed'),
        'متوسط R لآخر الصفقات منقول زي ما هو (%s)' % sm.get('avg_r_closed'))
    print('    مراكز %d · مقفولة %d · كسر %d · متوسط R %s' % (len(rv.get('positions') or []), len(rv.get('closed') or []), len(rv.get('broken') or []), sm.get('avg_r_closed')))

# ٣-و) البَكِتات وليستاتها: كل رقم = طول ليسته بالظبط
cl2 = sig.get('classification') or {}
lists = cl2.get('lists') or {}
if lists:
    for k in ('qualified', 'watch', 'no_pattern', 'excluded'):
        cnt = (cl2.get(k) or {}).get('count')
        ln = len(lists.get(k) or [])
        chk(cnt == ln, 'بَكِت %s: الرقم %s = طول الليستة %d' % (k, cnt, ln))
    missing = [x.get('ticker') for k in lists for x in (lists.get(k) or []) if not x.get('reason_ar')]
    chk(not missing, 'كل صف في كل ليستة فيه reason_ar (%d ناقص)' % len(missing))
    fn2 = sig.get('funnel') or {}
    chk(fn2.get('classified') == sum((cl2.get(k) or {}).get('count') or 0 for k in ('qualified', 'watch', 'no_pattern', 'excluded')),
        'مجموع البَكِتات = classified (%s)' % fn2.get('classified'))
    print('    ليستات: %s' % {k: len(v) for k, v in lists.items()})
else:
    print('    مفيش classification.lists في الملف — الليستات مش هتفتح')

# ٤-ب) بحث الانفجارات: تسع بلوكات بترتيب القراءة، والعوامل ٦٣ مقسومة على أربع أحكام
import json as _j
_sp = _j.load(open(os.path.join(ROOT, 'data', 'spike_research.json'), encoding='utf-8'))
_bl = _sp.get('blocks') or []
chk(len(_bl) == 9, 'spike_research: ٩ بلوكات (%d)' % len(_bl))
chk([b.get('kind') for b in _bl].count('judgment') == 2, 'فيه بلوكين kind=judgment بس')
_fac = [b for b in _bl if b.get('id') == 'factors']
if _fac:
    rows = _fac[0].get('rows') or []
    chk(len(rows) == 63, 'العوامل ٦٣ صف (%d)' % len(rows))
    vs = set(r.get('verdict') for r in rows)
    chk(vs <= {'consistent', 'weak', 'noise', 'below_average'}, 'أحكام العوامل معروفة: %s' % sorted(vs))
    print('    عوامل: %s' % {v: sum(1 for r in rows if r.get('verdict') == v) for v in ('consistent', 'weak', 'noise', 'below_average')})
chk(bool(_sp.get('sources')), 'المصادر موجودة (%d)' % len(_sp.get('sources') or []))

# ٤-ج) مرشحي الانفجار: عدّادات الملف = صفوفه، وكل صف ليه نسبته
_sc = _j.load(open(os.path.join(ROOT, 'data', 'spike_candidates.json'), encoding='utf-8'))
_rows = _sc.get('rows') or []
_c = _sc.get('counts') or {}
chk(len(_rows) == (_c.get('score4', 0) + _c.get('score3', 0)), 'مرشحي الانفجار: صفوف %d = درجة٤+درجة٣ (%d)' % (len(_rows), _c.get('score4', 0) + _c.get('score3', 0)))
chk(all(r.get('rate_all_pct') is not None and r.get('rate_2022_2026_pct') is not None for r in _rows),
    'كل صف فيه نسبته (rate_all_pct و rate_2022_2026_pct)')
_sref = {r.get('score'): r for r in (_sc.get('score_reference') or [])}
chk(all(r.get('score') in _sref for r in _rows), 'كل درجة في الليستة ليها صف في score_reference')
chk(bool(_sc.get('caveat_ar')), 'التحذير موجود في الملف')
chk(all(r.get('rate_all_pct') != (_sref.get(r.get('score')) or {}).get('lift_all') for r in _rows),
    'عمود الرفع ≠ عمود الاحتمال (مش نفس الرقم مطبوع مرتين)')
chk(all((_sref.get(r.get('score')) or {}).get('lift_all') is not None and (_sref.get(r.get('score')) or {}).get('lift_2022_2026') is not None for r in _rows),
    'كل صف ليه lift_all و lift_2022_2026 من score_reference')
print('    الرفع: ' + ', '.join('%s: %.2f× / %.2f×' % (r['ticker'], (_sref.get(r['score']) or {}).get('lift_all') or 0, (_sref.get(r['score']) or {}).get('lift_2022_2026') or 0) for r in _rows[:3]))

print('    مرشحي الانفجار: %d صف · عدادات %s · متعلّمين «اجتهاد» %d' % (len(_rows), _c, sum(1 for r in _rows if r.get('ambiguous'))))

# ٥) الموقع بيقرا من ريبو الداتا — نطابق المنشور مع المحلي
PUBLISHED_BASE = os.environ.get('PUBLISHED_BASE', 'https://raw.githubusercontent.com/bebo698/egx-signals-data/main/')
print('٥) المطابقة مع الداتا المنشورة (%s)' % PUBLISHED_BASE)


def _fetch_json(name):
    import urllib.request
    try:
        with urllib.request.urlopen(PUBLISHED_BASE + name, timeout=20) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception as e:
        print('    تعذّر قراءة %s من العنوان المنشور: %s' % (name, e))
        return None


_pub_sig = _fetch_json('signal.json')
if _pub_sig is None:
    chk(False, 'الداتا المنشورة متاحة على العنوان العام (signal.json)')
else:
    _loc_sig = _j.load(open(os.path.join(ROOT, 'data', 'signal.json'), encoding='utf-8'))
    chk(_pub_sig.get('data_date') == _loc_sig.get('data_date'),
        'تاريخ الجلسة المنشور = المحلي (%s / %s)' % (_pub_sig.get('data_date'), _loc_sig.get('data_date')))
    chk(len(_pub_sig.get('signals') or []) == len(_loc_sig.get('signals') or []),
        'عدد الإشارات المنشور = المحلي (%d / %d)' % (len(_pub_sig.get('signals') or []), len(_loc_sig.get('signals') or [])))
    _pub_live = _fetch_json('live.json') or {}
    chk(bool(_pub_live.get('price_stamp') or _pub_live.get('generated_at')),
        'live.json المنشور فيه وقت سعر')
    _loc_lessons_path = os.path.join(ROOT, 'data', 'lessons.json')
    if os.path.exists(_loc_lessons_path):
        _loc_lessons = _j.load(open(_loc_lessons_path, encoding='utf-8'))
        _pub_lessons = _fetch_json('lessons.json')
        chk(isinstance(_pub_lessons, list) and len(_pub_lessons) == len(_loc_lessons),
            'عدد الدروس المنشور = المحلي (%s / %s)' % (len(_pub_lessons or []), len(_loc_lessons)))

print()
if fails:
    print('فشل %d فحص:' % len(fails))
    for f in fails:
        print('  - ' + f)
    sys.exit(1)
print('كله تمام — جاهز للرفع.')
sys.exit(0)
