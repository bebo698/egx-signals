# -*- coding: utf-8 -*-
"""مصادر الأسعار — الأساسي والبديل، بنفس شكل الجدول اللي المحرك بيفهمه.

كل مصدر بيرجع:
  dict(source=..., table={ticker: {name, sector, last, prev, high, low, volume, turnover}},
       stamp='YYYY-MM-DD HH:MM:SS' أو None, note=...)

الأساسي: eac-finance.com — المحلّل بتاع المحرك نفسه (bibo/fetch.py) عشان مفيش نسختين.
البديل: TradingView scanner (JSON، ٢٩٩ سهم، تأخير معلن ١٥ دقيقة).
"""
import json
import re
import urllib.request

UA = 'Mozilla/5.0 (compatible; egx-signals/1.0; +https://github.com/)'
EAC_URL = 'https://eac-finance.com/en/sectors-en/'
TV_URL = 'https://scanner.tradingview.com/egypt/scan'
TV_COLS = ['name', 'description', 'close', 'open', 'high', 'low', 'volume', 'change']

STAMP_RE = [
    re.compile(r'Last updated:\s*</span>\s*<strong>\s*([0-9]{4}-[0-9]{2}-[0-9]{2})[ T]([0-9:]{8})'),
    re.compile(r'Last updated:[^0-9]{0,40}([0-9]{4}-[0-9]{2}-[0-9]{2})[ T]([0-9:]{8})'),
]


def _get(url, timeout=45):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'en'})
    return urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', 'ignore')


def fetch_eac(timeout=45):
    from bibo import fetch as F          # محلّل المحرك — مش نسخة تانية
    table = F.fetch_table(timeout=timeout)
    if not table:
        raise RuntimeError('eac رجّع جدول فاضي')
    stamp = None
    try:
        html = _get(EAC_URL, timeout=timeout)
        for rx in STAMP_RE:
            m = rx.search(html)
            if m:
                stamp = '%s %s' % (m.group(1), m.group(2))
                break
    except Exception:
        stamp = None
    return dict(source='eac-finance.com', table=table, stamp=stamp,
                note='مصدر مجاني غير رسمي · تأخير معلن ١٥ دقيقة')


def fetch_tradingview(timeout=45):
    body = json.dumps({
        'filter': [{'left': 'exchange', 'operation': 'in_range', 'right': ['EGX']}],
        'options': {'lang': 'en'},
        'markets': ['egypt'],
        'columns': TV_COLS,
        'sort': {'sortBy': 'name', 'sortOrder': 'asc'},
        'range': [0, 400],
    }).encode()
    req = urllib.request.Request(TV_URL, data=body, headers={
        'User-Agent': UA, 'Content-Type': 'application/json', 'Accept': 'application/json'})
    d = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    table = {}
    for row in d.get('data', []):
        v = dict(zip(TV_COLS, row['d']))
        t = (v.get('name') or '').upper()
        if not t or v.get('close') is None:
            continue
        vol = v.get('volume')
        table[t] = dict(name=v.get('description') or t, sector='', last=v['close'],
                        prev=v.get('open'), high=v.get('high'), low=v.get('low'), volume=vol,
                        turnover=(v['close'] * vol) if vol else None)
    if not table:
        raise RuntimeError('tradingview رجّع جدول فاضي')
    return dict(source='tradingview.com', table=table, stamp=None,
                note='مصدر بديل · تأخير معلن ١٥ دقيقة · قيمة التداول محسوبة سعر×كمية')


def fetch_any(timeout=45):
    """بيرجع (result, attempts) — attempts فيها سبب فشل كل مصدر جربه."""
    attempts = []
    for fn in (fetch_eac, fetch_tradingview):
        try:
            res = fn(timeout=timeout)
            res['attempts'] = attempts
            return res, attempts
        except Exception as e:
            attempts.append('%s: %s' % (fn.__name__.replace('fetch_', ''), str(e)[:200]))
    return None, attempts
