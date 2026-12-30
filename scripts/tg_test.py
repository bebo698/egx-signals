# -*- coding: utf-8 -*-
"""اختبار البوت: يبعت رسالة واحدة ويحفظ رد Telegram API نفسه في data/tg_test.json.

الدليل هو رد تليجرام (ok + message_id)، مش كلام إن الرسالة اتبعتت.
لو التوكن مش موجود، بيخرج بكود ١ ويكتب السبب — مش بيسكت.
"""
import json, os, sys, urllib.request, urllib.parse
from datetime import datetime

TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
OUT = os.path.join('data', 'tg_test.json')
TEXT = 'اختبار: البوت شغال — ٣٠ ديسمبر'


def chat_id():
    for p in ('data/telegram_chat.json', 'data/telegram.json'):
        if os.path.exists(p):
            d = json.load(open(p, encoding='utf-8'))
            if isinstance(d, dict):
                for k in ('chat_id', 'id', 'result'):
                    v = d.get(k)
                    if isinstance(v, dict) and v.get('id'):
                        return v['id']
                    if v not in (None, ''):
                        return v
    return None


def main():
    rec = {'at_cairo': datetime.now().strftime('%Y-%m-%d %H:%M'), 'token_present': bool(TOKEN)}
    cid = chat_id()
    rec['chat_id'] = cid
    if not TOKEN or not cid:
        rec['ok'] = False
        rec['error'] = 'مفيش توكن' if not TOKEN else 'مفيش chat id في data/telegram_chat.json'
        json.dump(rec, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('FAIL:', rec['error'])
        return 1
    data = urllib.parse.urlencode({'chat_id': cid, 'text': TEXT}).encode()
    url = 'https://api.telegram.org/bot%s/sendMessage' % TOKEN
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=30) as r:
            rec['status'] = r.status
            body = json.loads(r.read().decode('utf-8'))
    except Exception as e:
        rec['ok'] = False
        rec['error'] = '%s: %s' % (type(e).__name__, e)
        json.dump(rec, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('FAIL:', rec['error'])
        return 1
    rec['ok'] = bool(body.get('ok'))
    rec['message_id'] = (body.get('result') or {}).get('message_id')
    rec['response'] = body
    json.dump(rec, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('telegram:', json.dumps({'ok': rec['ok'], 'status': rec.get('status'), 'message_id': rec.get('message_id')}, ensure_ascii=False))
    return 0 if rec['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
