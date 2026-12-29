# -*- coding: utf-8 -*-
"""bibo.daily — أمر واحد بيشغّل اليوم كله.

    python3 -m bibo.daily                     # سحب الأسعار → حالات → درجات → كارت → سجل → تقرير
    python3 -m bibo.daily --no-fetch          # من غير سحب (لو الشمعة متضافة)
    python3 -m bibo.daily --with-patterns     # يعيد قياس كتالوج الأنماط كمان (ثقيل)
    python3 -m bibo.daily --date 2026-12-28 --next-day "٣٠ ديسمبر"
"""
import argparse, datetime, json, os

from . import fetch, pipeline, report
from .run_daily import run_daily as resolve_daily

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AR_DAYS = ['١', '٢', '٣', '٤', '٥', '٦', '٧', '٨', '٩', '١٠', '١١', '١٢', '١٣', '١٤', '١٥', '١٦', '١٧',
           '١٨', '١٩', '٢٠', '٢١', '٢٢', '٢٣', '٢٤', '٢٥', '٢٦', '٢٧', '٢٨', '٢٩', '٣٠', '٣١']
AR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']


def ar_date(d):
    return '%s %s' % (AR_DAYS[d.day - 1], AR_MONTHS[d.month - 1])


def run_all(date=None, next_day=None, do_fetch=True, with_patterns=False, do_card=True, do_report=True):
    log = []
    d = datetime.date.fromisoformat(date) if date else datetime.date.today()

    if do_fetch:
        try:
            added, skipped, dt, stale = fetch.append_bar(date=d.isoformat())
            log.append('أسعار: أضفت %d شمعة · تجاهلت %d · بيانات مكررة (مصدر لم يتحدث) %d · تاريخ %s' % (added, skipped, stale, dt))
        except Exception as e:
            log.append('أسعار: فشل السحب (%s) — شغّلت على الملف الحالي' % str(e)[:120])
    if with_patterns:
        log.append('أنماط: %s' % pipeline.patterns())
    log.append('حالات: %s' % pipeline.states())
    log.append('درجات: %s' % pipeline.score())
    if do_card:
        nd = next_day or ar_date(d + datetime.timedelta(days=1))
        out = pipeline.card(nd)
        log.append('كارت %s: %s' % (nd, out.replace('\n', ' | ')[:300]))
        if os.path.exists(os.path.join(BASE, 'cand8.html')):
            pipeline.render('cand8.html', '/downloads/cand8.png')
            log.append('صورة: /downloads/cand8.png')
        pipeline.dual_log(d.isoformat())
        log.append('سجل: dual_log2')
    res = resolve_daily(verbose=False)
    log.append('خروج: %s' % res)
    if do_report:
        txt = report.build(d.isoformat())
        log.append('تقرير: report_today.txt (%d سطر)' % len(txt.splitlines()))
    summary = '\n'.join(log)
    open(os.path.join(BASE, 'daily_run.log'), 'w').write(summary)
    print(summary)
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--date')
    ap.add_argument('--next-day')
    ap.add_argument('--no-fetch', action='store_true')
    ap.add_argument('--with-patterns', action='store_true')
    ap.add_argument('--no-card', action='store_true')
    ap.add_argument('--no-report', action='store_true')
    a = ap.parse_args()
    run_all(date=a.date, next_day=a.next_day, do_fetch=not a.no_fetch,
            with_patterns=a.with_patterns, do_card=not a.no_card, do_report=not a.no_report)
