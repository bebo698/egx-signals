# -*- coding: utf-8 -*-
"""حاجز: لو إعادة بناء prices_merged.json قصّت بارات، رجّع النسخة القديمة.

المشكلة اللي بيمنعها: لو ملف مصدر ناقص (officialN مثلاً)، build_card_rows بيبني
prices_merged من اللي موجود، فالسوق بيخسر تاريخ من غير ما حد ياخد باله.
"""
import json, os, shutil, sys

OLD = '/tmp/pm_before.json'
NEW = 'prices_merged.json'


def bars(p):
    try:
        d = json.load(open(p, encoding='utf-8'))
        return sum(len(v) for v in d.values())
    except Exception:
        return None


def main():
    old, new = bars(OLD), bars(NEW)
    print('prices_merged bars: before=%s after=%s' % (old, new))
    if old and new and new < old * 0.99:
        shutil.copyfile(OLD, NEW)
        print('WARN: إعادة البناء قصّت %d بار — رجّعت النسخة القديمة' % (old - new))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
