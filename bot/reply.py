"""تحويل رسالة المستخدم لرد نصي — كل رقم من ملفات الموقع، ولو مش موجود نقول كده."""
from __future__ import annotations

import re

from . import data

MAX_LEN = 3800

HELP = (
    "أنا بوت إشارات EGX. اسألني:\n"
    "· سعر سهم — مثال: «سعر ZMID» أو «أخبار COSG»\n"
    "· «تقرير» — EGX30 والتحركات وحالة الكارت\n"
    "· «الكارت» — مؤهل/مراقبة/بلا نمط\n"
    "· «قبل الاختراق» · «مرشحي الانفجار»\n"
    "· «النموذج التاني» — نموذج القوة النسبية\n"
    "· «درس ...» — من مكتبة الدروس\n"
    "· «آخر تحديث» — وقت تحديث الملفات\n"
    "مفيش رقم من عندي: كل حاجة من ملفات الموقع، ولو مش موجودة أقول «مش عندي»."
)


def _clip(text: str) -> str:
    text = (text or "").strip()
    return text if len(text) <= MAX_LEN else text[: MAX_LEN - 20] + "…"


def _stamp_line(name: str = "live") -> str:
    s = data.stamp(name)
    return f"آخر تحديث: {s}" if s else ""


def price_answer(ticker: str) -> str:
    item = None
    for it in data.live_items():
        if str(it.get("ticker", "")).upper() == ticker:
            item = it
            break
    if not item:
        return f"مفيش سهم بالكود {ticker} في قوائم الموقع — مش هخترع رقم."
    parts = [f"{ticker} — {item.get('name','')}".strip(" —")]
    parts.append(f"{item.get('last_price')} جنيه")
    if item.get("last_price_label_ar"):
        parts.append(item["last_price_label_ar"])
    if item.get("last_price_at"):
        parts.append(f"اقتباس {item['last_price_at']}")
    lines = [" · ".join(parts)]

    try:
        card = data.card_facts()
        if ticker in (card.get("watch_tickers") or []):
            lines.append("في المراقبة النهاردة.")
    except data.Unavailable:
        pass
    try:
        for r in data.rows("prebreak"):
            if str(r.get("ticker") or r.get("tk")) == ticker:
                lines.append("من مرشحي «قبل الاختراق».")
                break
    except data.Unavailable:
        pass
    try:
        for r in data.rows("spike_candidates"):
            if str(r.get("ticker")) == ticker:
                flags = "، ".join(r.get("flags_ar") or [])
                lines.append(f"في مرشحي الانفجار بدرجة {r.get('score')}" + (f" ({flags})" if flags else ""))
                break
    except data.Unavailable:
        pass
    try:
        for p in data.rows("review_v7"):
            if str(p.get("ticker")) == ticker:
                lines.append(f"مراجعة آخر كارت: {p.get('status_ar','')} — "
                             f"{(p.get('comment_ar') or '')[:160]}")
                break
    except data.Unavailable:
        pass
    try:
        hist = [e for e in data.rows("history") if str(e.get("ticker")) == ticker]
        if hist:
            last = hist[-1]
            lines.append(f"آخر صفقة مسجلة: {last.get('outcome')} · {last.get('ret_pct')}% ({last.get('date')})")
    except data.Unavailable:
        pass
    s = _stamp_line()
    if s:
        lines.append(s)
    return _clip("\n".join(lines))


def card_answer() -> str:
    c = data.card_facts()
    parts = [f"جلسة {c['session']}" if c["session"] else "الكارت"]
    if c["total"] is not None:
        parts.append(f"من {c['total']} سهم")
    if c["qualified"] is not None:
        parts.append(f"مؤهل {c['qualified']}")
    if c["watch"] is not None:
        wt = "، ".join(c["watch_tickers"])
        parts.append(f"مراقبة {c['watch']}" + (f" ({wt})" if wt else ""))
    if c["no_pattern"] is not None:
        parts.append(f"بلا نمط {c['no_pattern']}")
    if c["excluded"] is not None:
        parts.append(f"مستثنى {c['excluded']}")
    out = [" · ".join(parts) + "."]
    if c["bar_date"]:
        out.append(f"الشمعة اللي الكارت مبني عليها: {c['bar_date']}.")
    out.append("ده شرط ميكانيكي مش توصية.")
    s = _stamp_line("live")
    if s:
        out.append(s)
    return _clip("\n".join(out))


def report_answer() -> str:
    out: list[str] = []
    try:
        idx = data.egx30()
        if idx:
            arrow = "▲" if idx["dir"] == "▲" else ("▼" if idx["dir"] == "▼" else "")
            out.append(f"EGX30 {idx['value']:,.2f} {arrow} {idx['change_pct']:+.2f}%")
    except data.Unavailable:
        out.append("EGX30: مش متاح دلوقتي.")
    try:
        gain = data.movers("gainers", 3)
        if gain:
            out.append("أعلى تحركات: " + " · ".join(f"{g['name']} {g['change']}" for g in gain))
    except data.Unavailable:
        pass
    try:
        lose = data.movers("losers", 1)
        if lose:
            out.append("أكبر هبوط: " + " · ".join(f"{g['name']} {g['change']}" for g in lose))
    except data.Unavailable:
        pass
    try:
        out.append(card_answer().split("\n")[0])
    except data.Unavailable:
        out.append("حالة الكارت: مش متاحة دلوقتي.")
    try:
        pre = data.load("prebreak")
        rs = pre.get("rows") or []
        names = "، ".join(str(r.get("ticker") or r.get("tk")) for r in rs[:8])
        out.append(f"قبل الاختراق {pre.get('count', len(rs))}" + (f": {names}" if names else ""))
    except data.Unavailable:
        pass
    out.append("ده شرط ميكانيكي مش توصية.")
    s = _stamp_line()
    if s:
        out.append(s)
    return _clip("\n".join(out))


def side_model_answer() -> str:
    sm = data.load("side_model")
    active = sm.get("active")
    title = sm.get("title_ar") or "النموذج التاني"
    out = [f"{title} — " + ("شغال النهاردة" if active else "متوقف النهاردة")]
    if sm.get("active_reason_ar"):
        out.append(str(sm["active_reason_ar"]))
    cands = sm.get("candidates") or []
    if cands:
        names = "، ".join(str(c.get("ticker") or c.get("tk")) for c in cands[:8])
        out.append(f"مرشحين {len(cands)}: {names}")
    if sm.get("exit_ar"):
        out.append(str(sm["exit_ar"])[:240])
    if sm.get("updated_at"):
        out.append(f"آخر تحديث: {sm['updated_at']}")
    return _clip("\n".join(out))


def prebreak_answer() -> str:
    pre = data.load("prebreak")
    rs = pre.get("rows") or []
    lines = [f"قبل الاختراق — {pre.get('count', len(rs))} مرشح"]
    for r in rs[:10]:
        tk = r.get("ticker") or r.get("tk") or ""
        px = r.get("close") or r.get("px") or ""
        lines.append(f"· {tk} {px}".strip())
    if pre.get("caveat_ar"):
        lines.append(str(pre["caveat_ar"])[:200])
    if pre.get("generated_at_cairo"):
        lines.append(f"آخر تحديث: {pre['generated_at_cairo']}")
    return _clip("\n".join(lines))


def spike_answer() -> str:
    sc = data.load("spike_candidates")
    rs = sc.get("rows") or []
    lines = [f"مرشحي الانفجار — أعلى {min(5, len(rs))} بدرجة"]
    for r in rs[:5]:
        flags = "، ".join(r.get("flags_ar") or [])
        lines.append(f"· {r.get('ticker')} — درجة {r.get('score')}" + (f": {flags}" if flags else ""))
    if sc.get("generated_at_cairo"):
        lines.append(f"آخر تحديث: {sc['generated_at_cairo']}")
    return _clip("\n".join(lines))


def lessons_answer(q: str) -> str:
    items = data.load("lessons")
    items = items if isinstance(items, list) else items.get("items", [])
    words = [w for w in re.split(r"\s+", q) if len(w) > 2]

    def score(it):
        blob = " ".join(str(it.get(k, "")) for k in
                        ("title", "name", "tk", "principle", "conclusion", "verdict")).lower()
        return sum(1 for w in words if w in blob)

    ranked = sorted(items, key=score, reverse=True)
    hits = [x for x in ranked if score(x) > 0][:2]
    if not hits:
        return "مفيش درس قريب من كلامك في مكتبة الدروس."
    out = ["دروس قريبة من سؤالك:"]
    for h in hits:
        out.append(f"· {h.get('title') or h.get('name')}: {(h.get('principle') or '')[:220]}")
    return _clip("\n".join(out))


def stamps_answer() -> str:
    lines = []
    for name, label in (("live", "الأسعار"), ("card_rows", "الكارت"),
                        ("prebreak", "قبل الاختراق"), ("spike_candidates", "مرشحي الانفجار")):
        s = data.stamp(name)
        lines.append(f"{label}: {s or 'مش متاح'}")
    try:
        sm = data.load("side_model")
        lines.append(f"النموذج التاني: {sm.get('updated_at') or 'مش متاح'}")
    except data.Unavailable:
        pass
    return _clip("\n".join(lines))


def history_answer() -> str:
    hs = data.rows("history")
    if not hs:
        return "مفيش صفقات مسجلة في الملف."
    out = ["آخر الصفقات:"]
    for e in hs[-6:]:
        out.append(f"· {e.get('ticker')} — {e.get('outcome')} · {e.get('ret_pct')}% ({e.get('date')})")
    out.append(f"آخر تحديث: {data.stamp('history') or '—'}")
    return _clip("\n".join(out))


def answer(text: str) -> str:
    q = (text or "").strip()
    if not q:
        return HELP
    low = q.lower()
    if low in ("/start", "/help", "help", "مساعده", "مساعدة", "ابدأ"):
        return HELP
    if any(w in q for w in ("آخر تحديث", "اخر تحديث", "الوقت")):
        return stamps_answer()
    if any(w in q for w in ("تقرير", "إغلاق", "اغلاق")) or "egx" in low:
        return report_answer()
    if any(w in q for w in ("النموذج التاني", "النموذج الآخر", "قوة نسبية", "side model")):
        return side_model_answer()
    if "قبل الاختراق" in q or "قبل الانفجار" in q:
        return prebreak_answer()
    if "انفجار" in q or "سبايك" in q:
        return spike_answer()
    if any(w in q for w in ("درس", "دروس")):
        return lessons_answer(q)
    if any(w in q for w in ("الكارت", "كارت", "مراقبة", "مؤهل", "ممنوع", "حالة")):
        return card_answer()
    if any(w in q for w in ("سجل", "صفقات", "الصفقات")):
        return history_answer()

    ticker = data.find_ticker(q)
    if ticker:
        return price_answer(ticker)
    latin = [t for t in re.findall(r"\b([A-Z]{3,8})\b", q.upper()) if t not in {"EGX", "EGX30", "EGX70", "EGX100"}]
    if latin:
        return f"مش عندي سهم بالكود {latin[0]} في قوائم الموقع — مش هخترع رقم."
    if any(w in q for w in ("مرشح", "مرشحين", "أسماء", "اقترح")):
        return prebreak_answer()
    return "مش عندي الرقم ده في ملفات الموقع.\n" + HELP
