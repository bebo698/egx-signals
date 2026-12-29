# محرك البورصة المصرية — حزمة v9.1

حزمة مستقلة: كل الملفات جواها، مفيش اعتماد على مجلد برّه.

## التشغيل
```bash
python3 states.py                 # حالات الأسهم من آخر إغلاق (يحتاج prices6.json)
python3 -m bibo.daily --no-fetch  # اليوم كامل: حالات → درجات → كارت → تقرير
python3 intraday.py               # ماسح لحظي (وقت الجلسة)
python3 intraday.py --summary     # ملخص آخر الجلسة
python3 momentum.py               # سجل الأنماط الجديدة (سجل فقط، مش كارت)
python3 momentum.py --report      # تقدم التتبع من ١٠٠
```

## الملفات
- `states.py` · `filters.py` · `patterns.py` — بناء الحالات والفلاتر وكتالوج الأنماط.
- `mk_v8.py` · `mk_card.py` · `render2.py` — كارت المرشحين وصورته.
- `score.py` · `score_univ.py` — درجات الترتيب.
- `momentum.py` — سجل عيلة الأنماط الجديدة.
- `intraday.py` — الماسح اللحظي.
- `bibo/` — الحزمة: fetch · pipeline · daily · report · exits · horizons · run_daily · store.
- `names.py` · `dict.py` · `levels.py` — الأسماء ومستويات الدخول/الوقف.
- `qualify_v9.json` — قياس كل الأنماط، وفي `"qualified"` لكل نمط (نمط واحد بس `true`) + `"qualification_rule"` في الجذر.
- `egx30_daily.json` — تاريخ مؤشر EGX30 الرسمي.
- `prices6.json` · `eac_today.json` — بيانات تشغيل مشحونة.
- `states_today.json` · `states_126.json` · `score_126.json` **مش مشحونين** — بيتولدوا محليًا بـ`states.py`/`score_univ.py` في كل تشغيل (عشان محدش يقرا رقم قديم).
- `positions.csv` · `momentum_log.csv` — المراكز وسجل الأنماط الجديدة.

## قيود لازم تتعرف
1. **تغطية البيانات:** ١٢٩ سهم من ٢٨٤ مدرج. ٩٩ سهم تاريخهم يبدأ من ديسمبر ٢٠٢٤، فالفترة ٢٠٢٢–٢٤ ممثلة في ٢٦ سهم بس.
2. **البنشمارك:** EGX30 الرسمي.
3. **فلتر السيولة فلتر تنفيذ** مش أداء.
4. **الأسعار اللحظية** من مصادر مجانية — التأخير ممكن يوصل ١٥ دقيقة، ومش مصدر رسمي.
5. الأرقام كلها احتمالات مقاسة، مش توصية شراء أو بيع.
