from __future__ import annotations

import html
import os
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path

import httpx

DB_PATH = os.getenv("PAPER_DB_PATH", "/tmp/quant_intelligence_paper.sqlite3")


def _db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS telegram_config (
        id INTEGER PRIMARY KEY CHECK(id=1), bot_token TEXT NOT NULL,
        chat_id TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
        min_score INTEGER NOT NULL DEFAULT 72, updated_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS telegram_sent (
        symbol TEXT PRIMARY KEY, classification TEXT NOT NULL,
        sent_at TEXT NOT NULL, score REAL NOT NULL
    )""")
    return db


def get_settings():
    with _db() as db:
        row = db.execute("SELECT chat_id, enabled, min_score, updated_at FROM telegram_config WHERE id=1").fetchone()
    return {"configured": bool(row), "enabled": bool(row["enabled"]) if row else False,
            "chat_id": row["chat_id"] if row else "", "min_score": row["min_score"] if row else 72,
            "token_saved": bool(row), "updated_at": row["updated_at"] if row else None}


def save_settings(bot_token: str, chat_id: str, enabled: bool, min_score: int):
    token, target = bot_token.strip(), chat_id.strip()
    if not token or ":" not in token or not target:
        raise ValueError("أدخل Bot Token صحيحاً ومعرّف القناة أو المحادثة.")
    now = datetime.now(timezone.utc).isoformat()
    with _db() as db:
        db.execute("""INSERT INTO telegram_config(id,bot_token,chat_id,enabled,min_score,updated_at)
        VALUES(1,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET bot_token=excluded.bot_token,
        chat_id=excluded.chat_id, enabled=excluded.enabled, min_score=excluded.min_score,
        updated_at=excluded.updated_at""", (token, target, int(enabled), min_score, now))
    return get_settings()


async def _send(token: str, chat_id: str, text: str):
    async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=5.0)) as client:
        response = await client.post(f"https://api.telegram.org/bot{token}/sendMessage",
                                     json={"chat_id": chat_id, "text": text,
                                           "parse_mode": "HTML", "disable_web_page_preview": True})
        response.raise_for_status()
        payload = response.json()
        if not payload.get("ok"):
            raise RuntimeError(payload.get("description", "Telegram API rejected the message"))
        return payload.get("result", {})


async def test_telegram():
    with _db() as db:
        row = db.execute("SELECT bot_token,chat_id FROM telegram_config WHERE id=1").fetchone()
    if not row:
        raise ValueError("احفظ إعدادات Telegram أولاً.")
    await _send(row["bot_token"], row["chat_id"],
                "🟢 <b>QUANT INTELLIGENCE PRO</b>\nتم اختبار اتصال التنبيهات بنجاح.\nالوضع: Paper Trading فقط.")
    return {"ok": True, "message": "تم إرسال رسالة الاختبار إلى الوجهة المحددة."}


async def notify_qualified(opportunities):
    with _db() as db:
        config = db.execute("SELECT * FROM telegram_config WHERE id=1").fetchone()
    if not config or not config["enabled"]:
        return {"enabled": False, "sent": 0, "skipped": 0}
    sent = skipped = 0
    now = datetime.now(timezone.utc)
    for item in opportunities:
        score = float(item.score or 0)
        grade = str(item.classification or "")
        if grade not in {"GOLD", "GREEN"} or score < config["min_score"] or item.phase == "DATA_INCOMPLETE":
            continue
        symbol = str(item.symbol)
        with _db() as db:
            prior = db.execute("SELECT classification,sent_at,score FROM telegram_sent WHERE symbol=?", (symbol,)).fetchone()
        if prior:
            try:
                last = datetime.fromisoformat(prior["sent_at"])
                if now - last < timedelta(minutes=30) and prior["classification"] == grade:
                    skipped += 1
                    continue
            except ValueError:
                pass
        metrics = item.metrics or {}
        evidence = "\n".join("• " + html.escape(str(x)) for x in (item.evidence or [])[:4])
        message = (
            f"🚨 <b>فرصة مبكرة — {html.escape(grade)}</b>\n"
            f"العملة: <b>{html.escape(symbol)}</b>\n"
            f"السعر: <code>{item.last_price}</code>\n"
            f"التقييم: <b>{score:.1f}/100</b>\n"
            f"المرحلة: {html.escape(str(item.phase))}\n"
            f"RVOL: {metrics.get('rvol', '—')} | ATR: {metrics.get('atr_pct', '—')}%\n"
            f"عمق دفتر الأوامر: {metrics.get('depth_top20_quote', '—')}\n"
            f"التأكيدات: {metrics.get('confirmation_count', '—')}/5\n"
            f"{evidence}\n"
            f"⚠️ إشارة معلوماتية وليست توصية؛ تحقق من المخاطر. Paper Trading فقط."
        )
        try:
            await _send(config["bot_token"], config["chat_id"], message)
            with _db() as db:
                db.execute("""INSERT INTO telegram_sent(symbol,classification,sent_at,score)
                VALUES(?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET classification=excluded.classification,
                sent_at=excluded.sent_at,score=excluded.score""", (symbol, grade, now.isoformat(), score))
            sent += 1
        except Exception:
            skipped += 1
    return {"enabled": True, "sent": sent, "skipped": skipped}
