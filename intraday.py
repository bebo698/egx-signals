# -*- coding: utf-8 -*-
"""bibo.intraday — ماسح لحظي خلال الجلسة (v9).

    python3 intraday.py            # مسح + طبع التنبيهات بس
    python3 intraday.py --check    # للفلتر: يطبع ALERTS=<n>
    python3 intraday.py --summary  # ملخص آخر الجلسة
    python3 intraday.py --force    # مسح وطباعة الحالة كاملة (تشخيص)

القاعدة: النمط بيتأكد على إغلاق جلسة مكتملة (states_126.json) — السعر اللحظي بيحدد
بس إذا كانت الإشارة نشطة دلوقتي (فوق الدخول) أو قربت من الوقف أو وصلت الهدف.
مفيش إشارة بتتحسب على شمعة لسه بتتكوّن.
"""
import sys, os, json, datetime, csv
sys.path.insert(0, '')
from bibo import fetch

BASE = os.path.dirname(os.path.abspath(__file__))
ST = os.path.join(BASE, 'intraday_state.json')
LOG = os.path.join(BASE, 'intraday_log.csv')
POS = os.path.join(BASE, 'positions.csv')
NEAR_STOP = 1.0          # % مسافة الوقف اللي تعتبر «قرب»
CARD = {'GBCO'}          # كارت ٣٠ ديسمبر (v9) — بيتحدث كل يوم من الكارت
SRC = 'eac (مصادر مجانية — التأخير ممكن يوصل ١٥ دقيقة)'
DELAY_NOTE = 'الأسعار المجانية متأخرة لحد ١٥ دقيقة · اتأكد من السعر على شاشة ثاندر أو مباشر قبل أي أمر'


def load_state():
    if os.path.exists(ST):
        return json.load(open(ST))
    return {}


def save_state(s):
    json.dump(s, open(ST, 'w'), ensure_ascii=False, indent=1)


def positions():
    out = {}
    if not os.path.exists(POS):
        return out
    with open(POS) as f:
        for r in csv.DictReader(f):
            out[r['ticker']] = dict(entry=float(r['entry']), stop=float(r['stop']),
                                    target=float(r['target']), since='%s %s' % (r['date'], r['time']))
    return out


def run(mode='scan'):
    now = datetime.datetime.now()
    today = now.strftime('%Y-%m-%d')
    T = fetch.fetch_table()
    states = {s['t']: s for s in json.load(open(os.path.join(BASE, 'states_126.json')))}
    pos = positions()
    st = load_state()
    if st.get('date') != today:
        st = {'date': today, 'tickers': {}, 'alerts': [], 'seen': {}}
    tick = st['tickers']
    alerts = []

    def add(kind, t, px, msg):
        key = '%s|%s' % (t, kind)
        if key in st['seen']:
            return
        st['seen'][key] = now.strftime('%H:%M')
        alerts.append('• %s — %s %s · %s · سعر %s الساعة %s' % (kind, t, states.get(t, {}).get('name', '')[:20], msg, px, now.strftime('%H:%M')))

    # 1) إشارات نشطة: نمط متأكد بالإغلاق + السعر فوق الدخول دلوقتي
    for t, s in states.items():
        d = T.get(t) or {}
        px = d.get('last')
        if not px or not s.get('entry') or not s.get('stop'):
            continue
        e, stop, tgt = s['entry'], s['stop'], s['target']
        prev = tick.get(t, {}).get('above_entry')
        above = px >= e
        if s['state'] == 'دخول' and above and prev is False:
            add('إشارة نشطة', t, px, 'اخترق دخوله %.3f (فوقه %+.2f%%) · وقف %.3f · هدف %.3f' % (
                e, (px/e-1)*100, stop, tgt))
        if s['state'] == 'دخول' and not above and prev is True:
            add('رجوع تحت الدخول', t, px, 'نزل تحت دخوله %.3f (تحته %.2f%%)' % (e, (1-px/e)*100))
        tick.setdefault(t, {})['above_entry'] = above
        # 2) قرب الوقف — للمراكز وأسهم الكارت بس (مش كل الإشارات)
        if (t in pos or t in CARD) and px > stop and (px/stop-1)*100 <= NEAR_STOP:
            add('قرب الوقف', t, px, 'المسافة للوقف %.3f = %.2f%% بس' % (stop, (px/stop-1)*100))
        # 3) وصل الهدف — للمراكز وأسهم الكارت بس
        if (t in pos or t in CARD) and tgt and px >= tgt:
            add('وصل الهدف', t, px, 'الهدف %.3f اتحقق (فوقه %+.2f%%)' % (tgt, (px/tgt-1)*100))

    # 4) مراكزه هو: تنبيهات حتى لو النمط مش في states
    for t, p in pos.items():
        d = T.get(t) or {}
        px = d.get('last')
        if not px:
            continue
        if px > p['stop'] and (px/p['stop']-1)*100 <= NEAR_STOP:
            add('مركزك قرب الوقف', t, px, 'دخولك %.3f · الوقف %.3f = %.2f%% بعيد' % (
                p['entry'], p['stop'], (px/p['stop']-1)*100))
        if px >= p['target']:
            add('مركزك وصل الهدف', t, px, 'دخولك %.3f · الهدف %.3f' % (p['entry'], p['target']))

    # سجل كل مسح
    new = not os.path.exists(LOG)
    with open(LOG, 'a', newline='') as f:
        w = csv.writer(f)
        if new:
            w.writerow(['ts', 'n_alerts', 'tickers_priced'])
        w.writerow([now.strftime('%Y-%m-%d %H:%M'), len(alerts), sum(1 for t in states if (T.get(t) or {}).get('last'))])

    save_state(st)
    return now, alerts, T, states


def main():
    mode = 'scan'
    if '--check' in sys.argv: mode = 'check'
    elif '--summary' in sys.argv: mode = 'summary'
    elif '--force' in sys.argv: mode = 'force'
    now, alerts, T, states = run()
    if mode == 'check':
        print('ALERTS=%d' % len(alerts))
        for a in alerts: print(a)
        return
    if mode == 'summary':
        print('ملخص الجلسة %s' % now.strftime('%Y-%m-%d'))
        st = load_state()
        print('عدد التنبيهات المسجلة النهاردة: %d' % len(st.get('seen', {})))
        for k, v in st.get('seen', {}).items():
            print('  %s @ %s' % (k.replace('|', ' · '), v))
        return
    if mode == 'force':
        print('مسح %s · %d سهم بأسعار' % (now.strftime('%H:%M'), sum(1 for t in states if (T.get(t) or {}).get('last'))))
    if not alerts:
        print('مفيش تنبيهات ' + now.strftime('%H:%M'))
        return
    print('تنبيهات %s · مصدر %s' % (now.strftime('%H:%M'), SRC))
    for a in alerts: print(a)
    print(DELAY_NOTE)


if __name__ == '__main__':
    main()
