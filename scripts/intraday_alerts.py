# -*- coding: utf-8 -*-
"""تنبيهات الجلسة: حركة ≥١٫٥٪ بين تحديثين · لمس مستوى الكارت بهامش ٠٫٥٪ · قمة/قاع جديد للجلسة.

كل تنبيه بيتبعت مرة واحدة في الجلسة لنفس السبب (dedupe في data/intraday_alerts.json).
مفيش رسالة لو مفيش جديد — التحديث الدوري على الصفحة بس.
بيقرا data/live.json اللي run_signal --mode intraday لسه كاتبه.
"""
import json, os, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)
from notify_telegram import send, load          # noqa: E402

LIVE = os.path.join(ROOT, 'data', 'live.json')
STATE = os.path.join(ROOT, 'data', 'intraday_state.json')
SENT = os.path.join(ROOT, 'data', 'intraday_alerts.json')
CHAT = os.path.join(ROOT, 'data', 'telegram_chat.json')

MOVE_PCT = 1.5
CROSS_MARGIN = 0.5


def _chat_id():
    d = load(CHAT) or {}
    v = d.get('chat_id') if isinstance(d, dict) else None
    return str(v) if v else os.environ.get('TELEGRAM_CHAT_ID', '').strip()


def main():
    live = load(LIVE) or {}
    if not live.get('session_open'):
        print('intraday_alerts: بره الجلسة — مفيش تنبيهات')
        return 0
    items = live.get('items') or []
    ps = live.get('price_stamp') or {}
    sess = ps.get('asof') or datetime.now().strftime('%Y-%m-%d')

    state = load(STATE) or {}
    if state.get('session') != sess:
        state = {'session': sess, 'px': {}, 'hi': {}, 'lo': {}}
    sent = load(SENT) or {}
    if sent.get('session') != sess:
        sent = {'session': sess, 'keys': {}}

    msgs = []

    def once(key):
        if key in sent['keys']:
            return False
        sent['keys'][key] = True
        return True

    # التنبيهات للأسهم اللي تهم بس: مرشحي الجلسة (لهم مستوى) وأسهم جلسة اليوم وتحت المراقبة.
    # الـ128 سهم كلهم بيتحدّث سعرهم على الصفحة، بس مش كلهم يستاهلوا رسالة.
    def matters(it):
        if it.get('level') is not None:
            return True
        return it.get('kind') in ('session', 'watch')

    for it in items:
        t = it.get('ticker')
        px = it.get('last_price') or it.get('px')
        if not t or not px or not matters(it):
            continue
        prev = state['px'].get(t)
        if prev:
            chg = (px / prev - 1) * 100
            if abs(chg) >= MOVE_PCT and once('move:%s:%s' % (t, 'up' if chg > 0 else 'down')):
                msgs.append('%s: %.2f ← %.2f (%+.2f%%)' % (t, px, prev, chg))
        lvl = it.get('level')
        vs = it.get('vs_level_pct')
        if lvl and vs is not None and abs(vs) <= CROSS_MARGIN:
            if once('lvl:%s:%s' % (t, 'above' if vs >= 0 else 'below')):
                msgs.append('%s عند المستوى %.2f (فرق %+.2f%%)' % (t, lvl, vs))
        hi = state['hi'].get(t)
        lo = state['lo'].get(t)
        if hi is not None and px > hi and once('hi:%s' % t):
            msgs.append('%s قمة جديدة للجلسة: %.2f (كانت %.2f)' % (t, px, hi))
        if lo is not None and px < lo and once('lo:%s' % t):
            msgs.append('%s قاع جديد للجلسة: %.2f (كان %.2f)' % (t, px, lo))
        state['hi'][t] = px if hi is None else max(hi, px)
        state['lo'][t] = px if lo is None else min(lo, px)
        state['px'][t] = px

    json.dump(state, open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(sent, open(SENT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    if not msgs:
        print('intraday_alerts: مفيش جديد — مفيش رسالة')
        return 0

    token = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
    chat = _chat_id()
    if not token or not chat:
        print('intraday_alerts: مفيش توكن أو chat id — التنبيهات اتسجلت بس ما اتبعتتش')
        return 0
    qt = ps.get('quote_time') or ''
    head = 'تنبيه جلسة %s' % (qt or sess)
    show = msgs[:8]
    text = head + '\n' + '\n'.join('• ' + m for m in show)
    if len(msgs) > len(show):
        text += '\n… و%d تنبيه كمان' % (len(msgs) - len(show))
    ok, note = send(token, chat, text)
    print('intraday_alerts: %d تنبيه · send=%s · %s' % (len(msgs), ok, note))
    return 0


if __name__ == '__main__':
    sys.exit(main())
