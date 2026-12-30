#!/usr/bin/env python3
"""Long polling لتليجرام — مصمم يشتغل جوه GitHub Actions ويجدّد نفسه.

- getUpdates بـtimeout=50 (long poll).
- أول تشغيل بـoffset=-1 عشان ميردش على رسايل قديمة.
- قبل ما يخرج بيبعت أمر workflow_dispatch لنفسه (GITHUB_TOKEN) عشان مفيش فجوة.
- cron احتياطي في الوركفلو لو الـdispatch فشل.

متغيرات البيئة:
  TELEGRAM_BOT_TOKEN   (مطلوب) — من GitHub Secrets
  GITHUB_TOKEN         (اختياري) — لإعادة تشغيل الوركفلو
  BOT_MAX_RUNTIME_S    مدة اللوب (افتراضي 19500 = 5 ساعات و٢٥ دقيقة)
  BOT_POLL_TIMEOUT     ثواني long poll (افتراضي 50)
  BOT_DISPATCH_BEFORE  ثواني قبل الخروج نطلب التجديد (افتراضي 180)
  BOT_API_BASE         (للاختبار) افتراضي https://api.telegram.org
  BOT_GITHUB_API       (للاختبار) افتراضي https://api.github.com
  BOT_DISABLE_DISPATCH=1  يمنع التجديد (للاختبار)
"""
from __future__ import annotations

import json
import os
import signal
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot import reply, telegram  # noqa: E402

API_BASE = (os.environ.get("BOT_API_BASE") or "https://api.telegram.org").rstrip("/")
GH_API = (os.environ.get("BOT_GITHUB_API") or "https://api.github.com").rstrip("/")
MAX_RUNTIME_S = int(os.environ.get("BOT_MAX_RUNTIME_S") or 19500)
POLL_TIMEOUT = int(os.environ.get("BOT_POLL_TIMEOUT") or 50)
DISPATCH_BEFORE = int(os.environ.get("BOT_DISPATCH_BEFORE") or 180)
DISABLE_DISPATCH = os.environ.get("BOT_DISABLE_DISPATCH", "").lower() in ("1", "true", "yes")

_started = time.time()
_dispatched = {"done": False, "ok": False}


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def api(method: str, **params):
    tok = telegram.token()
    if not tok:
        raise SystemExit("TELEGRAM_BOT_TOKEN مش موجود في البيئة (GitHub Secret).")
    url = f"{API_BASE}/bot{tok}/{method}"
    body = json.dumps({k: v for k, v in params.items() if v is not None}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=POLL_TIMEOUT + 20) as r:
        return json.loads(r.read().decode())


def handle_update(update: dict) -> None:
    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    if not chat_id:
        return
    text = (msg.get("text") or "").strip()
    try:
        answer = reply.answer(text)
    except Exception as exc:  # noqa: BLE001
        answer = f"حصلت مشكلة في قراءة بيانات الموقع ({type(exc).__name__}). جرّب تاني بعد شوية."
    sent = telegram.send(chat_id, answer)
    log(f"رد على {chat_id}: {'تمام' if sent.get('ok') else 'فشل — ' + str(sent.get('error'))[:80]}")


def drain_backlog() -> int | None:
    """أول تشغيل: نتخطى أي رسايل قديمة ونبدأ من آخر update_id."""
    try:
        out = api("getUpdates", offset=-1, limit=1, timeout=0)
        updates = out.get("result") or []
        if updates:
            return int(updates[-1]["update_id"]) + 1
    except Exception as exc:  # noqa: BLE001
        log(f"تعذّر قراءة آخر update: {type(exc).__name__}")
    return None


def dispatch_successor(reason: str) -> bool:
    """بيبعت workflow_dispatch لنفسه قبل الخروج عشان اللوب يفضل شغال."""
    if DISABLE_DISPATCH:
        log("التجديد متوقف (BOT_DISABLE_DISPATCH).")
        return False
    token = (os.environ.get("GITHUB_TOKEN") or "").strip()
    repo = (os.environ.get("GITHUB_REPOSITORY") or "").strip()
    workflow = (os.environ.get("BOT_WORKFLOW") or "bot.yml").strip()
    ref = (os.environ.get("BOT_REF") or os.environ.get("GITHUB_REF_NAME") or "main").strip()
    if not token or not repo:
        log("مفيش GITHUB_TOKEN/GITHUB_REPOSITORY — التجديد مش ممكن (الـcron هيغطي).")
        return False
    url = f"{GH_API}/repos/{repo}/actions/workflows/{urllib.parse.quote(workflow)}/dispatches"
    body = json.dumps({"ref": ref}).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
        "User-Agent": "egx-signals-bot",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            ok = r.status in (201, 204)
        log(f"التجديد ({reason}): {'تم' if ok else 'رد غريب'}")
        _dispatched.update(done=True, ok=ok)
        return ok
    except urllib.error.HTTPError as exc:
        log(f"التجديد ({reason}) فشل: HTTP {exc.code} — الـcron هيغطي.")
    except Exception as exc:  # noqa: BLE001
        log(f"التجديد ({reason}) فشل: {type(exc).__name__}")
    _dispatched.update(done=True, ok=False)
    return False


def _on_signal(signum, _frame):
    log(f"إشارة {signum} — بنخرج بأمان.")
    if not _dispatched["done"]:
        dispatch_successor("signal")
    raise SystemExit(0)


def main() -> int:
    if not telegram.token():
        log("مفيش TELEGRAM_BOT_TOKEN — وقفت.")
        return 2
    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    deadline = _started + MAX_RUNTIME_S
    offset = drain_backlog()
    log(f"بدأت. offset={offset} · هشغّل {MAX_RUNTIME_S // 60} دقيقة.")

    backoff = 3
    while time.time() < deadline - DISPATCH_BEFORE:
        try:
            out = api("getUpdates", offset=offset, timeout=POLL_TIMEOUT,
                      allowed_updates=["message"])
            backoff = 3
        except urllib.error.HTTPError as exc:
            if exc.code == 409:
                log("409 — فيه نسخة تانية بتقرأ. هستنى 30 ثانية.")
                time.sleep(30)
                continue
            if exc.code == 401:
                log("401 — التوكن غلط أو متلغي. وقفت.")
                return 3
            log(f"HTTP {exc.code} — هستنى {backoff} ثانية.")
            time.sleep(backoff)
            backoff = min(60, backoff * 2)
            continue
        except Exception as exc:  # noqa: BLE001
            log(f"{type(exc).__name__} — هستنى {backoff} ثانية.")
            time.sleep(backoff)
            backoff = min(60, backoff * 2)
            continue

        for update in out.get("result") or []:
            offset = int(update["update_id"]) + 1
            handle_update(update)

    dispatch_successor("نهاية المدة")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
