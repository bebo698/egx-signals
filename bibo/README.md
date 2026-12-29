# bibo — حزمة الخروج والتقييم اليومي

قاعدة الخروج المعتمدة (RULES §14): هدف → قفل · وقف → قفل · ولا ده ولا ده بعد **٣ جلسات** → قفل على إغلاق الجلسة التالتة.
مفيش صف يفضل مفتوح للأبد. التعادل عند 1R مرفوض بالأرقام.

## التشغيل
```
python3 -m bibo.run_daily
```
أو من بايثون:
```python
from bibo import run_daily
run_daily()                                  # بيقرأ predictions_dual.csv + أحدث ملف أسعار
run_daily(prices_path='prices6.json', sessions=3)
```

## الملفات
- `exits.py` — `apply_exit(bars, entry, stop, target, sessions=3)` بترجع `kind` (هدف/وقف/منتهي بالزمن/مفتوح) و`ret` و`day` و`price`.
- `store.py` — قراءة/كتابة السجل، اختيار أحدث ملف أسعار، جلب الشموع بعد تاريخ الإشارة.
- `run_daily.py` — الدالة الواحدة اللي بتقفل كل الصفوف المفتوحة وترجع ملخص: `rows · closed_now · final · still_open · missing`.
