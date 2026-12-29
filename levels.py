# -*- coding: utf-8 -*-
"""levels.py — الأربعة أرقام الإلزامية لأي سهم: دخول · تأكيد · وقف · هدف.
مستوى التأكيد = أعلى سعر في شمعة الإشارة (كسر أمس).
سعر الدخول = التأكيد + ٠.٥٪ (سعر الأمر) — أو الافتتاح لو افتتح فوقه.
الوقف بنيوي من النمط. الهدف = دخول + 2×(دخول−وقف)."""
BUF = 0.005

def tick(x):
    if x >= 10: return round(x, 2)
    return round(x, 3)

def lv(px, hi, stop, R=2.0):
    conf = tick(hi)
    entry = tick(conf * (1 + BUF))
    if entry <= stop: return None
    tgt = tick(entry + R * (entry - stop))
    return dict(conf=conf, entry=entry, stop=tick(stop), target=tgt,
                risk=round((entry - stop) / entry * 100, 1),
                gap=round((entry / px - 1) * 100, 2))

if __name__ == '__main__':
    import json
    P = json.load(open('prices4.json'))
    C = json.load(open('cands29.json'))
    out = []
    for r in C:
        b = P[r['t']]; px, hi = b[-1][4], b[-1][2]
        x = lv(px, hi, r['stop']); x.update(t=r['t'], name=r['name'], px=px, pattern=r['pattern'],
            edge=r['edge'], score=r['score'], hit=r['hit'])
        out.append(x)
        print('%-6s إغلاق %8.2f | تأكيد %8.3f | دخول %8.3f (%+.1f%%) | وقف %8.3f | هدف %8.3f | مخاطرة %.1f%%' % (
            r['t'], px, x['conf'], x['entry'], x['gap'], x['stop'], x['target'], x['risk']))
    json.dump(out, open('levels29.json', 'w'), ensure_ascii=False, indent=1)
