from __future__ import annotations

import asyncio
import json
from collections import deque
from datetime import datetime, timezone
from typing import Any

from .providers import bybit_linear_tickers

def normalize_liquidation_event(payload: dict[str, Any], fallback_symbol: str = "") -> dict[str, Any]:
    return {
        "symbol": str(payload.get("s") or payload.get("symbol") or fallback_symbol),
        "side": str(payload.get("S") or payload.get("side") or "UNKNOWN").upper(),
        "quantity": payload.get("v") or payload.get("qty") or payload.get("size"),
        "price": payload.get("p") or payload.get("price"),
        "event_time_ms": payload.get("T") or payload.get("updatedTime") or payload.get("ts"),
        "received_at": datetime.now(timezone.utc).isoformat(),
        "raw": payload,
    }

class BybitLiquidationCollector:
    def __init__(self) -> None:
        self.connected = False
        self.subscribed = False
        self.last_message_at: str | None = None
        self.last_error: str | None = None
        self.symbols: list[str] = []
        self.events: deque[dict[str, Any]] = deque(maxlen=500)
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    async def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop.clear()
            self._task = asyncio.create_task(self.run(), name="bybit-liquidation-collector")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self.connected = False
        self.subscribed = False

    async def run(self) -> None:
        while not self._stop.is_set():
            try:
                import websockets
                ticker_rows = await bybit_linear_tickers()
                ranked = sorted(
                    (x for x in ticker_rows if str(x.get("symbol", "")).endswith("USDT")),
                    key=lambda x: float(x.get("turnover24h") or 0),
                    reverse=True,
                )
                self.symbols = [str(x["symbol"]) for x in ranked[:20]]
                if not self.symbols:
                    raise RuntimeError("Bybit returned no linear USDT symbols for liquidation subscription")
                topics = [f"allLiquidation.{symbol}" for symbol in self.symbols]
                uri = "wss://stream.bybit.com/v5/public/linear"
                async with websockets.connect(uri, ping_interval=20, ping_timeout=20, close_timeout=5, max_queue=512) as ws:
                    await ws.send(json.dumps({"op": "subscribe", "args": topics}))
                    self.connected = True
                    self.subscribed = False
                    self.last_error = None
                    while not self._stop.is_set():
                        raw = await asyncio.wait_for(ws.recv(), timeout=90)
                        message = json.loads(raw)
                        if message.get("op") == "subscribe":
                            self.subscribed = bool(message.get("success"))
                            if not self.subscribed:
                                raise RuntimeError(f"Bybit rejected liquidation subscription: {message}")
                        topic = str(message.get("topic", ""))
                        if topic.startswith("allLiquidation."):
                            fallback = topic.split(".", 1)[1]
                            data = message.get("data") or []
                            if isinstance(data, dict):
                                data = [data]
                            for item in data:
                                if isinstance(item, dict):
                                    self.events.appendleft(normalize_liquidation_event(item, fallback))
                            self.last_message_at = datetime.now(timezone.utc).isoformat()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.connected = False
                self.subscribed = False
                self.last_error = f"{type(exc).__name__}: {exc}"
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=8)
                except asyncio.TimeoutError:
                    pass
        self.connected = False
        self.subscribed = False

    def snapshot(self, symbol: str | None = None, limit: int = 100) -> dict[str, Any]:
        filtered = list(self.events)
        if symbol:
            key = symbol.upper().replace("-", "")
            filtered = [x for x in filtered if x["symbol"].upper().replace("-", "") == key]
        return {
            "status": "ACTIVE" if self.connected and self.subscribed else "DEGRADED",
            "connected": self.connected,
            "subscribed": self.subscribed,
            "symbols": self.symbols,
            "event_count_buffered": len(self.events),
            "last_message_at": self.last_message_at,
            "last_error": self.last_error,
            "events": filtered[:max(1, min(limit, 500))],
            "note": "تدفق تصفيات العقود العامة؛ عدم وجود أحداث في النافذة الحالية لا يعني توقف المصدر.",
        }

collector = BybitLiquidationCollector()
