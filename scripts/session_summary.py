# -*- coding: utf-8 -*-
"""ملخص ما بعد إغلاق الجلسة — رسالة واحدة على تليجرام بعد ١٤:٣٠ القاهرة، الأحد–الخميس.

كل رقم من card_rows.json (نفس الملف اللي الموقع بيرندره) — مفيش رقم مكتوب بإيد.
قيمة ناقصة = السطر بيتشال، مش «—». مفيش رسالة في يوم مش جلسة. رسالة واحدة لكل جلسة.

الاستخدام:
  python3 scripts/session_summary.py --print     # يطبع النص بس من غير إرسال
  python3 scripts/session_summary.py             # بيبعت لو الوقت والقواعد اتوافرت
"""
import datetime
import json
import os
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARD = os.path.join(ROOT, 'card_rows.json')
LIVE = os.path.join(ROOT, 'data', 'live.json')
SENT = os.path.join(ROOT, 'data', 'summary_sent.json')
SITE = 'https://egx-signals-nu.vercel.app/'
SESSIONS = {6, 0, 1, 2, 3}          # الأحد..الخميس (weekday)
CLOSE_H, CLOSE_M = 14, 30
WINDOW_MIN = 25


def load(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def fmt(v, d=2):
    if v is None:
        return None
    try:
        return '%.*f' % (d, float(v))
    except Exception:
        return str(v)


def build(card, live):
    L = []
    tg = card.get('target') or {}
    head = tg.get('target_session_label_ar') or 'ملخص جلسة'
    bar = tg.get('bar_date_label_ar')
    if bar:
        head += ' · ' + bar
    if tg.get('target_session_stale'):
        head += ' · متأخر %s جلسة' % (tg.get('sessions_late') or '')
    L.append(head)

    picks = card.get('qualified') or []
    if picks:
        L.append('')
        L.append('المرشحين (%d):' % len(picks))
        for q in picks:
            bits = [q.get('ticker') or '?']
            for lab, key in (('دخول', 'entry'), ('وقف', 'stop'), ('هدف', 'target'), ('مقاومة فوقه', 'resistance')):
                v = fmt(q.get(key), 3 if (q.get(key) or 0) < 10 else 2)
                if v:
                    bits.append(lab + ' ' + v)
            L.append('· ' + ' · '.join(bits))

    wl = ((card.get('watch') or {}).get('items') or [])
    if wl:
        L.append('')
        L.append('تحت المراقبة (%d):' % len(wl))
        px = {i.get('ticker'): i for i in ((live or {}).get('items') or [])}
        for w in wl:
            bits = [w.get('ticker') or '?']
            p = px.get(w.get('ticker')) or {}
            v = fmt(p.get('last_price', p.get('px')), 3)
            if v:
                bits.append('آخر سعر ' + v)
            lv = fmt(w.get('level'), 3)
            if lv:
                bits.append('التأكيد ' + lv)
            nd = w.get('need_pct')
            if nd is not None:
                bits.append('بعيد ' + fmt(nd, 1) + '٪')
            L.append('· ' + ' · '.join(bits))

    fn = card.get('funnel') or {}
    cls = card.get('classification') or {}
    if fn:
        L.append('')
        fbits = []
        if fn.get('universe') is not None:
            fbits.append('السوق ' + str(fn['universe']))
        if fn.get('passed_exec') is not None:
            fbits.append('عدّوا التنفيذ ' + str(fn['passed_exec']))
        if fn.get('qualified') is not None:
            fbits.append('مؤهل ' + str(fn['qualified']))
        if fn.get('outside_universe') is not None:
            fbits.append('مستثنى بقرارك ' + str(fn['outside_universe']))
        if fbits:
            L.append('القمع: ' + ' · '.join(fbits))
        b = []
        for key, lab in (('qualified', 'مؤهل'), ('watch', 'مراقبة'), ('no_pattern', 'بلا نمط'), ('excluded', 'ممنوع')):
            c = (cls.get(key) or {}).get('count')
            if c is not None:
                b.append('%s %d' % (lab, c))
        if b:
            L.append('التصنيف: ' + ' · '.join(b))

    se = card.get('session_eval') or {}
    if se:
        L.append('')
        verdict = se.get('verdict_ar') or ''
        net = (se.get('net') or {}).get('r_net')
        line = 'الجلسة السابقة: '
        if verdict:
            line += verdict.split('—')[0].strip()
        if net is not None:
            line += ' · صافي ' + fmt(net, 3) + 'R'
        L.append(line.strip())
        fb = se.get('feedback') or []
        if se.get('rules_changed'):
            for f in fb:
                r = (f.get('rule_ar') or '').strip()
                if r:
                    L.append('قاعدة اتغيرت: ' + r)
        else:
            L.append('مفيش قاعدة اتغيرت النهاردة')

    L.append('')
    L.append(SITE)
    return '\n'.join([x for x in L if x is not None])


def send(token, chat_id, text):
    data = urllib.parse.urlencode({'chat_id': chat_id, 'text': text,
                                   'disable_web_page_preview': 'true'}).encode()
    req = urllib.request.Request('https://api.telegram.org/bot%s/sendMessage' % token, data=data)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read().decode('utf-8'))
        return bool(body.get('ok')), body.get('description') or ''
    except Exception as e:
        return False, str(e)


def main():
    card = load(CARD, {}) or {}
    live = load(LIVE, {}) or {}
    text = build(card, live)

    if '--print' in sys.argv:
        print(text)
        return 0

    test = '--test' in sys.argv
    now = datetime.datetime.utcnow() + datetime.timedelta(hours=2)   # القاهرة (+٢ شتا)
    if test:
        print('ملخص: وضع التجربة — الحمايات متخطية للرسالة دي بس')
    if not test and now.weekday() not in SESSIONS:
        print('ملخص: مش يوم جلسة — مفيش رسالة')
        return 0
    mins = now.hour * 60 + now.minute
    if not test and not (CLOSE_H * 60 + CLOSE_M <= mins <= CLOSE_H * 60 + CLOSE_M + WINDOW_MIN):
        print('ملخص: بره نافذة الإغلاق (%02d:%02d القاهرة) — مفيش رسالة' % (now.hour, now.minute))
        return 0
    if not test and (card.get('date') or '') != now.strftime('%Y-%m-%d'):
        print('ملخص: ملف التحليل مش بتاع النهاردة — مفيش رسالة')
        return 0
    sent = load(SENT, {}) or {}
    if not test and sent.get('date') == card.get('date'):
        print('ملخص: اتبعت خلاص للجلسة دي — مفيش تكرار')
        return 0

    token = (os.environ.get('TELEGRAM_BOT_TOKEN') or '').strip()
    chat_id = (os.environ.get('TELEGRAM_CHAT_ID') or '').strip()
    if not chat_id:
        chat_id = str((load(os.path.join(ROOT, 'data', 'telegram_chat.json'), {}) or {}).get('chat_id') or '')
    if not token or not chat_id:
        print('ملخص: التوكن أو chat id مش موجود — مفيش إرسال')
        return 0

    ok, note = send(token, chat_id, text)
    print('ملخص: %s %s' % ('اتبعت' if ok else 'فشل', note))
    if ok and not test:
        try:
            with open(SENT, 'w', encoding='utf-8') as f:
                json.dump({'date': card.get('date'), 'chat_id': chat_id}, f, ensure_ascii=False)
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
