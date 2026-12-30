"""قراءة ملفات موقع إشارات EGX — stdlib بس، كاش ١٠ دقايق، ومفيش اختراع أرقام."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

BASE = (os.environ.get("EGX_BASE") or "https://bebo698.github.io/egx-signals").rstrip("/")
EAC_URL = os.environ.get("EGX_EAC_URL") or "https://eac-finance.com/en/market-summary/"
TTL_S = int(os.environ.get("EGX_TTL_S") or 600)
TIMEOUT_S = float(os.environ.get("EGX_TIMEOUT_S") or 8)

PATHS = {
    "card_rows": ["card_rows.json", "data/card_rows.json"],
    "live": ["data/live.json", "live.json"],
    "prebreak": ["data/prebreak_candidates.json", "prebreak_candidates.json"],
    "spike_candidates": ["data/spike_candidates.json", "spike_candidates.json"],
    "spike_research": ["data/spike_research.json", "spike_research.json"],
    "lessons": ["data/lessons.json", "lessons.json"],
    "history": ["data/history.json", "history.json"],
    "review_v7": ["data/review_v7.json", "review_v7.json"],
    "side_model": ["data/side_model.json", "side_model.json"],
    "signal": ["data/signal.json", "signal.json"],
    "movers_why": ["data/movers_why.json", "movers_why.json"],
}

_cache: dict[str, tuple[float, object]] = {}
_eac: dict[str, tuple[float, str]] = {}
_lock = threading.Lock()


class Unavailable(RuntimeError):
    pass


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "egx-signals-bot/0.1",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return json.loads(r.read().decode("utf-8"))


def load(name: str, force: bool = False):
    now = time.time()
    with _lock:
        hit = _cache.get(name)
    if hit and not force and now - hit[0] < TTL_S:
        return hit[1]
    err = None
    for path in PATHS.get(name, []):
        try:
            data = _get_json(f"{BASE}/{path}")
            with _lock:
                _cache[name] = (now, data)
            return data
        except Exception as exc:  # noqa: BLE001
            err = exc
    with _lock:
        hit = _cache.get(name)
    if hit:
        return hit[1]
    raise Unavailable(f"{name}: {type(err).__name__ if err else 'missing'}")


def clear_cache():
    with _lock:
        _cache.clear()
        _eac.clear()


def stamp(name: str = "live") -> str:
    try:
        data = load(name)
    except Unavailable:
        return ""
    if isinstance(data, dict):
        for k in ("generated_at_cairo", "updated_at", "generated_at"):
            if data.get(k):
                return str(data[k]).replace("T", " ")[:16]
        ps = data.get("price_stamp")
        if isinstance(ps, dict) and ps.get("generated_at"):
            return str(ps["generated_at"]).replace("T", " ")[:16]
    return ""


# --------------------------------------------------------------- eac / EGX30
def eac_html() -> str:
    now = time.time()
    with _lock:
        hit = _eac.get("eac")
    if hit and now - hit[0] < TTL_S:
        return hit[1]
    try:
        req = urllib.request.Request(EAC_URL, headers={
            "User-Agent": "Mozilla/5.0 (compatible; egx-signals-bot/0.1)", "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            html = r.read().decode("utf-8", "ignore")
        with _lock:
            _eac["eac"] = (now, html)
        return html
    except Exception:  # noqa: BLE001
        with _lock:
            hit = _eac.get("eac")
        if hit:
            return hit[1]
        raise Unavailable("eac")


def _text(seg: str) -> str:
    seg = re.sub(r"<script[\s\S]*?</script>", " ", seg)
    seg = re.sub(r"<[^>]+>", " ", seg)
    return re.sub(r"\s+", " ", seg)


def egx30() -> dict:
    html = eac_html()
    i = html.find("Market Indices")
    seg = _text(html[i: i + 4000]) if i >= 0 else _text(html[:60000])
    m = re.search(r"EGX30\s*(▲|▼)?\s*([-+]?[0-9.]+)\s*%\s*([0-9,]+(?:\.[0-9]+)?)", seg)
    if not m:
        return {}
    return {"dir": m.group(1) or "", "change_pct": float(m.group(2)),
            "value": float(m.group(3).replace(",", ""))}


def movers(section: str = "gainers", limit: int = 3) -> list[dict]:
    html = eac_html()
    i = html.find('data-egid-live-slot="%s"' % ("gainers" if section == "gainers" else "losers"))
    if i < 0:
        i = html.find("Top Gainers" if section == "gainers" else "Top Losers")
    if i < 0:
        return []
    rows = re.findall(
        r"<strong>([^<]+)</strong><small>([^<]+)</small></td>\s*<td>([^<]+)</td>\s*"
        r"<td><span[^>]*>([^<]+)</span></td>", html[i: i + 6000])
    return [{"name": n.strip(), "code": c.strip(), "price": p.strip(), "change": ch.strip()}
            for n, c, p, ch in rows[:limit]]


# ------------------------------------------------------------------ helpers
def live_items() -> list[dict]:
    data = load("live")
    return (data.get("items") if isinstance(data, dict) else data) or []


def find_ticker(text: str) -> str | None:
    known = {str(i.get("ticker", "")).upper() for i in live_items()}
    for tok in re.findall(r"\b([A-Z]{2,8})\b", (text or "").upper()):
        if tok in known:
            return tok
    return None


def _count(v, default=None):
    if isinstance(v, dict):
        return v.get("count", default)
    return v if v is not None else default


def card_facts() -> dict:
    card = load("card_rows")
    cls = card.get("classification") or {}
    watch = ((card.get("watch") or {}).get("items") or [])
    return {
        "session": card.get("session") or card.get("date") or "",
        "bar_date": card.get("bar_date") or "",
        "total": _count(cls.get("total")),
        "qualified": _count(cls.get("qualified")),
        "watch": _count(cls.get("watch"), len(watch)),
        "no_pattern": _count(cls.get("no_pattern")),
        "excluded": _count(cls.get("excluded")),
        "watch_tickers": [w.get("ticker") for w in watch if w.get("ticker")],
        "stamp": stamp("card_rows"),
    }


def rows(name: str) -> list[dict]:
    data = load(name)
    if isinstance(data, dict):
        return data.get("rows") or data.get("picks") or data.get("entries") or []
    return data if isinstance(data, list) else []
