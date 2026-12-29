#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""verify_card_rows.py — مقارنة حقل بحقل بين نسختين من card_rows.json.

    python3 scripts/verify_card_rows.py card_rows.json card_rows_generated.json

بيخرج 0 لو النسختين متطابقتين، و1 لو فيه أي اختلاف — عشان الوركفلو يفشل بصوت عالي
بدل ما ينشر رقمين لنفس السهم. المقارنة على كل الحقول، مش قايمة مختارة.
"""
import json
import sys

TOL = 1e-9


def load(p):
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def walk(a, b, path, out):
    if type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        out.append('%s: النوع مختلف (%s ≠ %s)' % (path, type(a).__name__, type(b).__name__))
        return
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                out.append('%s.%s: موجود في النسخة الجديدة بس' % (path, k))
            elif k not in b:
                out.append('%s.%s: ناقص في النسخة الجديدة' % (path, k))
            else:
                walk(a[k], b[k], '%s.%s' % (path, k), out)
        return
    if isinstance(a, list):
        if len(a) != len(b):
            out.append('%s: العدد مختلف (%d ≠ %d)' % (path, len(a), len(b)))
        for i in range(min(len(a), len(b))):
            walk(a[i], b[i], '%s[%d]' % (path, i), out)
        return
    if isinstance(a, bool) or isinstance(b, bool):
        if a != b:
            out.append('%s: %s ≠ %s' % (path, a, b))
        return
    if isinstance(a, (int, float)):
        if abs(float(a) - float(b)) > TOL:
            out.append('%s: %s ≠ %s' % (path, a, b))
        return
    if a != b:
        out.append('%s: «%s» ≠ «%s»' % (path, a, b))


def main():
    if len(sys.argv) != 3:
        print('الاستخدام: verify_card_rows.py <المرجع> <المولّد>')
        return 2
    a, b = load(sys.argv[1]), load(sys.argv[2])
    diffs = []
    walk(a, b, 'card', diffs)
    if diffs:
        print('اختلاف بين النسختين — %d حقل:' % len(diffs))
        for d in diffs[:60]:
            print('  - ' + d)
        if len(diffs) > 60:
            print('  ... و%d اختلاف كمان' % (len(diffs) - 60))
        return 1
    print('النسختين متطابقتين في كل الحقول ✔')
    return 0


if __name__ == '__main__':
    sys.exit(main())
