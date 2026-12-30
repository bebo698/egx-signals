# -*- coding: utf-8 -*-
"""notify_push.py — تنبيه على موبايل صاحب الحساب، لما يحصل تغيير حقيقي بس.

بيقرا الملفات اللي الرن كتبها (card_rows.json + data/prebreak_candidates.json)
وبيقارنها بآخر حالة اتبعتت (data/push_state.json)، وبعدين:

  جلسة جديدة            → kind=session    · url #hero
  عدد المؤهل اتغيّر      → kind=qualified  · url #cls-card
  سهم دخل/خرج المراقبة   → kind=watch      · url #watch-card
  سهم جديد قبل الاختراق  → kind=prebreak   · url #spikec-card

قواعد:
  * مفيش تنبيه لو مفيش تغيير (ولا حتى «شغال»).
  * أول تشغيل = خط أساس: بيتسجل ومفيش تنبيه.
  * رسالة واحدة بالكتير في الرن الواحد.
  * أي فشل في الـendpoint بيتسجل في run_log.json والرن بيكمّل (exit 0 دايماً).
  * المفتاح من env (BEBO_PUSH_KEY) — ممنوع يتكتب في الريبو أو في اللوج.

    BEBO_PUSH_KEY=... python3 scripts/notify_push.py
"""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = os.path.join(BASE, 'card_rows.json')
PREBREAK = os.path.join(BASE, 'data', 'prebreak_candidates.json')
STATE = os.path.join(BASE, 'data', 'push_state.json')
RUNLOG = os.path.join(BASE, 'run_log.json')

ENDPOINT = os.environ.get('BEBO_PUSH_URL', 'https://bebo-cloud.vercel.app/api/v1/push/notify')
SITE = os.environ.get('SITE_BASE', 'https://bebo698.github.io/egx-signals/').rstrip('/') + '/'
KEY = (os.environ.get('BEBO_PUSH_KEY') or '').strip()
# مفتاح/سيرفر التنبيه لسه مش متظبط → بنوقف الإرسال بهدوء (سطر واحد في اللوج، مفيش فشل)
DISABLED = (os.environ.get('BEBO_PUSH_DISABLED') or '').strip().lower() in ('1', 'true', 'yes')


def load(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def card_state():
    c = load(CARD)
    if not isinstance(c, dict):
        return None
    cl = c.get('classification') or {}
    lists = cl.get('lists') or {}
    watch = [x.get('ticker') for x in (lists.get('watch') or []) if x.get('ticker')]
    qualified = [x.get('ticker') for x in (lists.get('qualified') or []) if x.get('ticker')]
    return dict(
        bar_date=c.get('date') or c.get('bar_date'),
        target_session=c.get('target_session') or c.get('session'),
        qualified_count=(cl.get('qualified') or {}).get('count', len(qualified)),
        watch=sorted(watch),
        qualified=sorted(qualified),
    )


def prebreak_state():
    p = load(PREBREAK) or {}
    return dict(
        as_of_bar=p.get('as_of_bar'),
        for_session=p.get('for_session'),
        tickers=sorted([r.get('ticker') for r in (p.get('rows') or []) if r.get('ticker')]),
    )


def note_runlog(ok, text):
    """بيسجل نتيجة محاولة التنبيه جوه run_log.json من غير ما يوقف أي حاجة."""
    log = load(RUNLOG)
    if not isinstance(log, dict):
        return
    log.setdefault('steps', []).append(dict(
        step='push', required=False, ok=bool(ok), seconds=0.0, last=text))
    try:
        with open(RUNLOG, 'w', encoding='utf-8') as f:
            json.dump(log, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


def ar(x):
    return str(x).translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))


def post(payload):
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(ENDPOINT, data=data, method='POST')
    req.add_header('Content-Type', 'application/json; charset=utf-8')
    # الـendpoint بيقول في رسالة الخطأ إن اسم الهيدر X-Bebo-Key — بنبعت الاتنين
    # (التاني زي ما كان متفق عليه) عشان أي نسخة من السيرفر تلاقي اللي بتدور عليه.
    req.add_header('X-Bebo-Key', KEY)
    req.add_header('X-Bebo-Push-Key', KEY)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read().decode('utf-8', 'replace')
            return (200 <= r.status < 300), 'HTTP %s %s' % (r.status, body[:160])
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode('utf-8', 'replace')[:160]
        except Exception:
            body = ''
        return False, 'HTTP %s %s' % (e.code, body)
    except Exception as e:
        return False, '%s: %s' % (type(e).__name__, e)


def main():
    cur = card_state()
    if not cur:
        print('push: مفيش card_rows.json — مفيش تنبيه')
        return 0
    cur['prebreak'] = prebreak_state()
    prev = load(STATE)

    if DISABLED:
        # بنحدّث الحالة بهدوء عشان لما التنبيه يرجع مفيش «جلسة قديمة» تتبعت
        try:
            json.dump(cur, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        except Exception:
            pass
        print('push: متوقف لحد ما المفتاح يتظبط')
        note_runlog(True, 'متوقف لحد ما المفتاح يتظبط')
        return 0

    if not KEY:
        print('push: مفيش BEBO_PUSH_KEY — التنبيهات متوقفة (الرن بيكمّل عادي)')
        note_runlog(True, 'مفيش BEBO_PUSH_KEY — متخطّى')
        return 0

    if not isinstance(prev, dict) or not prev.get('bar_date'):
        json.dump(cur, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('push: خط أساس اتسجل — مفيش تنبيه')
        note_runlog(True, 'خط أساس — مفيش تنبيه')
        return 0

    ev = []
    if cur['bar_date'] != prev.get('bar_date') or cur['target_session'] != prev.get('target_session'):
        ev.append(dict(
            kind='session', prio=4, url=SITE + '#hero',
            title='جلسة جديدة — %s' % ar(cur.get('target_session') or ''),
            body='شمعة %s · مؤهل %s · مراقبة %s · قبل الاختراق %s'
                 % (ar(cur.get('bar_date') or ''),
                    ar(cur.get('qualified_count', 0)),
                    ar(len(cur.get('watch') or [])),
                    ar(len((cur.get('prebreak') or {}).get('tickers') or [])))))

    prev_q = prev.get('qualified_count')
    if cur.get('qualified_count') != prev_q:
        ev.append(dict(
            kind='qualified', prio=3, url=SITE + '#cls-card',
            title='المؤهل بقى %s' % ar(cur.get('qualified_count', 0)),
            body='كان %s وبقى %s · شمعة %s لجلسة %s'
                 % (ar(prev_q if prev_q is not None else '—'),
                    ar(cur.get('qualified_count', 0)),
                    ar(cur.get('bar_date') or ''), ar(cur.get('target_session') or ''))))

    pw, cw = set(prev.get('watch') or []), set(cur.get('watch') or [])
    if pw != cw:
        inn, out = sorted(cw - pw), sorted(pw - cw)
        bits = []
        if inn:
            bits.append('دخل: ' + '، '.join(inn))
        if out:
            bits.append('خرج: ' + '، '.join(out))
        ev.append(dict(
            kind='watch', prio=2, url=SITE + '#watch-card',
            title='المراقبة اتغيرت (%s)' % ar(len(cw)),
            body=' · '.join(bits) + ' · جلسة %s' % ar(cur.get('target_session') or '')))

    pp = set((prev.get('prebreak') or {}).get('tickers') or [])
    cp = set((cur.get('prebreak') or {}).get('tickers') or [])
    new_pb = sorted(cp - pp)
    if new_pb:
        ev.append(dict(
            kind='prebreak', prio=1, url=SITE + '#spikec-card',
            title='قبل الاختراق: %s جديد' % ar(len(new_pb)),
            body='، '.join(new_pb) + ' · شمعة %s لجلسة %s'
                 % (ar(cur.get('bar_date') or ''), ar(cur.get('target_session') or ''))))

    if not ev:
        print('push: مفيش تغيير يستاهل تنبيه')
        note_runlog(True, 'مفيش تغيير — مفيش تنبيه')
        return 0

    ev.sort(key=lambda x: -x['prio'])
    pick = ev[0]
    payload = dict(title=pick['title'], body=pick['body'], url=pick['url'], kind=pick['kind'])
    ok, info = post(payload)
    print('push: %s → %s' % (payload['kind'], info))
    if ok:
        json.dump(cur, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    note_runlog(ok, ('%s: %s' % (payload['kind'], info))[:180])
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:                      # التنبيه عمره ما يوقف الرن
        print('push: استثناء %s: %s' % (type(e).__name__, e))
        sys.exit(0)
