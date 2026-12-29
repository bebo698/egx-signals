# -*- coding: utf-8 -*-
"""تنبيه تليجرام عند لمس سعر التأكيد.

بيقرا data/live.json (اللي الجوب لسه كاتبه) ويقارنه بالنسخة الملتزمة في HEAD،
ويبعت رسالة واحدة لكل كود جديد في crossings.

- مفيش توكن أو chat id → بيخرج من غير ما يبعت حاجة (مش خطأ).
- أي فشل في الإرسال بيتطبع في اللوج ومش بيوقف الجوب ولا تحديث الموقع.
- وقت اللمسة اللي في الرسالة هو وقت الاقتباس من المصدر (crossing.time)، مش وقت الرن.
"""
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, 'data', 'live.json')
SITE = 'https://egx-signals-nu.vercel.app/'


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def head_live():
    try:
        out = subprocess.run(['git', 'show', 'HEAD:data/live.json'], cwd=ROOT,
                             capture_output=True, text=True, timeout=30)
        if out.returncode == 0 and out.stdout.strip():
            return json.loads(out.stdout)
    except Exception:
        pass
    return None


def send(token, chat_id, text):
    url = 'https://api.telegram.org/bot%s/sendMessage' % token
    data = urllib.parse.urlencode({'chat_id': chat_id, 'text': text,
                                   'disable_web_page_preview': 'true'}).encode()
    req = urllib.request.Request(url, data=data)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = json.loads(r.read().decode('utf-8'))
        return bool(body.get('ok')), body.get('description') or ''
    except Exception as e:
        return False, str(e)


def main():
    token = (os.environ.get('TELEGRAM_BOT_TOKEN') or '').strip()
    chat_id = (os.environ.get('TELEGRAM_CHAT_ID') or '').strip()
    if not token or not chat_id:
        print('تليجرام: التوكن أو chat id مش موجود — مفيش إرسال')
        return 0
    new = load(LIVE) or {}
    cur = new.get('crossings') or {}
    if not cur:
        print('تليجرام: مفيش لمسات في الملف')
        return 0
    old = (head_live() or {}).get('crossings') or {}
    fresh = [k for k in cur if k not in old]
    if not fresh:
        print('تليجرام: مفيش لمسة جديدة')
        return 0
    stamp = new.get('price_stamp') or {}
    for k in fresh:
        c = cur[k]
        text = ('لمس التأكيد · %s (%s)\n'
                'سعر التأكيد: %s · السعر: %s\n'
                'وقت الاقتباس: %s · الجلسة: %s\n'
                '%s') % (c.get('name') or k, k,
                         c.get('level'), c.get('px'),
                         c.get('time') or 'غير معروف', c.get('date') or '—',
                         SITE)
        ok, note = send(token, chat_id, text)
        print('تليجرام %s: %s %s' % (k, 'تم' if ok else 'فشل', note))
    _ = stamp
    return 0


if __name__ == '__main__':
    sys.exit(main())
