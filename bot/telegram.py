"""إرسال رسائل تليجرام — stdlib بس."""
from __future__ import annotations

import json
import os
import urllib.request


def token() -> str:
    return (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()


def secret() -> str:
    return (os.environ.get("TELEGRAM_WEBHOOK_SECRET") or "").strip()


def send(chat_id, text: str, timeout: float = 8.0) -> dict:
    tok = token()
    if not tok:
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN مش مضبوط"}
    base = (os.environ.get("BOT_API_BASE") or "https://api.telegram.org").rstrip("/")
    url = f"{base}/bot{tok}/sendMessage"
    body = json.dumps({"chat_id": chat_id, "text": text,
                       "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:200]}
