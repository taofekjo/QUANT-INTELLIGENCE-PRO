from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable


Runner = Callable[[], Awaitable[dict[str, Any]]]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class EngineSupervisor:
    """Bounded periodic runner with overlap protection and truthful execution state."""

    def __init__(self) -> None:
        self._runners: dict[str, tuple[str, int, Runner]] = {}
        self._scheduled: set[str] = set()
        self._states: dict[str, dict[str, Any]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._tasks: list[asyncio.Task] = []
        self._stopping = asyncio.Event()

    def register(self, engine_id: str, name: str, interval_seconds: int, runner: Runner, *, scheduled: bool = True) -> None:
        # Startup hooks can be re-entered during reloads or overlapping deploys.
        # Keep the first runner for an ID; duplicate registration must not take
        # the entire FastAPI service offline.
        if engine_id in self._runners:
            return
        self._runners[engine_id] = (name, max(30, int(interval_seconds)), runner)
        if scheduled:
            self._scheduled.add(engine_id)
        self._locks[engine_id] = asyncio.Lock()
        self._states[engine_id] = {
            "engine_id": engine_id, "name": name, "status": "IDLE",
            "last_started_at": None, "last_finished_at": None,
            "last_success_at": None, "last_duration_ms": None,
            "run_count": 0, "success_count": 0, "failure_count": 0,
            "last_result": None, "last_error": "بانتظار أول تشغيل يدوي؛ لم يتم الادعاء بأن المحرك نشط قبل اختباره.",
            "interval_seconds": max(30, int(interval_seconds)),
        }

    async def run_once(self, engine_id: str) -> dict[str, Any]:
        if engine_id not in self._runners:
            raise KeyError(engine_id)
        name, interval, runner = self._runners[engine_id]
        lock = self._locks[engine_id]
        if lock.locked():
            return {**self._states[engine_id], "skipped": True, "skip_reason": "RUN_ALREADY_IN_PROGRESS"}
        async with lock:
            state = self._states[engine_id]
            started = datetime.now(timezone.utc)
            state.update(status="RUNNING", last_started_at=started.isoformat(), last_error=None)
            try:
                result = await asyncio.wait_for(runner(), timeout=150)
                finished = datetime.now(timezone.utc)
                self._validate_result(result)
                summary = self._summarize(result)
                state.update(
                    status="ACTIVE", last_finished_at=finished.isoformat(),
                    last_success_at=finished.isoformat(),
                    last_duration_ms=round((finished-started).total_seconds()*1000, 2),
                    run_count=state["run_count"]+1, success_count=state["success_count"]+1,
                    last_result=summary, last_error=None,
                )
            except asyncio.CancelledError:
                state.update(status="DEGRADED", last_error="RUN_CANCELLED")
                raise
            except Exception as exc:
                finished = datetime.now(timezone.utc)
                state.update(
                    status="DEGRADED", last_finished_at=finished.isoformat(),
                    last_duration_ms=round((finished-started).total_seconds()*1000, 2),
                    run_count=state["run_count"]+1, failure_count=state["failure_count"]+1,
                    last_error=f"{type(exc).__name__}: {exc}",
                )
            return dict(state)

    @staticmethod
    def _validate_result(result: Any) -> None:
        """Do not mark a scheduled engine ACTIVE when every provider failed."""
        if not isinstance(result, dict):
            raise RuntimeError("Runner returned no structured result")
        if result.get("ready") is False:
            raise RuntimeError(str(result.get("reason") or "Required market data is not ready"))
        result_status = str(result.get("status") or "").upper()
        if result_status in {"DATA_ERROR", "DISABLED", "NOT_CONNECTED", "DEGRADED"}:
            detail = result.get("error") or result.get("reason") or result.get("policy") or result_status
            raise RuntimeError(str(detail))
        errors = result.get("provider_errors") or result.get("errors") or []
        count = result.get("count")
        universe_count = result.get("universe_count")
        analyzed_count = result.get("analyzed_count")
        has_data = any(
            isinstance(value, (int, float)) and value > 0
            for value in (count, universe_count, analyzed_count,
                          result.get("successful_symbols"), result.get("symbols_checked"))
        )
        if errors and not has_data:
            details = "; ".join(
                str(item.get("error") or item.get("source") or item)
                if isinstance(item, dict) else str(item)
                for item in errors[:3]
            )
            raise RuntimeError(f"All usable data sources failed: {details}")

    @staticmethod
    def _summarize(result: Any) -> dict[str, Any]:
        if not isinstance(result, dict):
            return {"result_type": type(result).__name__}
        summary = {
            key: result[key] for key in (
                "mode", "market", "count", "universe_count", "analyzed_count",
                "symbols_checked", "successful_symbols", "provider_errors", "telegram",
                "providers", "provider_count", "engine_id", "ready", "reason"
            ) if key in result
        }
        rows = result.get("opportunities")
        if isinstance(rows, list):
            summary["top_opportunities"] = [
                {
                    "symbol": getattr(row, "symbol", None) if not isinstance(row, dict) else row.get("symbol"),
                    "score": getattr(row, "score", None) if not isinstance(row, dict) else row.get("score"),
                    "classification": getattr(row, "classification", None) if not isinstance(row, dict) else row.get("classification"),
                } for row in rows[:10]
            ]
        if not summary:
            summary = {"keys": list(result.keys())[:20]}
        return summary

    async def _loop(self, engine_id: str, interval: int) -> None:
        while not self._stopping.is_set():
            await self.run_once(engine_id)
            try:
                await asyncio.wait_for(self._stopping.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    async def start(self) -> None:
        if self._tasks:
            return
        self._stopping.clear()
        self._tasks = [
            asyncio.create_task(self._loop(engine_id, interval), name=f"engine-{engine_id}")
            for engine_id in self._scheduled
            for _, interval, _ in (self._runners[engine_id],)
        ]

    async def stop(self) -> None:
        self._stopping.set()
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    def snapshot(self) -> dict[str, Any]:
        return {
            "mode": "paper", "live_trading_enabled": False,
            "scheduler_running": bool(self._tasks) and not self._stopping.is_set(),
            "registered_count": len(self._runners),
            "scheduled_count": len(self._scheduled),
            "manual_count": len(self._runners) - len(self._scheduled),
            "engines": [dict(state) for state in self._states.values()],
        }


supervisor = EngineSupervisor()
