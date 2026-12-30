# -*- coding: utf-8 -*-
"""تنبيه تليجرام عند لمس سعر التأكيد.

- TELEGRAM_CHAT_ID موجود → بيستخدمه.
- مش موجود → بينده getUpdates وياخد chat id من أول رسالة بعتها للبوت، ويستخدمه للرن ده،
  ويطبعه في اللوج عشان يتخزن كـsecret بعدين. وبيبعت رسالة ربط واحدة عشان يتأكد إن القناة شغالة.
- مفيش رسائل → بيطبع اللي رجع من getUpdates ويخرج بـ0. التنبيه عمره ما يوقف بناء الموقع.
- مفيش توكن → بيخرج بـ0 من غير أي إرسال.

وقت اللمسة في الرسالة = وقت الاقتباس من المصدر (crossing.time)، مش وقت الرن.
"""
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE = os.path.join(ROOT, 'data', 'live.json')
SITE = 'https://bebo698.github.io/egx-signals/'
API = 'https://api.telegram.org/bot%s/%s'


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def head_live():
    prev = (os.environ.get('PREV_LIVE') or '').strip()
    if prev and os.path.exists(prev):
        try:
            with open(prev, encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    try:
        out = subprocess.run(['git', 'show', 'HEAD:data/live.json'], cwd=ROOT,
                             capture_output=True, text=True, timeout=30)
        if out.returncode == 0 and out.stdout.strip():
            return json.loads(out.stdout)
    except Exception:
        pass
    return None


def call(token, method, params=None, timeout=20):
    data = urllib.parse.urlencode(params or {}).encode()
    req = urllib.request.Request(API % (token, method), data=data)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception as e:
        return {'ok': False, 'error': str(e)}


def send(token, chat_id, text):
    body = call(token, 'sendMessage', {'chat_id': chat_id, 'text': text,
                                       'disable_web_page_preview': 'true'})
    return bool(body.get('ok')), body.get('description') or body.get('error') or ''


def resolve_chat_id(token):
    """chat id من أول رسالة وصلت للبوت — من غير ما نطلب من حد يدوّر على الرقم."""
    body = call(token, 'getUpdates', {'timeout': 0, 'limit': 10})
    if not body.get('ok'):
        print('تليجرام: getUpdates فشل — %s' % (body.get('description') or body.get('error')))
        return None, body
    ups = body.get('result') or []
    print('تليجرام: getUpdates رجّع %d تحديث' % len(ups))
    for u in ups:
        msg = u.get('message') or u.get('edited_message') or u.get('channel_post') or {}
        chat = msg.get('chat') or {}
        if chat.get('id') is not None:
            print('تليجرام: chat id = %s (%s)' % (chat.get('id'), chat.get('username') or chat.get('first_name') or chat.get('type')))
            return str(chat.get('id')), body
    print('تليجرام: مفيش أي رسالة للبوت لحد الآن (getUpdates فاضي) — يبقى /start لسه ما اتبعتش')
    return None, body


def main():
    token = (os.environ.get('TELEGRAM_BOT_TOKEN') or '').strip()
    chat_id = (os.environ.get('TELEGRAM_CHAT_ID') or '').strip()
    if not token:
        print('تليجرام: TELEGRAM_BOT_TOKEN مش موجود — مفيش إرسال')
        return 0
    me = call(token, 'getMe', {})
    if me.get('ok'):
        print('تليجرام: البوت @%s' % (me.get('result') or {}).get('username'))
    else:
        print('تليجرام: getMe فشل — %s' % (me.get('description') or me.get('error')))

    resolved = False
    if not chat_id:
        saved = load(os.path.join(ROOT, 'data', 'telegram_chat.json')) or {}
        if saved.get('chat_id'):
            chat_id = str(saved['chat_id'])
            print('تليجرام: chat id محفوظ من قبل = %s' % chat_id)
        else:
            # getUpdates بيتنادى مرة واحدة بس (أول تشغيل) — بعد كده بنستخدم المحفوظ
            chat_id, _ = resolve_chat_id(token)
            if not chat_id:
                print('تليجرام: chat id مش موجود — تخطي الإرسال (الموقع مش متأثر)')
                return 0
            resolved = True
        try:
            with open(os.path.join(ROOT, 'data', 'telegram_chat.json'), 'w', encoding='utf-8') as f:
                json.dump({'chat_id': chat_id, 'bot': (me.get('result') or {}).get('username'),
                           'note': 'معرف محادثة عادي مش سر — السر هو التوكن'}, f, ensure_ascii=False, indent=1)
            print('تليجرام: chat id اتحفظ في data/telegram_chat.json')
        except Exception as e:
            print('تليجرام: مش قادر أحفظ الـchat id — %s' % e)

    live = load(LIVE) or {}
    cur = live.get('crossings') or {}
    old = (head_live() or {}).get('crossings') or {}
    fresh = [k for k in cur if k not in old]

    if resolved:
        ok, note = send(token, chat_id, 'تم ربط البوت بالموقع. الرسالة دي مرة واحدة للتأكيد — '
                                        'أي سهم يلمس سعر التأكيد هيوصلك هنا في نفس الرن.\n' + SITE)
        print('تليجرام: رسالة الربط %s %s' % ('اتبعتت' if ok else 'فشلت', note))

    if not fresh:
        print('تليجرام: مفيش لمسة جديدة — مفيش تنبيهات')
        return 0

    for k in fresh:
        c = cur[k]
        text = ('لمس التأكيد · %s (%s)\n'
                'سعر التأكيد: %s · السعر: %s\n'
                'وقت الاقتباس: %s · الجلسة: %s\n%s') % (
            c.get('name') or k, k, c.get('level'), c.get('px'),
            c.get('time') or 'غير معروف', c.get('date') or '—', SITE)
        ok, note = send(token, chat_id, text)
        print('تليجرام %s: %s %s' % (k, 'تم' if ok else 'فشل', note))
    print('تليجرام: chat_id=%s' % chat_id)
    return 0


if __name__ == '__main__':
    sys.exit(main())
