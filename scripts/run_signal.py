#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""run_signal.py — بيشغّل المحرك ويكتب ملفات الموقع.

مفيش منطق بورصة هنا: الأسعار من bibo/fetch (أو البديل)، الحالات من states.py،
الخروج من bibo/exits. الملف ده بيرتّب ويسجّل وبس.

    python3 scripts/run_signal.py --mode daily      # بعد الإغلاق: شمعة جديدة + نتيجة
    python3 scripts/run_signal.py --mode intraday   # أثناء الجلسة: أسعار لحظية للإشارات النشطة
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import engine_lib as EL            # noqa: E402
import fetch_sources as FS         # noqa: E402

CAIRO = ZoneInfo('Africa/Cairo')
SESSION_DAYS = {6, 0, 1, 2, 3}     # الأحد–الخميس (Mon=0)
WEB = os.path.join(ROOT, 'data')
P_SIGNAL = os.path.join(WEB, 'signal.json')
P_HISTORY = os.path.join(WEB, 'history.json')
P_LIVE = os.path.join(WEB, 'live.json')
P_CONFIG = os.path.join(ROOT, 'site_config.json')
OPEN_T = datetime.time(10, 0)
CLOSE_T = datetime.time(14, 30)
CLOSING_OK = datetime.time(14, 20)   # بعد كده بيانات الجلسة تعتبر مكتملة
MAX_HISTORY = 60


AR_DAYS = ['١', '٢', '٣', '٤', '٥', '٦', '٧', '٨', '٩', '١٠', '١١', '١٢', '١٣', '١٤', '١٥', '١٦', '١٧',
           '١٨', '١٩', '٢٠', '٢١', '٢٢', '٢٣', '٢٤', '٢٥', '٢٦', '٢٧', '٢٨', '٢٩', '٣٠', '٣١']
AR_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']


def AR_MONTHS_DAY(iso):
    import datetime as _dt
    d = _dt.date.fromisoformat(iso)
    return '%s %s' % (AR_DAYS[d.day - 1], AR_MONTHS[d.month - 1])


def now_cairo():
    return datetime.datetime.now(CAIRO)


def is_session_day(d):
    return d.weekday() in SESSION_DAYS


def load_json(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')
    os.replace(tmp, path)


def stamp_text(now):
    return now.strftime('%Y-%m-%d %H:%M')


def resolve_data_date(res, prices, today):
    """تاريخ الجلسة اللي البيانات بتاعتها معانا، ووقتها لو المصدر بيقولها."""
    stamp = (res or {}).get('stamp')
    if stamp:
        try:
            d = datetime.datetime.strptime(stamp[:19], '%Y-%m-%d %H:%M:%S')
            return d.date().isoformat(), stamp[11:19]
        except Exception:
            pass
    # مفيش ختم وقت من المصدر: نقارن الجدول بآخر شمعة محفوظة
    table = (res or {}).get('table') or {}
    same = total = 0
    for t, rows in prices.items():
        d = table.get(t)
        if not d or not rows or d.get('last') is None:
            continue
        total += 1
        if abs(d['last'] - rows[-1][4]) < 1e-9 and (d.get('volume') or 0) == (rows[-1][5] or 0):
            same += 1
    last_bar = max((r[-1][0] for r in prices.values() if r), default='')
    if total and same / total > 0.8:
        return last_bar, None
    return today, None


def run_states():
    work = EL.write_work_prices()          # prices6 + التصحيح الرسمي
    env = dict(os.environ, PRICES=os.path.basename(work), MINBARS=str(EL.MINBARS))
    p = subprocess.run([sys.executable, 'states.py'], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        raise RuntimeError('states.py فشل: %s' % (p.stderr or p.stdout)[-400:])
    return load_json(os.path.join(ROOT, 'states_today.json'), [])


def signal_row(r, verified, provisional):
    """الصف الواحد اللي بيتعرض — مصدر واحد للإشارة وللسجل. مفيش حساب موازي."""
    return dict(ticker=r['t'], name=r['name'], close=r['px'], chg=r['chg'], entry=r['entry'],
                stop=r['stop'], target=r['target'], risk=r['risk'],
                verified=(r['t'] in verified), provisional=provisional)


def update_history(entries, prices, date_iso, signals):
    """upsert: صف الإشارة في السجل بيتحدّث من نفس كائن الإشارة كل تشغيل.

    أي تغيير في قاعدة الوقف/الهدف لازم يظهر في الجدولين مع بعض — عشان كده الأرقام
    بتتنسخ من signal_row مش بتتحسب تاني، والنتيجة بتتعاد من الشمعة.
    """
    idx = {(e['date'], e['ticker']): e for e in entries}
    for s in signals:
        key = (date_iso, s['ticker'])
        row = idx.get(key)
        if row is None:
            row = dict(date=date_iso, ticker=s['ticker'])
            entries.append(row)
            idx[key] = row
        row.update(name=s['name'], entry=s['entry'], stop=s['stop'], target=s['target'],
                   risk=s['risk'], outcome='مفتوح', exit_date='', exit_price=None,
                   ret_pct=None, sessions=0)
    for e in entries:
        if e['outcome'] != 'مفتوح':
            continue
        out = EL.exit_outcome(prices, e)
        if not out:
            continue
        res, bars = out
        e['sessions'] = res['day']
        if res['ret'] is not None:
            e['ret_pct'] = round(res['ret'], 2)
        if res['kind'] in ('هدف', 'وقف', 'منتهي بالزمن'):
            e['outcome'] = res['kind']
            e['exit_price'] = round(res['price'], 3) if res['price'] else None
            e['exit_date'] = bars[min(res['day'], len(bars)) - 1][0]
    entries.sort(key=lambda x: (x['date'], x['ticker']))
    return entries[-MAX_HISTORY:]


def history_summary(entries):
    closed = [e for e in entries if e['outcome'] != 'مفتوح']
    rets = [e['ret_pct'] for e in closed if e['ret_pct'] is not None]
    return dict(
        sessions=len({e['date'] for e in entries}),
        signals=len(entries),
        closed=len(closed),
        open=sum(1 for e in entries if e['outcome'] == 'مفتوح'),
        target=sum(1 for e in closed if e['outcome'] == 'هدف'),
        stop=sum(1 for e in closed if e['outcome'] == 'وقف'),
        timeout=sum(1 for e in closed if e['outcome'] == 'منتهي بالزمن'),
        avg_ret_pct=round(sum(rets) / len(rets), 2) if rets else None,
        win_pct=round(100.0 * sum(1 for r in rets if r > 0) / len(rets), 1) if rets else None,
    )


def base_payload(now, mode):
    cfg = load_json(P_CONFIG, {})
    return dict(schema=1, mode=mode, generated_at_utc=datetime.datetime.now(datetime.timezone.utc)
                .strftime('%Y-%m-%dT%H:%M:%SZ'), generated_at_cairo=stamp_text(now),
                engine=dict(version=cfg.get('version'), config=cfg))


def write_stale(now, mode, reason, prev, extra=None):
    payload = base_payload(now, mode)
    payload.update(state='stale', stale_reason=reason)
    payload.update(extra or {})
    lg = None
    if prev and prev.get('state') == 'ok':
        lg = dict(data_date=prev.get('data_date'), data_stamp_cairo=prev.get('data_stamp_cairo'),
                  generated_at_cairo=prev.get('generated_at_cairo'), source=prev.get('source'),
                  signals=prev.get('signals') or [], watch=prev.get('watch') or [],
                  counts=prev.get('counts') or {})
    payload['last_good'] = lg
    if lg:
        payload['data_date'] = lg['data_date']
        payload['signals'] = lg['signals']
        payload['watch'] = lg['watch']
        payload['counts'] = lg['counts']
        payload['source'] = lg['source']
    write_json(P_SIGNAL, payload)
    print('STALE: %s' % reason)
    return payload


def daily(now, today):
    prev = load_json(P_SIGNAL, None)
    if prev and prev.get('state') == 'ok' and prev.get('data_date') == today and '--force' not in sys.argv:
        print('SKIP: نتيجة النهاردة متسجلة بالفعل (%s)' % today)
        return 0

    prices = EL.load_prices()
    res, attempts = FS.fetch_any()
    if not res:
        write_stale(now, 'daily', 'مصدر الأسعار مش راد (%s)' % ' · '.join(attempts), prev,
                    extra=dict(attempts=attempts))
        return 0

    data_date, stamp_time = resolve_data_date(res, prices, today)
    extra = dict(attempts=attempts, data_stamp_cairo=(('%s %s' % (data_date, stamp_time)) if stamp_time else None),
                 source=res['source'], source_note=res['note'])

    if not is_session_day(now.date()):
        write_stale(now, 'daily', 'النهاردة مش جلسة (البورصة بتتداول الأحد–الخميس) — آخر جلسة متاحة %s' % data_date,
                    prev, extra=extra)
        return 0

    if data_date != today:
        write_stale(now, 'daily', 'مفيش بيانات جديدة لجلسة النهاردة — آخر بيانات متاحة %s' % data_date,
                    prev, extra=extra)
        return 0

    if stamp_time and datetime.time.fromisoformat(stamp_time) < CLOSING_OK and '--force' not in sys.argv:
        write_stale(now, 'daily', 'بيانات جلسة النهاردة لسه مش مكتملة (المصدر عند %s)' % stamp_time,
                    prev, extra=extra)
        return 0

    from bibo import fetch as BF
    last_bar = max((r[-1][0] for r in prices.values() if r), default='')
    added_today = last_bar < today
    if added_today:
        added, skipped, _d, stale_rows = BF.append_bar(prices_path=EL.PRICES, date=today, table=res['table'])
        print('بار: اتضاف %d · اتجاهل %d · قديم %d' % (added, skipped, stale_rows))
        prices = EL.load_prices()

    states = run_states()
    _q, pattern, _info = EL.qualify_info()
    verified = set()
    for fn in sorted(__import__('glob').glob(os.path.join(ROOT, 'official*.json'))):
        d = load_json(fn, {}) or {}
        if isinstance(d, dict):
            verified |= set(d.keys())
    counts = {}
    for r in states:
        counts[r['state']] = counts.get(r['state'], 0) + 1
    other_patterns = sum(1 for r in states
                         if r['state'] == 'دخول' and r.get('pattern') != pattern)

    payload = base_payload(now, 'daily')
    # المصدر الوحيد للأرقام المعروضة: ملف التحليل card_rows.json — مفيش حساب هنا
    card = load_json(os.path.join(ROOT, 'card_rows.json'), None)
    if not isinstance(card, dict) or not isinstance(card.get('qualified'), list):
        write_stale(now, 'daily', 'ملف التحليل (card_rows.json) مش موجود في الريبو — مفيش أرقام تتكتب',
                    prev, extra=extra)
        return 0
    if card.get('date') != today:
        write_stale(now, 'daily', 'ملف التحليل بتاع %s — مش جلسة النهاردة (%s)' % (card.get('date'), today),
                    prev, extra=extra)
        return 0
    signals = [dict(ticker=q['ticker'], name=q['name'], close=q['close'], entry=q['entry'],
                    stop=q['stop'], target=q['target'], risk=q['risk_pct'], why=q.get('why'),
                    level=q.get('level'), above_level_pct=q.get('above_level_pct'),
                    vol_ratio=q.get('vol_ratio'), position=q.get('position_per_100k_1pct'),
                    verified=(q['ticker'] in verified), provisional=(today == data_date))
               for q in card['qualified']]
    entries = update_history(load_json(P_HISTORY, {'entries': []}).get('entries') or [], prices, today, signals)
    write_json(P_HISTORY, dict(updated=stamp_text(now), entries=list(reversed(entries))))

    cfg = load_json(P_CONFIG, {})
    payload.update(state='ok', stale_reason=None, data_date=today, signals=signals,
                   watch=card.get('watch'), stats=card.get('stats'), funnel=card.get('funnel'),
                   classification=card.get('classification'),
                   profiles=annotate_profiles(card.get('profiles'), verified, legacy_map(card)),
                   review=card.get('review'), log=card.get('log'),
                   session_eval=card.get('session_eval'), session_stocks=card.get('session_stocks'),
                   target=card.get('target'),
                   price_stamp=card.get('price_stamp'),
                   analysis=dict(date=card.get('date'), session=card.get('session'),
                                 engine=card.get('engine'), notes=card.get('notes'),
                                 field_notes=card.get('field_notes')), counts=counts,
                   scan=dict(universe=len(prices), evaluated=len(states), excluded=sorted(EL.excluded()),
                             verified_count=len(verified)),
                   engine=dict(version=cfg.get('version'), pattern=pattern, config=cfg,
                               universe=len(prices), evaluated=len(states)),
                   history=history_summary(entries), last_good=None)
    payload.update(extra)
    write_json(P_SIGNAL, payload)
    print('OK %s · إشارات النمط المؤهل: %d · الحالات: %s' % (today, len(signals), counts))
    return 0



def legacy_map(card):
    """الإشارات اللي جاية من كارت النسخة القديمة في آخر جلسة — عشان الواجهة تعلّمها «قديم»."""
    log = card.get('log') or []
    if not log:
        return {}
    last = max(log, key=lambda s: s.get('date') or '')
    return {x.get('ticker'): x.get('legacy_note')
            for x in (last.get('signals') or []) if x.get('legacy')}


def annotate_profiles(profiles, verified, legacy=None):
    """بيضيف لكل سهم في كل إعداد: هل سلسلته اتراجعت من الملفات الرسمية (حقيقة من official*.json)،
    وهل رقمه جاي من كارت النسخة القديمة (legacy من ملف التحليل نفسه)."""
    legacy = legacy or {}
    out = []
    for p in (profiles or []):
        q = dict(p)
        sigs = []
        for x in (p.get('signals') or []):
            y = dict(x, verified=(x.get('ticker') in verified))
            if x.get('ticker') in legacy:
                y['legacy'] = True
                y['legacy_note'] = legacy[x.get('ticker')]
            sigs.append(y)
        q['signals'] = sigs
        out.append(q)
    return out


def intraday(now, today):
    prev = load_json(P_SIGNAL, None)
    prices = EL.load_prices()
    res, attempts = FS.fetch_any()
    live = dict(generated_at_cairo=stamp_text(now), attempts=attempts,
                session_open=(is_session_day(now.date()) and OPEN_T <= now.time() < CLOSE_T))
    if not res:
        live.update(state='stale', reason='مصدر الأسعار مش راد', items=[])
        write_json(P_LIVE, live)
        print('LIVE STALE')
        return 0
    data_date, stamp_time = resolve_data_date(res, prices, today)
    live.update(state='ok', source=res['source'], data_stamp_cairo=('%s %s' % (data_date, stamp_time)) if stamp_time else None)
    table = res['table']
    base = (prev or {}).get('signals') or []
    items = []
    for s in base:
        d = table.get(s['ticker']) or {}
        px = d.get('last')
        if not px:
            continue
        lvl = s.get('level')
        items.append(dict(ticker=s['ticker'], name=s['name'], px=px, level=lvl,
                          vs_level_pct=(round((px / lvl - 1) * 100, 2) if lvl else None),
                          above_level=(px >= lvl) if lvl else None,
                          vs_entry_pct=round((px / s['entry'] - 1) * 100, 2),
                          to_stop_pct=round((px / s['stop'] - 1) * 100, 2),
                          to_target_pct=round((s['target'] / px - 1) * 100, 2),
                          above_entry=px >= s['entry'], near_stop=(px / s['stop'] - 1) * 100 <= 1.0,
                          hit_target=px >= s['target']))
    # أسهم جلسة اليوم (كارت الصبح) — نفس مصدر السعر، مش مصدر تاني
    rv = load_json(os.path.join(ROOT, 'data', 'review_v7.json'), None) or {}
    seen = {i['ticker'] for i in items}
    for x in (rv.get('picks') or []):
        t = x.get('ticker')
        if not t or t in seen or x.get('no_bar_today'):
            continue
        d = table.get(t) or {}
        px = d.get('last')
        if not px:
            continue
        e, stp, tgt = x.get('entry'), x.get('stop'), x.get('target')
        items.append(dict(ticker=t, name=d.get('name') or t, px=px, kind='session', level=None,
                          vs_entry_pct=(round((px / e - 1) * 100, 2) if e else None),
                          to_stop_pct=(round((px / stp - 1) * 100, 2) if stp else None),
                          to_target_pct=(round((tgt / px - 1) * 100, 2) if tgt else None)))
    # تحت المراقبة: نفس السعر، وسعر التأكيد اللي لازم يتكسر + تسجيل أول لمسة في الجلسة
    prev_live = load_json(P_LIVE, None) or {}
    crossings = dict(prev_live.get('crossings') or {})
    sess_key = data_date or today
    for w in ((prev or {}).get('watch') or {}).get('items') or []:
        t = w.get('ticker')
        if not t or t in seen:
            continue
        d = table.get(t) or {}
        px = d.get('last')
        if not px:
            continue
        lvl = w.get('level')
        items.append(dict(ticker=t, name=w.get('name') or d.get('name') or t, px=px, kind='watch',
                          level=lvl, need_pct=w.get('need_pct'),
                          vs_level_pct=(round((px / lvl - 1) * 100, 2) if lvl else None),
                          above_level=(px >= lvl) if lvl else None))
        if lvl and px >= lvl:
            c = crossings.get(t)
            if not c or c.get('date') != sess_key:
                # وقت اللمسة = وقت الاقتباس نفسه، مش وقت ما الجوب شافه
                crossings[t] = dict(date=sess_key, time=(stamp_time or stamp_text(now).split(' ')[1]),
                                    px=px, level=lvl, name=w.get('name') or t)
    # كل أسهم الكون اللي في ملف التحليل — القايمة من الملف نفسه مش مكتوبة هنا
    card_now = load_json(os.path.join(ROOT, 'card_rows.json'), None) or {}
    uni = []
    for bucket in ((card_now.get('classification') or {}).get('lists') or {}).values():
        for x in bucket or []:
            t = x.get('ticker')
            if t:
                uni.append((t, x.get('name')))
    for x in (card_now.get('qualified') or []):
        if x.get('ticker'):
            uni.append((x['ticker'], x.get('name')))
    for t, nm in uni:
        if t in seen:
            continue
        d = table.get(t) or {}
        px = d.get('last')
        if not px:
            continue
        seen.add(t)
        items.append(dict(ticker=t, name=nm or d.get('name') or t, px=px, kind='universe', level=None))
    # سهم واحد لكل كود — الأولوية للترتيب: إشارة · جلسة · مراقبة · كون
    _dedup, _seen_t = [], set()
    for i in items:
        t = i.get('ticker')
        if t in _seen_t:
            continue
        _seen_t.add(t)
        _dedup.append(i)
    items = _dedup
    for i in items:
        i.setdefault('kind', 'candidate')
    # عقد حقول السعر: وقت الاقتباس اللي المصدر قاله — مش وقت ما الجوب قرأ السعر
    quote_at = ('%s %s' % (data_date, stamp_time)) if stamp_time else None
    pkind = 'live' if live.get('session_open') else 'close'
    plabel = (('سعر متأخر لحد ١٥ دقيقة' if live.get('session_open') else 'إغلاق رسمي') if quote_at else 'وقت الاقتباس غير معروف')
    live['price_stamp'] = dict(asof=data_date, quote_at=quote_at, quote_time=stamp_time, kind=pkind,
                               label_ar=plabel, generated_at=live.get('generated_at_cairo'),
                               in_session=bool(live.get('session_open')),
                               rule_ar='وقت الاقتباس هو اللي بيتكتب — مش وقت ما الجوب قرأ السعر')
    for i in items:
        i['last_price'] = i['px']
        i['last_price_at'] = quote_at
        i['last_price_generated_at'] = live.get('generated_at_cairo')
        i['last_price_kind'] = pkind
        i['last_price_label_ar'] = plabel
    live['crossings'] = {k: v for k, v in crossings.items() if v.get('date') == sess_key}
    live['items'] = items
    write_json(P_LIVE, live)
    print('LIVE ok · %d سعر · مصدر %s' % (len(items), res['source']))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['daily', 'intraday'], required=True)
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    now = now_cairo()
    today = now.date().isoformat()
    if a.mode == 'daily':
        return daily(now, today)
    return intraday(now, today)


if __name__ == '__main__':
    sys.exit(main())
