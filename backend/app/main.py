import asyncio
import re
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .config import settings
from .providers import (
    bybit_tickers, okx_tickers, bybit_klines, okx_candles,
    bybit_orderbook, okx_orderbook, bybit_linear_tickers,
    okx_swap_tickers, bybit_open_interest, bybit_funding_history,
    okx_funding_rate, okx_open_interest,
)
from .scanner import scan_bybit, scan_okx, enrich_opportunity
from .binance_provider import (spot_tickers as binance_spot_tickers, spot_klines as binance_spot_klines, spot_orderbook as binance_spot_orderbook, futures_tickers as binance_futures_tickers, futures_klines as binance_futures_klines, futures_orderbook as binance_futures_orderbook, futures_open_interest as binance_futures_open_interest, futures_funding_rate as binance_futures_funding_rate)
from .engines import engine_registry
from .analysis_engines_156 import run_156_engines, ENGINE_156_CATALOG
from .independent_engines import ENGINE_CATALOG, run_independent_engines
from .engine_runtime import supervisor
from .pro_tools import (
    PRO_TOOL_CATALOG, technical_snapshot, market_overview,
    mean_reversion_analysis, smart_money_snapshot, momentum_snapshot,
    build_trade_signal,
)
from .liquidations import collector
from .paper import (
    initialize_paper_store, list_positions, open_position,
    close_position, paper_summary,
)
from .telegram_alerts import get_settings, save_settings, test_telegram, notify_qualified

app = FastAPI(title=settings.app_name, version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)
initialize_paper_store()

class PaperOpenRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=30)
    side: Literal["LONG", "SHORT"]
    quantity: float = Field(gt=0, le=1_000_000_000)
    entry_price: float = Field(gt=0, le=1_000_000_000_000)

class PaperCloseRequest(BaseModel):
    exit_price: float = Field(gt=0, le=1_000_000_000_000)

class TelegramSettingsRequest(BaseModel):
    bot_token: str = Field(min_length=20, max_length=256)
    chat_id: str = Field(min_length=2, max_length=128)
    enabled: bool = True
    min_score: int = Field(default=72, ge=60, le=95)

def _okx_inst_id(symbol: str) -> str:
    symbol = symbol.upper().strip()
    if "-" in symbol:
        return symbol
    if symbol.endswith("USDT"):
        return symbol[:-4] + "-USDT"
    return symbol

def _clean_symbol(value: str) -> str:
    symbol = value.upper().strip()
    if not re.fullmatch(r"[A-Z0-9]{2,26}(?:-USDT)?", symbol):
        raise HTTPException(status_code=422, detail="Invalid trading symbol")
    return symbol

@app.get("/")
async def root():
    frontend_index = Path(__file__).resolve().parents[1] / "frontend_dist" / "index.html"
    if frontend_index.exists():
        return FileResponse(frontend_index)
    return {"name": settings.app_name, "version": "0.3.0", "mode": "paper", "live_trading_enabled": False}

@app.get("/api/health")
async def health():
    return {"status": "ok", "mode": "paper", "live_trading_enabled": False, "version": "0.3.0"}


@app.on_event("startup")
async def start_public_liquidation_stream():
    await collector.start()
    supervisor.register("pre_breakout", "Spot Opportunity Scanner (bounded scheduled batch)", 180, lambda: opportunities(max_symbols=30))
    supervisor.register("futures-radar", "USDT Linear Futures Radar", 240, futures_opportunities)

    async def derivatives_context():
        bybit_rows, binance_rows = await asyncio.gather(
            bybit_linear_tickers(), binance_futures_tickers(), return_exceptions=True
        )
        ranked = []
        if not isinstance(bybit_rows, Exception):
            ranked.extend(("Bybit Linear", row) for row in bybit_rows if str(row.get("symbol", "")).endswith("USDT"))
        if not isinstance(binance_rows, Exception):
            ranked.extend(("Binance USD-M", row) for row in binance_rows if str(row.get("symbol", "")).endswith("USDT"))
        ranked.sort(key=lambda item: float(item[1].get("turnover24h") or item[1].get("quoteVolume") or 0), reverse=True)
        ranked = ranked[:10]

        async def inspect(source, row):
            symbol = str(row["symbol"])
            if source == "Bybit Linear":
                oi, funding = await asyncio.gather(
                    bybit_open_interest(symbol), bybit_funding_history(symbol),
                    return_exceptions=True
                )
            else:
                oi, funding = await asyncio.gather(
                    binance_futures_open_interest(symbol), binance_futures_funding_rate(symbol),
                    return_exceptions=True
                )
            return {
                "symbol": symbol, "provider": source,
                "open_interest": oi if not isinstance(oi, Exception) else None,
                "funding": funding if not isinstance(funding, Exception) else None,
                "errors": [str(x) for x in (oi, funding) if isinstance(x, Exception)],
            }

        results = await asyncio.gather(*(inspect(source, row) for source, row in ranked))
        successful = sum(bool(x["open_interest"] or x["funding"]) for x in results)
        provider_errors = []
        if isinstance(bybit_rows, Exception):
            provider_errors.append({"provider": "Bybit Linear", "error": str(bybit_rows)})
        if isinstance(binance_rows, Exception):
            provider_errors.append({"provider": "Binance USD-M", "error": str(binance_rows)})
        if ranked and successful == 0:
            raise RuntimeError("Both Binance USD-M and Bybit Linear returned no usable OI or funding data")
        if not ranked:
            raise RuntimeError("Both Binance USD-M and Bybit Linear futures ticker sources failed or returned no symbols")
        return {"provider": "Binance USD-M / Bybit Linear", "symbols_checked": len(results),
                "successful_symbols": successful, "provider_errors": provider_errors,
                "results": results, "mode": "paper", "live_trading_enabled": False}

    supervisor.register("derivatives", "Open Interest & Funding Context", 300, derivatives_context)

    # Register every analysis tool as an on-demand runtime engine as well as
    # keeping the three bounded background schedules above. Manual engines are
    # visible and runnable from the control center but do not all hammer APIs
    # simultaneously during application startup.
    for tool in PRO_TOOL_CATALOG:
        tool_id = tool["tool_id"]
        # Skip IDs already registered by another startup hook.
        registered = getattr(supervisor, "_runners", None)
        if registered is None:
            registered = getattr(supervisor, "engines", {})
        if tool_id in registered:
            continue
        if tool_id == "futures-radar":
            continue  # already registered above as a scheduled runner
        if tool_id == "pre_breakout":
            continue  # already registered above as a scheduled runner
        if tool_id in {"derivatives", "liquidations"}:
            continue  # dedicated runners with provider-specific readiness checks are registered below
        async def run_catalog_tool(tool_id=tool_id):
            # Every analysis engine must consume BOTH primary exchanges. A healthy
            # fallback is not sufficient: the engine remains degraded if either
            # provider fails, so the UI cannot misreport a single-source run.
            async def run_provider(provider):
                try:
                    result = await run_pro_tool(tool_id, "BTCUSDT", provider)
                    if not isinstance(result, dict):
                        raise RuntimeError("Engine returned no structured result")
                    if result.get("ready") is False:
                        raise RuntimeError(str(result.get("reason") or "Insufficient market data"))
                    reported_errors = result.get("provider_errors") or []
                    relevant_errors = [
                        item for item in reported_errors
                        if isinstance(item, dict)
                        and provider.lower() in str(item.get("provider") or item.get("source") or "").lower()
                    ]
                    if relevant_errors:
                        details = "; ".join(str(item.get("error") or item) for item in relevant_errors[:3])
                        raise RuntimeError(f"{provider} market data reported errors: {details}")
                    return {"status": "OK", "result": result}
                except Exception as exc:
                    return {"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}

            bybit_result, binance_result = await asyncio.gather(
                run_provider("Bybit"), run_provider("Binance")
            )
            providers = {"Bybit": bybit_result, "Binance": binance_result}
            failures = [name for name, value in providers.items() if value["status"] != "OK"]
            if failures:
                details = "; ".join(
                    f"{name}: {providers[name].get('error', 'not ready')}" for name in failures
                )
                return {
                    "ready": False, "reason": f"Both exchanges are required; failed: {details}",
                    "engine_id": tool_id, "providers": providers,
                    "mode": "paper", "live_trading_enabled": False,
                }
            return {
                "ready": True, "engine_id": tool_id, "providers": providers,
                "provider_count": 2, "mode": "paper", "live_trading_enabled": False,
            }
        supervisor.register(tool_id, tool["name"], 300, run_catalog_tool, scheduled=False)

    async def run_liquidations_engine():
        result = collector.snapshot("BTCUSDT", 100)
        if result.get("status") != "ACTIVE":
            raise RuntimeError(result.get("last_error") or "Liquidation WebSocket is not connected and subscribed")
        return {"count": result.get("event_count_buffered", 0), "last_message_at": result.get("last_message_at"),
                "symbols": result.get("symbols", []), "status": result.get("status")}

    async def run_market_bybit():
        rows = await bybit_tickers()
        return {"count": len(rows), "provider": "Bybit Spot"}

    async def run_market_binance():
        rows = await binance_spot_tickers()
        return {"count": len(rows), "provider": "Binance Spot"}

    async def run_market_okx():
        rows = await okx_tickers()
        return {"count": len(rows), "provider": "OKX Spot"}

    supervisor.register("liquidations", "رادار التصفية", 300, run_liquidations_engine, scheduled=False)
    supervisor.register("market_bybit", "Bybit Spot Market Data", 300, run_market_bybit, scheduled=False)
    supervisor.register("market_binance", "Binance Spot Market Data", 300, run_market_binance, scheduled=False)
    supervisor.register("market_okx", "OKX Spot Market Data", 300, run_market_okx, scheduled=False)

    async def run_candles_orderbook():
        try:
            candles, book = await asyncio.gather(bybit_klines("BTCUSDT", "5", 80), bybit_orderbook("BTCUSDT"))
            source = "Bybit"
        except Exception:
            candles, book = await asyncio.gather(binance_spot_klines("BTCUSDT", "5m", 80), binance_spot_orderbook("BTCUSDT"))
            source = "Binance"
        return {"symbol": "BTCUSDT", "provider": source, "candles_count": len(candles), "bid_levels": len(book.get("b", [])), "ask_levels": len(book.get("a", []))}

    async def run_paper_risk():
        return {"summary": paper_summary(), "mode": "paper", "live_trading_enabled": False}

    supervisor.register("candles_orderbook", "Candles & Order Book", 300, run_candles_orderbook, scheduled=False)
    supervisor.register("paper_risk", "Paper Risk Simulator", 300, run_paper_risk, scheduled=False)
    await supervisor.start()

@app.on_event("shutdown")
async def stop_public_liquidation_stream():
    await supervisor.stop()
    await collector.stop()

@app.get("/api/engines/runtime")
async def engine_runtime_status():
    return supervisor.snapshot()

@app.post("/api/engines/runtime/{engine_id}/run")
async def run_engine_now(engine_id: str):
    try:
        return await supervisor.run_once(engine_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Engine runner not registered")

@app.post("/api/engines/runtime/run-all-analysis")
async def run_all_analysis_engines():
    """Run every catalog analysis engine against BOTH Binance and Bybit, with bounded concurrency."""
    semaphore = asyncio.Semaphore(2)

    async def run_one(tool):
        engine_id = tool["tool_id"]
        async with semaphore:
            try:
                return await supervisor.run_once(engine_id)
            except Exception as exc:
                return {
                    "engine_id": engine_id, "name": tool["name"], "status": "DEGRADED",
                    "last_error": f"{type(exc).__name__}: {exc}",
                }

    results = await asyncio.gather(*(run_one(tool) for tool in PRO_TOOL_CATALOG))
    active = sum(item.get("status") == "ACTIVE" for item in results)
    return {
        "mode": "paper", "live_trading_enabled": False,
        "catalog_count": len(PRO_TOOL_CATALOG), "tested_count": len(results),
        "active_count": active, "degraded_count": len(results) - active,
        "provider_requirement": ["Binance", "Bybit"],
        "results": results,
        "note": "هذه هي محركات كتالوج التحليل المعرفة في المستودع؛ لا تمثل تلقائياً قائمة 156 محركاً غير موجودة في الكتالوج.",
    }


@app.get("/api/engines/156/catalog")
async def analysis_156_catalog():
    return {
        "count": len(ENGINE_156_CATALOG),
        "engines": [
            {"engine_id": x.engine_id, "name": x.name, "family": x.family,
             "window": x.window, "required": x.required}
            for x in ENGINE_156_CATALOG
        ],
        "providers": ["Binance", "Bybit"],
        "mode": "paper", "live_trading_enabled": False,
    }


@app.get("/api/engines/156/run")
async def run_analysis_156(
    symbol: str = Query(default="BTCUSDT", min_length=3, max_length=30),
    market: Literal["spot", "futures"] = "spot",
):
    """Execute the 156 configured calculations from paired Binance + Bybit public market data."""
    symbol = _clean_symbol(symbol).replace("-USDT", "USDT")
    if market == "spot":
        requests = await asyncio.gather(
            bybit_klines(symbol, interval="5", limit=200, category="spot"),
            binance_spot_klines(symbol, "5m", 200),
            bybit_orderbook(symbol, category="spot"),
            binance_spot_orderbook(symbol),
            return_exceptions=True,
        )
    else:
        requests = await asyncio.gather(
            bybit_klines(symbol, interval="5", limit=200, category="linear"),
            binance_futures_klines(symbol, "5m", 200),
            bybit_orderbook(symbol, category="linear"),
            binance_futures_orderbook(symbol),
            return_exceptions=True,
        )
    names = ("bybit_candles", "binance_candles", "bybit_book", "binance_book")
    raw = dict(zip(names, requests))
    errors = {
        name: f"{type(value).__name__}: {value}"
        for name, value in raw.items() if isinstance(value, Exception)
    }
    data = {}
    for provider, key in (("Bybit", "bybit_candles"), ("Binance", "binance_candles")):
        value = raw[key]
        if not isinstance(value, Exception):
            snap = technical_snapshot(value, provider.lower())
            if snap.get("ready"):
                data["bybit" if provider == "Bybit" else "binance"] = snap
            else:
                errors[key] = snap.get("reason", "Insufficient candles")
    for provider, key in (("Bybit", "bybit_book"), ("Binance", "binance_book")):
        value = raw[key]
        if not isinstance(value, Exception) and value:
            data["bybit_book" if provider == "Bybit" else "binance_book"] = value

    if market == "futures":
        oi_bybit, funding_bybit, oi_binance, funding_binance = await asyncio.gather(
            bybit_open_interest(symbol), bybit_funding_history(symbol),
            binance_futures_open_interest(symbol), binance_futures_funding_rate(symbol, 5),
            return_exceptions=True,
        )
        def first_numeric(value, keys):
            candidates = value if isinstance(value, list) else [value]
            for item in candidates:
                if isinstance(item, dict):
                    for key in keys:
                        try:
                            number = float(item.get(key))
                            if number == number:
                                return number
                        except (TypeError, ValueError):
                            pass
            return None
        data["bybit_oi_level"] = first_numeric(oi_bybit, ("openInterest", "open_interest"))
        data["binance_oi_level"] = first_numeric(oi_binance, ("openInterest",))
        data["bybit_funding"] = first_numeric(funding_bybit, ("fundingRate",))
        data["binance_funding"] = first_numeric(funding_binance, ("fundingRate",))
        for name, value in (("bybit_oi", oi_bybit), ("bybit_funding", funding_bybit),
                            ("binance_oi", oi_binance), ("binance_funding", funding_binance)):
            if isinstance(value, Exception):
                errors[name] = f"{type(value).__name__}: {value}"

    if len(data.get("bybit", {}).get("candles", [])) < 30:
        errors.setdefault("bybit_candles", "Bybit candles are unavailable or insufficient")
    if len(data.get("binance", {}).get("candles", [])) < 30:
        errors.setdefault("binance_candles", "Binance candles are unavailable or insufficient")
    if errors:
        # Preserve provider failures in the response; the engine runner will mark
        # only computations whose required paired inputs are missing as DEGRADED.
        data.setdefault("bybit", {"candles": []})
        data.setdefault("binance", {"candles": []})
    result = run_156_engines(data)
    result.update({
        "symbol": symbol, "market": market,
        "provider_errors": errors,
        "data_source_policy": "Each ACTIVE result requires paired Binance and Bybit inputs.",
        "note": "Scores are analytical heuristics, not guaranteed predictions. No orders are sent.",
    })
    return result


@app.get("/api/liquidations")
async def liquidation_events(
    symbol: str | None = Query(default=None, min_length=3, max_length=30),
    limit: int = Query(default=100, ge=1, le=500),
):
    clean = _clean_symbol(symbol) if symbol else None
    return collector.snapshot(clean, limit)

@app.get("/api/telegram/settings")
async def telegram_settings():
    return get_settings()

@app.put("/api/telegram/settings")
async def telegram_save(request: TelegramSettingsRequest):
    try:
        return save_settings(request.bot_token, request.chat_id, request.enabled, request.min_score)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

@app.post("/api/telegram/test")
async def telegram_test():
    try:
        return await test_telegram()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@app.get("/api/engines")
async def engines(force: bool = Query(default=False)):
    """Return live source probes; force=true bypasses the short readiness cache."""
    return await engine_registry(force=force)

@app.get("/api/pro-tools")
async def pro_tools_catalog():
    return {
        "count": len(PRO_TOOL_CATALOG),
        "tools": PRO_TOOL_CATALOG,
        "mode": "paper",
        "live_trading_enabled": False,
        "note": "جاهزية الكود لا تعني نجاح مصدر البيانات؛ نفّذ الأداة للتحقق من اتصالها الفعلي.",
    }

async def _enrich(item, provider):
    try:
        if provider == "Bybit":
            candles, book = await asyncio.gather(
                bybit_klines(item.symbol.replace("-", "")),
                bybit_orderbook(item.symbol.replace("-", "")),
            )
            return enrich_opportunity(item, candles, book, "bybit")
        if provider == "Binance":
            candles, book = await asyncio.gather(binance_spot_klines(item.symbol, "5m", 100), binance_spot_orderbook(item.symbol))
            return enrich_opportunity(item, candles, book, "binance")
        inst_id = _okx_inst_id(item.symbol)
        candles, book = await asyncio.gather(okx_candles(inst_id), okx_orderbook(inst_id))
        return enrich_opportunity(item, candles, book, "okx")
    except Exception as exc:
        item.risk_note = f"تعذر استكمال تحليل الشموع/الدفتر: {type(exc).__name__}: {exc}"
        item.phase = "DATA_INCOMPLETE"
        item.score = min(item.score, 20)
        return item

@app.get("/api/futures/opportunities")
async def futures_opportunities():
    """Scan Binance and Bybit USDT perpetuals; never sends orders."""
    errors = []
    candidates_by_symbol = {}
    try:
        rows = await bybit_linear_tickers()
        for item in scan_bybit(rows):
            candidates_by_symbol[item.symbol] = item
    except Exception as exc:
        errors.append({"provider": "Bybit Linear", "error": f"{type(exc).__name__}: {exc}"})
    try:
        rows = await binance_futures_tickers()
        for item in scan_bybit(rows):
            item.provider = "Binance"
            candidates_by_symbol.setdefault(item.symbol, item)
    except Exception as exc:
        errors.append({"provider": "Binance USD-M Futures", "error": f"{type(exc).__name__}: {exc}"})
    candidates = sorted(candidates_by_symbol.values(), key=lambda x: x.score, reverse=True)[:30]
    semaphore = asyncio.Semaphore(5)

    async def enrich_contract(item):
        async with semaphore:
            try:
                symbol = item.symbol.replace("-", "")
                if item.provider == "Binance":
                    candles, book = await asyncio.gather(
                        binance_futures_klines(symbol, "5m", 100),
                        binance_futures_orderbook(symbol),
                    )
                    enriched = enrich_opportunity(item, candles, book, "binance")
                else:
                    candles, book = await asyncio.gather(
                        bybit_klines(symbol, interval="5", limit=100, category="linear"),
                        bybit_orderbook(symbol, category="linear"),
                    )
                    enriched = enrich_opportunity(item, candles, book, "bybit")
                enriched.risk_note = f"عقد دائم USDT — {enriched.risk_note}"
                return enriched
            except Exception as exc:
                item.phase = "DATA_INCOMPLETE"
                item.score = min(item.score, 20)
                item.risk_note = f"تعذر تحليل بيانات العقد: {type(exc).__name__}: {exc}"
                return item

    results = await asyncio.gather(*(enrich_contract(x) for x in candidates))
    results.sort(key=lambda x: x.score, reverse=True)
    return {"mode": "paper", "market": "linear", "count": len(results),
            "universe_count": len(candidates), "opportunities": [x.model_dump() for x in results],
            "provider_errors": errors, "live_trading_enabled": False,
            "analysis_note": "عقود USDT الدائمة من Binance USD-M وBybit Linear؛ بيانات التحليل لا تنفذ أوامر."}


@app.get("/api/opportunities")
async def opportunities(max_symbols: int | None = Query(default=None, ge=1, le=200, include_in_schema=False)):
    results, errors = [], []
    try:
        results.extend(scan_bybit(await bybit_tickers()))
    except Exception as exc:
        errors.append({"provider": "Bybit", "error": f"{type(exc).__name__}: {exc}"})
    try:
        binance_rows = await binance_spot_tickers()
        binance_results = scan_bybit(binance_rows)
        for item in binance_results:
            item.provider = "Binance"
        results.extend(binance_results)
    except Exception as exc:
        errors.append({"provider": "Binance", "error": f"{type(exc).__name__}: {exc}"})
    best = {}
    for item in results:
        key = item.symbol.replace("-", "")
        if key not in best or item.score > best[key].score:
            best[key] = item
    candidates = sorted(best.values(), key=lambda x: x.score, reverse=True)
    # Keep the full discovered USDT universe visible immediately. Deep candle/book
    # enrichment is deliberately bounded so a large market scan cannot time out and
    # leave the dashboard empty. Scheduled jobs may request a smaller explicit cap.
    if max_symbols is not None:
        candidates = candidates[:max_symbols]
    enrichment_limit = max_symbols if max_symbols is not None else 120
    deep_candidates = candidates[:enrichment_limit]
    preliminary = candidates[enrichment_limit:]
    semaphore = asyncio.Semaphore(8)
    async def guarded(item):
        async with semaphore:
            return await _enrich(item, item.provider)
    enriched = []
    batch_size = 40
    for offset in range(0, len(deep_candidates), batch_size):
        batch = deep_candidates[offset:offset + batch_size]
        enriched.extend(await asyncio.gather(*(guarded(x) for x in batch)))
    for item in preliminary:
        item.phase = "PRELIMINARY_ONLY"
        item.risk_note = "فرز أولي من أسعار وحجم السوق؛ لم يُستكمل تحليل الشموع ودفتر الأوامر بعد."
        item.metrics = {"deep_analysis": False}
    ordered = sorted([*enriched, *preliminary], key=lambda x: x.score, reverse=True)
    telegram = await notify_qualified(ordered)
    return {
        "mode": "paper", "live_trading_enabled": False,
        "count": len(ordered), "universe_count": len(candidates), "analyzed_count": len(enriched),
        "opportunities": ordered, "telegram": telegram,
        "provider_errors": errors,
        "analysis_note": "مسح أزواج USDT الفورية من Binance وBybit كمصدرين أساسيين؛ تحليل الشموع ودفتر الأوامر على دفعات متوازية محدودة.",
    }

async def _market_rows():
    """Primary crypto universe: Binance and Bybit only; OKX is not a dependency."""
    rows, errors = [], []
    bybit, binance = await asyncio.gather(
        bybit_tickers(), binance_spot_tickers(), return_exceptions=True
    )
    for source, result in (("Bybit", bybit), ("Binance", binance)):
        if isinstance(result, Exception):
            errors.append({"provider": source, "error": f"{type(result).__name__}: {result}"})
        else:
            rows.extend((x, source) for x in result)
    return rows, errors

async def _chart_snapshot(symbol: str, provider: str, interval: str = "5", limit: int = 120):
    if provider == "Bybit":
        rows = await bybit_klines(symbol.replace("-", ""), interval=interval, limit=limit)
        snapshot = technical_snapshot(rows, "bybit")
    elif provider == "Binance":
        bars = {"1": "1m", "5": "5m", "15": "15m", "30": "30m", "60": "1h", "240": "4h", "D": "1d"}
        rows = await binance_spot_klines(symbol, bars.get(interval, interval + "m"), limit)
        snapshot = technical_snapshot(rows, "binance")
    else:
        bars = {"1": "1m", "5": "5m", "15": "15m", "30": "30m", "60": "1H", "240": "4H", "D": "1D"}
        rows = await okx_candles(_okx_inst_id(symbol), bar=bars.get(interval, interval + "m"), limit=limit)
        snapshot = technical_snapshot(rows, "okx")
    snapshot["symbol"] = symbol
    snapshot["timeframe"] = interval
    return snapshot

@app.get("/api/independent-engines")
async def independent_engines_catalog():
    """List the 35 distinct OHLCV engines; catalog presence is not a live health claim."""
    return {
        "count": len(ENGINE_CATALOG), "engines": ENGINE_CATALOG,
        "mode": "paper", "live_trading_enabled": False,
        "note": "Funding and open-interest engines explicitly report DATA_REQUIRED until those feeds are supplied.",
    }


@app.get("/api/independent-engines/run")
async def run_independent_engine_set(
    symbol: str = Query(default="BTCUSDT", min_length=3, max_length=30),
    provider: Literal["Bybit", "Binance", "OKX"] = "Bybit",
    timeframe: Literal["1", "5", "15", "30", "60", "240", "D"] = "5",
    engine_id: str | None = Query(default=None),
):
    """Execute distinct algorithms against a bounded live OHLCV snapshot."""
    symbol = _clean_symbol(symbol)
    valid_ids = {item["engine_id"] for item in ENGINE_CATALOG}
    if engine_id and engine_id not in valid_ids:
        raise HTTPException(status_code=404, detail="Independent engine not found")
    snapshot = await _chart_snapshot(symbol, provider, timeframe, 120)
    if not snapshot.get("ready"):
        return {
            "ready": False, "symbol": symbol, "provider": provider,
            "timeframe": timeframe, "reason": snapshot.get("reason", "Insufficient market data"),
            "mode": "paper", "live_trading_enabled": False,
        }
    try:
        results = run_independent_engines(snapshot.get("candles", []), engine_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Independent engine not found")
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid candle payload: {exc}")
    ready_count = sum(item["status"] != "NOT_READY" for item in results)
    return {
        "ready": True, "symbol": symbol, "provider": provider, "timeframe": timeframe,
        "candle_count": len(snapshot.get("candles", [])),
        "engine_count": len(results), "ready_count": ready_count,
        "results": results, "mode": "paper", "live_trading_enabled": False,
        "limitations": [
            "OHLCV proxies do not reveal true aggressor order flow or resting liquidity.",
            "Funding and open-interest engines remain DATA_REQUIRED without dedicated derivatives feeds.",
            "Signals are analytical observations, not trade instructions.",
        ],
    }


@app.get("/api/pro-tools/{tool_id}")
async def run_pro_tool(
    tool_id: str,
    symbol: str = Query(default="BTCUSDT", min_length=3, max_length=30),
    provider: Literal["Bybit", "Binance", "OKX"] = "Bybit",
):
    valid_ids = {x["tool_id"] for x in PRO_TOOL_CATALOG}
    if tool_id not in valid_ids:
        raise HTTPException(status_code=404, detail="Professional tool not found")
    symbol = _clean_symbol(symbol)

    # Image-requested controls reuse verified exchange-backed calculations.
    aliases = {
        "professional-filter": "vip-filter",
        "orderbook-radar": "smart-money",
        "instant-analyzer": "smart-chart",
        "zone-strength": "smart-chart",
        "lagging-explosive": "volume-scanner",
        "trade-builder": "trade-signals",
        "support-resistance": "smart-chart",
        "quick-momentum": "alpha-momentum",
    }
    if tool_id in aliases:
        result = await run_pro_tool(aliases[tool_id], symbol, provider)
        if isinstance(result, dict):
            result["tool_id"] = tool_id
            result["requested_tool"] = tool_id
        return result

    if tool_id in {"japanese-candles", "ascending-channel", "confirmed-breakout"}:
        interval = "5"
        snap = await _chart_snapshot(symbol, provider, interval, 120)
        if not snap.get("ready"):
            return {"tool_id": tool_id, "symbol": symbol, **snap}
        candles = snap["candles"]
        if tool_id == "japanese-candles":
            last = candles[-1]
            prev = candles[-2]
            body = abs(last["close"] - last["open"])
            span = max(last["high"] - last["low"], 1e-12)
            lower_wick = min(last["open"], last["close"]) - last["low"]
            upper_wick = last["high"] - max(last["open"], last["close"])
            patterns = []
            if prev["close"] < prev["open"] and last["close"] > last["open"] and last["open"] <= prev["close"] and last["close"] >= prev["open"]:
                patterns.append({"name": "BULLISH_ENGULFING", "bias": "BULLISH"})
            if prev["close"] > prev["open"] and last["close"] < last["open"] and last["open"] >= prev["close"] and last["close"] <= prev["open"]:
                patterns.append({"name": "BEARISH_ENGULFING", "bias": "BEARISH"})
            if lower_wick >= body * 2 and upper_wick <= max(body, span * 0.08):
                patterns.append({"name": "HAMMER", "bias": "POTENTIAL_BULLISH"})
            if upper_wick >= body * 2 and lower_wick <= max(body, span * 0.08):
                patterns.append({"name": "SHOOTING_STAR", "bias": "POTENTIAL_BEARISH"})
            if not patterns:
                patterns.append({"name": "NO_CONFIRMED_BASIC_PATTERN", "bias": "NEUTRAL"})
            return {"tool_id": tool_id, "symbol": symbol, "provider": provider, "timeframe": "5m",
                    "patterns": patterns, "last_candle": last,
                    "warning": "نماذج الشموع احتمالية وتحتاج سياق الاتجاه والحجم؛ ليست توصية مستقلة."}
        if tool_id == "confirmed-breakout":
            resistance = snap["levels"]["resistance"]
            close = snap["last_price"]
            rvol = snap["indicators"].get("relative_volume") or 0
            confirmed = close > resistance and rvol >= 1.5
            return {"tool_id": tool_id, "symbol": symbol, "provider": provider,
                    "last_price": close, "resistance": resistance, "relative_volume": rvol,
                    "status": "CONFIRMED_CLOSE_AND_VOLUME" if confirmed else "NOT_CONFIRMED",
                    "conditions": {"close_above_resistance": close > resistance, "relative_volume_at_least_1_5": rvol >= 1.5},
                    "warning": "تأكيد مبني على آخر شمعة متاحة والحجم النسبي؛ تحقّق من إغلاق الشمعة ومخاطر الاختراق الكاذب."}
        # Regression slopes for recent highs/lows; report channel only when both bounds rise.
        recent = candles[-30:]
        def slope(values):
            n = len(values)
            xm = (n - 1) / 2
            ym = sum(values) / n
            den = sum((i - xm) ** 2 for i in range(n))
            return sum((i - xm) * (v - ym) for i, v in enumerate(values)) / den if den else 0.0
        high_slope = slope([x["high"] for x in recent])
        low_slope = slope([x["low"] for x in recent])
        avg_price = sum(x["close"] for x in recent) / len(recent)
        rising = high_slope > 0 and low_slope > 0
        parallel = abs(high_slope - low_slope) / max(abs(high_slope), abs(low_slope), 1e-12) <= 0.6
        return {"tool_id": tool_id, "symbol": symbol, "provider": provider,
                "status": "RISING_CHANNEL_CANDIDATE" if rising and parallel else "NO_CLEAR_RISING_CHANNEL",
                "upper_slope_per_candle": high_slope, "lower_slope_per_candle": low_slope,
                "slope_pct_of_price": round((high_slope + low_slope) / 2 / avg_price * 100, 5),
                "candles_used": len(recent),
                "warning": "تقريب خطي لآخر 30 شمعة، وليس كشفاً هندسياً كاملاً للقناة."}

    if tool_id == "futures-radar":
        return await futures_opportunities()

    if tool_id in {"vip-filter", "strategy-basket", "trade-signals"}:
        result = await opportunities()
        opportunities_list = [x.model_dump() for x in result["opportunities"]]
        if tool_id == "vip-filter":
            return {"tool_id": tool_id, "count": len(opportunities_list), "results": opportunities_list,
                    "provider_errors": result["provider_errors"], "mode": "paper"}
        if tool_id == "strategy-basket":
            ranked = [x for x in opportunities_list if x["score"] >= 45][:8]
            score_total = sum(max(x["score"], 0) for x in ranked)
            basket = [
                {**x, "initial_weight_pct": round((max(x["score"], 0) / score_total * 100), 2) if score_total else 0}
                for x in ranked
            ]
            return {"tool_id": tool_id, "count": len(basket), "basket": basket,
                    "weight_note": "الأوزان أولية حسب الدرجة فقط؛ لم يجر حساب الارتباط بين الأصول.",
                    "mode": "paper"}
        candidates = [x for x in opportunities_list if x["score"] >= 45][:8]
        async def signal_for(item):
            try:
                snap = await _chart_snapshot(item["symbol"], item["provider"], "5", 100)
                signal = build_trade_signal(snap, item["symbol"])
                signal["scanner_score"] = item["score"]
                signal["classification"] = item["classification"]
                return signal
            except Exception as exc:
                return {"symbol": item["symbol"], "status": "DATA_ERROR", "reason": str(exc)}
        signals = await asyncio.gather(*(signal_for(x) for x in candidates))
        return {"tool_id": tool_id, "count": len(signals), "signals": signals,
                "mode": "paper", "live_trading_enabled": False}

    if tool_id in {"coin-directory", "volume-scanner", "market-report"}:
        rows, errors = await _market_rows()
        if not rows:
            return {"tool_id": tool_id, "count": 0, "results": [], "provider_errors": errors}
        from .pro_tools import _ticker_view
        tickers = [view for row, source in rows if (view := _ticker_view(row, source))]
        if tool_id == "coin-directory":
            unique = {}
            for item in tickers:
                key = item["symbol"].replace("-", "")
                if key not in unique or item["provider"] == "Bybit":
                    unique[key] = item
            results = sorted(unique.values(), key=lambda x: x["turnover_24h"], reverse=True)
            return {"tool_id": tool_id, "count": len(results), "results": results[:500], "provider_errors": errors}
        if tool_id == "volume-scanner":
            results = sorted(tickers, key=lambda x: x["turnover_24h"], reverse=True)[:100]
            return {"tool_id": tool_id, "count": len(results), "results": results, "provider_errors": errors}
        by_provider = {
            source: market_overview([row for row, name in rows if name == source], source)
            for source in ("Bybit", "Binance", "OKX")
            if any(name == source for _, name in rows)
        }
        return {"tool_id": tool_id, "providers": by_provider, "provider_errors": errors}

    if tool_id in {"smart-chart", "smart-chart-alpha", "smart-chart-mtf", "mean-reversion", "alpha-momentum", "spot-momentum", "smart-money"}:
        if tool_id == "smart-chart-mtf":
            timeframes = [("5m", "5"), ("15m", "15"), ("1h", "60"), ("4h", "240")]
            async def one(label, interval):
                return label, await _chart_snapshot(symbol, provider, interval, 120)
            values = await asyncio.gather(*(one(label, interval) for label, interval in timeframes), return_exceptions=True)
            frames, timeframe_errors = {}, {}
            for label, value in zip((x[0] for x in timeframes), values):
                if isinstance(value, Exception):
                    timeframe_errors[label] = f"{type(value).__name__}: {value}"
                    continue
                frames[value[0]] = value[1]
            if not frames:
                raise HTTPException(status_code=502, detail={"message": "تعذر جلب أطر الشموع من المزود", "timeframe_errors": timeframe_errors})
            trends = {tf: ("BULLISH" if snap.get("indicators", {}).get("ema20") and snap["last_price"] > snap["indicators"]["ema20"]
                          else "BEARISH" if snap.get("indicators", {}).get("ema20") else "UNKNOWN")
                      for tf, snap in frames.items()}
            complete = len(frames) == len(timeframes)
            return {"tool_id": tool_id, "symbol": symbol, "timeframes": frames,
                    "trend_alignment": trends, "complete": complete,
                    "missing_timeframes": timeframe_errors,
                    "warning": None if complete else "تحليل جزئي: بعض الأطر الزمنية لم تصل؛ لا تعتبر المحاذاة مكتملة."}
        interval = "1" if tool_id in {"alpha-momentum", "spot-momentum"} else "5"
        snap = await _chart_snapshot(symbol, provider, interval, 120)
        if not snap.get("ready"):
            return {"tool_id": tool_id, "symbol": symbol, **snap}
        if tool_id == "smart-chart":
            return {"tool_id": tool_id, **snap}
        if tool_id == "smart-chart-alpha":
            atr_pct = snap["indicators"].get("atr_pct") or 0
            rvol = snap["indicators"].get("relative_volume") or 0
            flags = []
            if atr_pct >= 3:
                flags.append("HIGH_VOLATILITY")
            if rvol >= 2:
                flags.append("UNUSUAL_VOLUME")
            if not flags:
                flags.append("NO_ALPHA_RISK_TRIGGER")
            return {"tool_id": tool_id, **snap, "risk_flags": flags,
                    "risk_level": "HIGH" if atr_pct >= 3 or rvol >= 2 else "NORMAL"}
        if tool_id == "mean-reversion":
            return {"tool_id": tool_id, **mean_reversion_analysis(snap)}
        if tool_id in {"alpha-momentum", "spot-momentum"}:
            return {"tool_id": tool_id, "symbol": symbol, "timeframe": interval,
                    **momentum_snapshot(snap)}
        if provider == "Bybit":
            book = await bybit_orderbook(symbol.replace("-", ""))
        elif provider == "Binance":
            book = await binance_spot_orderbook(symbol)
        else:
            book = await okx_orderbook(_okx_inst_id(symbol))
        return {"tool_id": tool_id, "symbol": symbol, **smart_money_snapshot(book, provider)}

    raise HTTPException(status_code=501, detail="Tool implementation is not available")

@app.get("/api/derivatives/{symbol}")
async def derivatives_snapshot(symbol: str):
    symbol = _clean_symbol(symbol)
    inst_id = _okx_inst_id(symbol)
    clean_bybit = symbol.replace("-", "")
    tasks = await asyncio.gather(
        bybit_linear_tickers(), bybit_open_interest(clean_bybit), bybit_funding_history(clean_bybit),
        binance_futures_tickers(), binance_futures_open_interest(clean_bybit), binance_futures_funding_rate(clean_bybit),
        okx_swap_tickers(), okx_open_interest(inst_id), okx_funding_rate(inst_id),
        return_exceptions=True,
    )
    names = ("bybit_tickers", "bybit_open_interest", "bybit_funding",
             "binance_tickers", "binance_open_interest", "binance_funding",
             "okx_tickers", "okx_open_interest", "okx_funding")
    data, errors = {}, []
    for name, value in zip(names, tasks):
        if isinstance(value, Exception):
            errors.append({"source": name, "error": str(value)})
        else:
            data[name] = value
    bybit_ticker = next((x for x in data.get("bybit_tickers", []) if x.get("symbol") == clean_bybit), None)
    binance_ticker = next((x for x in data.get("binance_tickers", []) if x.get("symbol") == clean_bybit), None)
    okx_ticker = next((x for x in data.get("okx_tickers", []) if x.get("instId") == inst_id), None)
    return {
        "symbol": symbol, "mode": "paper", "live_trading_enabled": False,
        "providers": {
            "Bybit": {
                "ticker": bybit_ticker,
                "open_interest": data.get("bybit_open_interest", []),
                "funding_history": data.get("bybit_funding", []),
            },
            "Binance USD-M": {
                "ticker": binance_ticker,
                "open_interest": data.get("binance_open_interest"),
                "funding_history": data.get("binance_funding", []),
            },
            "OKX": {
                "ticker": okx_ticker,
                "open_interest": data.get("okx_open_interest"),
                "funding_rate": data.get("okx_funding"),
            },
        },
        "provider_errors": errors,
    }

@app.get("/api/paper/positions")
async def paper_positions(status: Literal["OPEN", "CLOSED"] | None = None):
    return {"mode": "paper", "live_trading_enabled": False,
            "positions": list_positions(status), "summary": paper_summary()}

@app.post("/api/paper/positions")
async def paper_open(request: PaperOpenRequest):
    try:
        position = open_position(request.symbol, request.side, request.quantity, request.entry_price)
        return {"mode": "paper", "live_trading_enabled": False, "position": position}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

@app.post("/api/paper/positions/{position_id}/close")
async def paper_close(position_id: int, request: PaperCloseRequest):
    try:
        position = close_position(position_id, request.exit_price)
        return {"mode": "paper", "live_trading_enabled": False, "position": position}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get("/api/pro-tools/{tool_id}/compare")
async def compare_pro_tool_providers(
    tool_id: str,
    symbol: str = Query(default="BTCUSDT", min_length=3, max_length=30),
):
    """Run the selected analysis independently on both primary exchanges.

    The aggregate is ACTIVE only when both Binance and Bybit return usable data.
    """
    from .provider_pair import combine_provider_results

    symbol = _clean_symbol(symbol)
    results = await asyncio.gather(
        run_pro_tool(tool_id, symbol, "Binance"),
        run_pro_tool(tool_id, symbol, "Bybit"),
        return_exceptions=True,
    )
    return combine_provider_results(
        tool_id=tool_id,
        symbol=symbol,
        provider_names=("Binance", "Bybit"),
        provider_results=results,
    )

# In production the React build is copied into /app/frontend_dist.
# API routes are registered before the static mount so /api remains authoritative.
_frontend = Path(__file__).resolve().parents[1] / "frontend_dist"
if _frontend.exists():
    app.mount("/", StaticFiles(directory=str(_frontend), html=True), name="frontend")



@app.get("/api/engines/independent/catalog")
async def independent_engine_catalog():
    return {"count": len(ENGINE_CATALOG), "engines": ENGINE_CATALOG,
            "input": "OHLCV candles", "mode": "paper", "live_trading_enabled": False}


@app.get("/api/engines/independent/run")
async def run_independent_analysis(
    symbol: str = Query(default="BTCUSDT", min_length=3, max_length=30),
    market: Literal["spot", "futures"] = "spot",
    provider: Literal["bybit", "binance"] = "bybit",
    engine_id: str | None = Query(default=None, min_length=3, max_length=64),
):
    """Run 35 distinct OHLCV calculations on a selected public exchange feed."""
    symbol = _clean_symbol(symbol).replace("-USDT", "USDT")
    try:
        if provider == "bybit":
            candles = await bybit_klines(
                symbol, interval="5", limit=200,
                category="spot" if market == "spot" else "linear",
            )
            normalized = technical_snapshot(candles, "bybit")
        else:
            candles = (await binance_spot_klines(symbol, "5m", 200)
                       if market == "spot" else
                       await binance_futures_klines(symbol, "5m", 200))
            normalized = technical_snapshot(candles, "binance")
        if not normalized.get("ready"):
            raise HTTPException(status_code=503, detail={
                "provider": provider, "ready": False,
                "reason": normalized.get("reason", "Insufficient candle data"),
                "mode": "paper", "live_trading_enabled": False,
            })
        results = run_independent_engines(normalized["candles"], engine_id=engine_id)
        return {
            "symbol": symbol, "market": market, "provider": provider,
            "provider_status": "CONNECTED", "engine_count": len(results),
            "results": results, "as_of_ms": normalized.get("as_of_ms"),
            "mode": "paper", "live_trading_enabled": False,
            "warning": "OHLCV-derived analytical indicators only. Funding/OI gates explicitly require separate derivatives feeds; no orders are sent.",
        }
    except HTTPException:
        raise
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown independent engine: {exc.args[0]}")
    except Exception as exc:
        raise HTTPException(status_code=503, detail={
            "provider": provider, "status": "DEGRADED",
            "error": f"{type(exc).__name__}: {exc}",
            "mode": "paper", "live_trading_enabled": False,
        })
