# -*- coding: utf-8 -*-
"""mk_card.py — قالب الكارت الموحّد (RULES §1, §2, §3).
كل صف لازم يحمل الأربعة: دخول · تأكيد · وقف · هدف."""
import json

CSS = '''*{margin:0;padding:0;box-sizing:border-box}
html,body{width:1080px;height:1080px;overflow:hidden}
body{background:#070c17;color:#eaf1fa;font-family:"Noto Naskh Arabic","DejaVu Sans",sans-serif;padding:22px 24px 12px;display:flex;flex-direction:column;
background-image:radial-gradient(700px 420px at 84% 0%,rgba(56,120,255,.13),transparent 70%),radial-gradient(600px 400px at 6% 100%,rgba(52,211,153,.09),transparent 70%)}
.top{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:9px;gap:12px}
h1{font-size:24px;font-weight:800;line-height:1.22} h1 i{font-style:normal;color:#34d399} h1 i.r{color:#f5a524}
.sub{font-size:12px;color:#8ba0bd;margin-top:4px;line-height:1.45}
.dots{display:flex;gap:8px;padding-top:6px;flex:0 0 auto} .dots i{width:11px;height:11px;border-radius:50%;display:block}
.dots i:nth-child(1){background:#ef4444}.dots i:nth-child(2){background:#f5a524}.dots i:nth-child(3){background:#34d399}
.b{background:linear-gradient(180deg,#0b1c2c,#0a1622);border:1px solid #2a4a68;border-radius:11px;padding:8px 12px;margin-bottom:7px}
.h{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.nm{font-size:17px;font-weight:800} .nm s{text-decoration:none;color:#8ba0bd;font-size:11.5px;font-weight:600}
.ed{font-size:20px;font-weight:800;font-variant-numeric:tabular-nums}
.ed.g{color:#34d399} .ed.w{color:#f5a524} .ed.r{color:#fb7185}
.p{font-size:11.5px;color:#9fb3cc;margin-top:1px}
.p b{color:#eaf1fa}
.nums{display:flex;gap:5px;margin-top:6px}
.c{flex:1;background:#081422;border:1px solid #1e3350;border-radius:8px;padding:4px 5px;text-align:center}
.c span{display:block;font-size:10px;color:#7f93b0;line-height:1.2}
.c b{font-size:14px;font-weight:800;font-variant-numeric:tabular-nums;color:#eaf1fa}
.c.p b{color:#eaf1fa} .c.k{background:#0d2233;border-color:#2f5f86} .c.k b{color:#5eb8ff}
.c.s b{color:#fb7185} .c.t b{color:#34d399}
.x{background:#0b1727;border:1px solid #1e3350;border-radius:11px;padding:9px 13px;margin-top:2px}
.x h3{font-size:13px;color:#5eb8ff;margin-bottom:4px;font-weight:700}
.x p{font-size:11.5px;color:#9fb3cc;line-height:1.6} .x p b{color:#eaf1fa}
body.sparse .b{padding:11px 13px;margin-bottom:9px}
body.sparse .nm{font-size:19px} body.sparse .ed{font-size:23px}
body.sparse .p{font-size:12.5px;margin-top:3px}
body.sparse .nums{margin-top:7px} body.sparse .c{padding:5px 8px} body.sparse .c b{font-size:16.5px} body.sparse .c span{font-size:10.5px}
body.sparse .x{padding:9px 13px} body.sparse .x p{font-size:11.5px}
body.dense .b{padding:6px 10px;margin-bottom:5px}
body.dense .nm{font-size:15.5px} body.dense .ed{font-size:18px}
body.dense .p{font-size:11px} body.dense .nums{margin-top:4px}
body.dense .c{padding:3px 6px} body.dense .c b{font-size:12.5px} body.dense .c span{font-size:9.5px}
body.dense .close{font-size:10.5px;line-height:1.45;padding:7px 11px}
.close{margin-top:auto;background:#0b1727;border:1px solid #1e3350;border-radius:11px;padding:8px 12px;font-size:11px;color:#93a8c4;line-height:1.5}
.close b{color:#f5a524}
.brand{text-align:left;font-size:10px;color:#46587a;letter-spacing:.8px;margin-top:3px;font-weight:600}'''

def fmt(x):
    if x is None: return '—'
    if x >= 100: return '%.2f' % x
    if x >= 10: return '%.2f' % x
    return '%.3f' % x

def block(r, cls='g', idx=None):
    nm = ('%s · ' % idx if idx else '') + r['t']
    return '''<div class="b"><div class="h"><div class="nm">%s <s>%s</s></div><div class="ed %s" dir="ltr">%+.2f%%</div></div>
<div class="p">%s · مخاطرة <b dir="ltr">%.1f%%</b> · درجة v3 <b dir="ltr">%s</b> · احتمال ٣ جلسات <b dir="ltr">%s%%</b> · متوسط ٣ جلسات <b dir="ltr">%s</b></div>
<div class="nums">
<div class="c p"><span>الإغلاق</span><b dir="ltr">%s</b></div>
<div class="c k"><span>سعر الدخول</span><b dir="ltr">%s</b></div>
<div class="c k"><span>مستوى التأكيد</span><b dir="ltr">%s</b></div>
<div class="c s"><span>الوقف</span><b dir="ltr">%s</b></div>
<div class="c t"><span>الهدف</span><b dir="ltr">%s</b></div>
</div></div>''' % (nm, r['name'], cls, r['edge'], r['pattern'], r['risk'], r['score'],
                   ('%.1f' % r['p3']) if r.get('p3') is not None else '—',
                   ('%+.2f%%' % r['m3']) if r.get('m3') is not None else '—',
                   fmt(r.get('px')), fmt(r['entry']), fmt(r['conf']), fmt(r['stop']), fmt(r['target']))

def build(rows, title, sub, note, out, cls='g', numbered=True, extra='', ver='v3'):
    body = ''.join(block(r, cls, i if numbered else None) for i, r in enumerate(rows, 1))
    dens = ' class="dense"' if len(rows) >= 6 else (' class="sparse"' if len(rows) <= 5 else '')
    html = '''<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8"><style>%s</style></head><body%s>
<div class="top"><div><h1>%s</h1><div class="sub">%s</div></div>
<div class="dots"><i></i><i></i><i></i></div></div>
%s%s
<div class="close">%s<div class="brand">بيبو %s · قالب موحّد: إغلاق · دخول · تأكيد · وقف · هدف</div></div></body></html>''' % (CSS, dens, title, sub, body, extra, note, ver)
    open(out, 'w').write(html)
    return out
