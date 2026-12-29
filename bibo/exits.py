# -*- coding: utf-8 -*-
"""bibo.exits — قاعدة الخروج المعتمدة (RULES §14).

هدف → قفل · وقف → قفل · ولا ده ولا ده بعد ٣ جلسات → قفل على إغلاق الجلسة التالتة.
مفيش صف يفضل مفتوح للأبد: كل صف بياخد نتيجة نهائية.
"""

SESSIONS = 3


def apply_exit(bars, entry, stop, target, sessions=SESSIONS):
    """bars: [[date,o,h,l,c,v], ...] بترتيب زمني، وأول شمعة فيها هي أول جلسة بعد الإشارة.
    بيرجع dict(kind, ret, day, price) — kind: هدف · وقف · منتهي بالزمن · لم تبدأ."""
    if not bars:
        return dict(kind='لم تبدأ', ret=None, day=0, price=None)
    for k, b in enumerate(bars[:sessions], start=1):
        low, high = b[3], b[2]
        if low <= stop:
            return dict(kind='وقف', ret=(stop / entry - 1) * 100, day=k, price=stop)
        if high >= target:
            return dict(kind='هدف', ret=(target / entry - 1) * 100, day=k, price=target)
    if len(bars) < sessions:
        last = bars[-1]
        return dict(kind='مفتوح', ret=(last[4] / entry - 1) * 100, day=len(bars), price=last[4])
    last = bars[sessions - 1]
    return dict(kind='منتهي بالزمن', ret=(last[4] / entry - 1) * 100, day=sessions, price=last[4])


def is_final(kind):
    return kind in ('هدف', 'وقف', 'منتهي بالزمن')
