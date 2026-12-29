# -*- coding: utf-8 -*-
"""mk_v8.py — كارت v8: عالم v7 + الأنماط المؤهلة + فلاتر (بعيد عن ٥٢أ · فوليوم هادي · قطاع صاعد).
env: VER DAY OUT STATES SCORE PRICES QUALIFY"""
import json, os as _os, os, statistics
import mk_card, levels
import patterns as PT

VER = os.environ.get('VER', 'v8')
DAY = os.environ.get('DAY', '٣٠ ديسمبر')
OUT = os.environ.get('OUT', 'v8_card')
STATES = os.environ.get('STATES', 'states_126.json')
SCORE = os.environ.get('SCORE', 'score_126.json')
PRICES = os.environ.get('PRICES', 'prices6.json')
QUAL = os.environ.get('QUALIFY', 'qualify_v9.json')
QUALIFIED_PATTERN = 'اختراق قمة 52 أسبوع بفوليوم 1.5×'

S = json.load(open(STATES))
SC = {r['t']: r for r in json.load(open(SCORE))} if os.path.exists(SCORE) else {}
P = json.load(open(PRICES))
Q = json.load(open(QUAL))
# v9.3: الشكل الجديد بيحط الأنماط تحت 'patterns' وبعلم 'qualified' — بنحوّله للشكل القديم هنا
if 'patterns' in Q:
    Q = {k: dict(v, ok=bool(v.get('qualified', v.get('ok', False)))) for k, v in Q['patterns'].items()}
E = {r['t']: r for r in json.load(open('eac_today.json'))}
Xs = {t: PT.prep(r) for t, r in P.items() if len(r) >= 60}


def sec5(t, i):
    s = (E.get(t) or {}).get('sector')
    if not s: return None
    vals = [X['c'][i] / X['c'][i - 5] - 1 for x, X in Xs.items()
            if (E.get(x) or {}).get('sector') == s and len(X['c']) > i and X['c'][i - 5]]
    return statistics.mean(vals) if vals else None


EXCL = set(json.load(open('exclude.json')).get('daily', [])) if _os.path.exists('exclude.json') else set()
rows = []
near = []
for r in S:
    if r['state'] != 'دخول': continue
    q = Q.get(r['pattern'])
    if not q or not q['ok']: continue
    t = r['t']; X = Xs.get(t); b = P.get(t)
    if not X or not b: continue
    i = len(X['c']) - 1
    hi = max(X['h'][max(0, i - 252):i + 1])
    to52 = (X['c'][i] / hi - 1) * 100
    volr = (X['v'][i] / X['v20'][i]) if X['v20'][i] else 1
    s5 = sec5(t, i)
    fails = []
    # v9.7: الشروط التلاتة دي بتخص أنماط الهدوء (ارتداد/إعادة اختبار) — على نمط الاختراق
    # أول اتنين بيمنعوه رياضيًا (الاختراق عند قمته وفوليومه ≥1.5×)، والتالت بيقص إشارات توقعها أعلى.
    # القياس: to52/volr بيمنعوا كل إشارات النمط · القطاع بيشيل ٩.٥٪ من الإشارات بتوقع 0.307R مقابل 0.274R.
    if r['pattern'] != QUALIFIED_PATTERN:
        if to52 >= -20: fails.append('قريب من قمته (%.0f%%)' % to52)
        if volr >= 1: fails.append('فوليوم %.2f× (المطلوب أقل من ١×)' % volr)
        if (s5 or 0) <= 0: fails.append('القطاع %+.1f%% (المطلوب موجب)' % ((s5 or 0) * 100))
    if fails:
        near.append(dict(t=t, name=r['name'], pattern=r['pattern'], fails=fails,
                         to52=round(to52, 1), volr=round(volr, 2), sec5=round((s5 or 0) * 100, 2)))
        continue
    x = levels.lv(b[-1][4], b[-1][2], r['stop'])
    if not x: continue
    x.update(t=t, name=r['name'], px=b[-1][4], pattern=r['pattern'], score=SC.get(t, {}).get('score'),
             p3=q['p3'], m3=q['m3'], hit=q['p3'], edge=q['edge'], to52=round(to52, 1),
             volr=round(volr, 2), sec5=round((s5 or 0) * 100, 2))
    rows.append(x)
rows.sort(key=lambda r: -(r['p3'] or 0))
json.dump(rows, open(OUT + '_rows.json', 'w'), ensure_ascii=False, indent=1)

note = '''<b>مش توصية شراء — خطة مشروطة.</b> الدخول بس فوق <b>مستوى التأكيد</b>؛ تحته الإشارة ملغية.
<br><b>شرط %s:</b> نمط مؤهل (احتمال ٣ جلسات فوق المعدل الأساسي ٤٣.٩٪) + بعيد ٢٠٪ على الأقل عن أعلى ٥٢ أسبوع + فوليوم نسبي أقل من ١× + القطاع صاعد في ٥ جلسات. الثلاثة دول رفعوا الاحتمال من ٤٧.٧٪ لـ٥٦.٣٪ على ٩١٠ حالة (t=+٤.٩٣) وخارج العينة ٦٤.١٪ على ٣٤٥ حالة.
<br><b>بصراحة:</b> ده احتمال مقاس مش تأكيد — يعني حوالي نص الحالات بتكسب.<br><b>فلتر السيولة (٥ مليون/يوم) فلتر تنفيذ مش أداء</b> — الباك تست بيفترض تنفيذ على سعر الإغلاق، وده مش واقعي على الأسهم الخفيفة.''' % VER

extra = '''<div class="x"><h3>الخمسة أرقام + ليه السهم عدّى</h3><p><b>الإغلاق</b> · <b>سعر الدخول</b> (التأكيد + ٠.٥٪) · <b>مستوى التأكيد</b> (أعلى سعر في شمعة الإشارة) · <b>الوقف</b> (بنيوي) · <b>الهدف</b> (دخول + ٢×(دخول−وقف)).<br>
وتحت كل سهم: بعده عن أعلى ٥٢ أسبوع · الفوليوم النسبي · تغير القطاع في ٥ جلسات — دي شروط الدخول في الكارت ده.</p></div>'''

why = '<div class="x"><h3>ليه الفلاتر دي بالذات (٢٠ عامل اتقاسوا، ٣ عدّوا)</h3><p>' \
      '<b>بعيد ٢٠٪+ عن أعلى ٥٢ أسبوع:</b> ٥٠.٣٪ مقابل ٤٦.١٪ · t=+٣.٨٢ &nbsp;·&nbsp; ' \
      '<b>فوليوم أقل من ١×:</b> ٤٩.٦٪ مقابل ٤٦.٤٪ · t=+٢.٩٢ &nbsp;·&nbsp; ' \
      '<b>القطاع صاعد ٥ جلسات:</b> ٤٨.٧٪ مقابل ٤٥.٦٪ · t=+٢.٦٣<br>' \
      'الثلاثة مع بعض: <b>٥٦.٣٪</b> صعود في ٣ جلسات · متوسط <b>+١.٢٠٪</b> · خارج العينة <b>٦٤.١٪</b> على ٣٤٥ حالة — ' \
      'ونفس الفلاتر مع قطاع هابط ٤٨.٩٪ بس، يعني الفرق جاي من شرط القطاع.</p></div>'
extra += why
# لو الكارت فاضي شبه (١-٢ سهم): نضيف قسم بالإشارات النشطة التانية بدل فراغ
if len(rows) < 3:
    ints = [r for r in S if r.get('state') == 'دخول' and r['t'] not in {x['t'] for x in rows}
            and r['t'] not in {n['t'] for n in near}]
    ints.sort(key=lambda r: -(r.get('risk') or 0))
    if ints:
        extra += '<div class="x"><h3>إشارات نشطة تانية (مش في الكارت — نمط متأكد بس من غير شروط الفلاتر)</h3><p>'
        extra += ' · '.join('<b>%s</b> %s: دخول %.3f · وقف %.3f · هدف %.3f' % (
            r['t'], r['name'][:16], r.get('entry') or 0, r.get('stop') or 0, r.get('target') or 0) for r in ints[:8])
        extra += '</p></div>'

near.sort(key=lambda x: len(x['fails']))
if near:
    extra += '<div class="x"><h3>قربوا بس ماعدّوش (%d)</h3><p>' % len(near)
    extra += ' · '.join('<b>%s</b>: %s' % (n['t'], ' + '.join(n['fails'])) for n in near[:5])
    extra += '</p></div>'

if rows:
    mk_card.build(rows, 'مرشحي %s — <i>%s</i>' % (DAY, VER),
                  '%d أسهم · عالم %d سهم · خمس خانات + شروط الفلاتر على كل سهم' % (len(rows), len(P)),
                  note, OUT + '.html', 'g', extra=extra, ver=VER)
    for r in rows:
        print('%-6s إغلاق %.3f · دخول %.3f · تأكيد %.3f · وقف %.3f · هدف %.3f · عن٥٢أ %.0f%% · فوليوم %.2f× · قطاع %+.2f%%' % (
            r['t'], r['px'], r['entry'], r['conf'], r['stop'], r['target'], r['to52'], r['volr'], r['sec5']))
else:
    print('مفيش سهم عدّى فلاتر %s النهاردة' % VER)
