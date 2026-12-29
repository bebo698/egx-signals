# -*- coding: utf-8 -*-
"""bibo.fetch — سحب جدول السوق الحيّ من eac وإضافة شمعة الجلسة لعالم v7."""
import json, os, re, subprocess, urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = 'https://eac-finance.com/en/sectors-en/'


def _num(s):
    try:
        return float((s or '').replace(',', '').replace('%', ''))
    except Exception:
        return None


def fetch_table(timeout=60):
    """يرجع dict: ticker → {name, sector, last, prev, high, low, volume, turnover}"""
    req = urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0'})
    h = urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', 'ignore')
    sector = None
    out = {}
    for m in re.finditer(r'(<h[1-6][^>]*>(.*?)</h[1-6]>)|(<tr>(.*?)</tr>)', h, re.S):
        if m.group(2):
            sector = re.sub(r'<[^>]+>', '', m.group(2)).strip()
            continue
        tds = re.findall(r'<td[^>]*>(.*?)</td>', m.group(4), re.S)
        if len(tds) < 11:
            continue
        t = re.search(r'([A-Z]{3,5})\.CA', tds[1])
        if not t:
            continue
        out[t.group(1)] = dict(name=re.sub(r'<[^>]+>', '', tds[0]).strip().replace('&amp;', '&'),
                               sector=(sector or '').replace('&amp;', '&'),
                               last=_num(tds[3]), prev=_num(tds[4]), high=_num(tds[5]),
                               low=_num(tds[6]), volume=_num(tds[8]), turnover=_num(tds[9]))
    return out


def append_bar(prices_path=None, date=None, table=None):
    """يضيف شمعة الجلسة لكل سهم في prices6. يرجع (added, skipped, date)."""
    import datetime
    prices_path = prices_path or os.path.join(BASE, 'prices6.json')
    date = date or datetime.date.today().isoformat()
    table = table or fetch_table()
    if not table:
        raise RuntimeError('eac رجّع جدول فاضي')
    P = json.load(open(prices_path))
    added = skipped = stale = 0
    for t, rows in P.items():
        d = table.get(t)
        if not d or d['last'] is None or rows[-1][0] == date:
            skipped += 1
            continue
        # حماية من الشمعة الوهمية: لو الجدول لسه بيوري نفس إغلاق آخر شمعة محفوظة، يبقى مش جلسة جديدة
        if (abs(d['last'] - rows[-1][4]) < 1e-9 and (d['high'] or d['last']) == rows[-1][2]
                and (d['volume'] or 0) == (rows[-1][5] or 0)):
            stale += 1
            continue
        o = d['prev'] or rows[-1][4]
        rows.append([date, o, d['high'] or d['last'], d['low'] or d['last'], d['last'], d['volume'] or 0])
        added += 1
    json.dump(P, open(prices_path, 'w'))
    json.dump([dict(t=k, **v) for k, v in table.items()],
              open(os.path.join(BASE, 'eac_today.json'), 'w'), ensure_ascii=False, indent=1)
    return added, skipped, date, stale
