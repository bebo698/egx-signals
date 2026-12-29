#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""بيقرر الوركفلو يعمل إيه في الفاير ده — بوقت القاهرة مش UTC.

cron في GitHub Actions بيتعامل بـUTC وبيفرق ساعة بين الشتا والصيف (مصر بقت بتطبّق
التوقيت الصيفي). فالفايرين بيغطوا الاتنين، والقرار هنا بالتوقيت المحلي:

  09:45–14:40 القاهرة → intraday   (الجلسة 10:00–14:30)
  14:41–17:00 القاهرة → daily      (بعد الإغلاق)
  غير كده              → skip
"""
import datetime
from zoneinfo import ZoneInfo

SESSION_DAYS = {6, 0, 1, 2, 3}
now = datetime.datetime.now(ZoneInfo('Africa/Cairo'))
mode = 'skip'
if now.weekday() in SESSION_DAYS:
    t = now.time()
    if datetime.time(9, 45) <= t <= datetime.time(14, 40):
        mode = 'intraday'
    elif datetime.time(14, 41) <= t <= datetime.time(17, 0):
        mode = 'daily'
print('mode=%s' % mode)
print('cairo_now=%s' % now.strftime('%Y-%m-%d %H:%M'))
