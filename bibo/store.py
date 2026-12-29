# -*- coding: utf-8 -*-
"""bibo.store — قراءة/كتابة سجل التوقعات (predictions_dual.csv) وتحديث الصفوف المفتوحة."""
import csv, json, os

FIELDS = ['date', 'ticker', 'name', 'state', 'pattern', 'v3', 'v5', 'v6', 'entry', 'conf', 'entry_cf',
          'stop', 'target', 'target_cf', 'result_10d', 'ret_pct', 'result_cf', 'ret_cf', 'notes',
          'exit_kind', 'exit_day', 'exit_price', 'atr14', 'atr_stop_15', 'atr_stop_20',
          'risk_atr15_pct', 'risk_atr20_pct']


def load_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return list(csv.DictReader(f))


def save_csv(path, rows):
    keys = list(rows[0].keys()) if rows else FIELDS
    for k in FIELDS:
        if k not in keys:
            keys.append(k)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)


def load_prices(path):
    return json.load(open(path))


def newest_prices(*cands):
    best, bd = None, ''
    for f in cands:
        if not os.path.exists(f):
            continue
        try:
            d = json.load(open(f))
        except Exception:
            continue
        last = max((b[-1][0] for b in d.values() if b), default='')
        if last > bd:
            bd, best = last, f
    return best


def bars_after(prices, ticker, date):
    rows = prices.get(ticker) or []
    return [r for r in rows if r[0] > date]
