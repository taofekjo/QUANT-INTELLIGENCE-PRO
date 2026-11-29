import asyncio
from time import monotonic

from .providers import (
    bybit_tickers, okx_tickers, bybit_klines, okx_candles,
    bybit_orderbook, okx_orderbook, bybit_linear_tickers,
    bybit_open_interest, bybit_funding_history, okx_swap_tickers,
    okx_open_interest, okx_funding_rate,
)
from .pro_tools import PRO_TOOL_CATALOG
from .liquidations import collector

_CACHE = {"at": 0.0, "states": None}
_CACHE_SECONDS = 60.0

async def _probe(awaitable):
    try:
        result = await awaitable
        return {"ok": bool(result), "error": None if result else "المصدر أعاد بيانات فارغة"}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

async def engine_registry():
    now = monotonic()
    if _CACHE["states"] is not None and now - _CACHE["at"] < _CACHE_SECONDS:
        return _CACHE["states"]

    calls = {
        "bybit_spot": bybit_tickers(),
        "okx_spot": okx_tickers(),
        "bybit_5m": bybit_klines("BTCUSDT", "5", 40),
        "okx_5m": okx_candles("BTC-USDT", "5m", 40),
        "bybit_1m": bybit_klines("BTCUSDT", "1", 40),
        "bybit_15m": bybit_klines("BTCUSDT", "15", 40),
        "bybit_1h": bybit_klines("BTCUSDT", "60", 40),
        "bybit_4h": bybit_klines("BTCUSDT", "240", 40),
        "okx_1m": okx_candles("BTC-USDT", "1m", 40),
        "okx_15m": okx_candles("BTC-USDT", "15m", 40),
        "okx_1h": okx_candles("BTC-USDT", "1H", 40),
        "okx_4h": okx_candles("BTC-USDT", "4H", 40),
        "bybit_book": bybit_orderbook("BTCUSDT"),
        "okx_book": okx_orderbook("BTC-USDT"),
        "linear": bybit_linear_tickers(),
        "open_interest": bybit_open_interest("BTCUSDT"),
        "funding": bybit_funding_history("BTCUSDT"),
        "okx_swaps": okx_swap_tickers(),
        "okx_open_interest": okx_open_interest("BTC-USDT"),
        "okx_funding": okx_funding_rate("BTC-USDT"),
    }
    names = list(calls)
    results = await asyncio.gather(*(_probe(calls[name]) for name in names))
    checks = dict(zip(names, results))
    spot = checks["bybit_spot"]["ok"] or checks["okx_spot"]["ok"]
    candles = checks["bybit_5m"]["ok"] or checks["okx_5m"]["ok"]
    minute = checks["bybit_1m"]["ok"] or checks["okx_1m"]["ok"]
    depth = checks["bybit_book"]["ok"] or checks["okx_book"]["ok"]
    bybit_mtf = all(checks[f"bybit_{tf}"]["ok"] for tf in ("5m", "15m", "1h", "4h"))
    okx_mtf = all(checks[f"okx_{tf}"]["ok"] for tf in ("5m", "15m", "1h", "4h"))
    mtf = bybit_mtf or okx_mtf
    bybit_derivatives = checks["linear"]["ok"] and checks["open_interest"]["ok"] and checks["funding"]["ok"]
    okx_derivatives = checks["okx_swaps"]["ok"] and checks["okx_open_interest"]["ok"] and checks["okx_funding"]["ok"]
    derivatives = bybit_derivatives or okx_derivatives
    derivatives_provider = "Bybit Linear" if bybit_derivatives else "OKX SWAP" if okx_derivatives else "Bybit / OKX"

    def state(engine_id, name, ok, reason, provider=None, disabled=False):
        return {
            "engine_id": engine_id, "name": name,
            "status": "DISABLED" if disabled else "ACTIVE" if ok else "DEGRADED",
            "reason": reason if disabled or ok else "لم يجتز فحص المصدر: " + reason,
            "provider": provider,
        }

    states = [
        state("market_bybit", "Bybit Spot Market Data", checks["bybit_spot"]["ok"], "نجح فحص قائمة أسعار السوق", "Bybit"),
        state("market_okx", "OKX Spot Market Data", checks["okx_spot"]["ok"], "نجح فحص قائمة أسعار السوق", "OKX"),
        state("candles_orderbook", "Candles & Order Book", candles and depth, "نجح فحص الشموع ودفتر الأوامر", "Bybit / OKX"),
    ]
    catalog_by_id = {item["tool_id"]: item for item in PRO_TOOL_CATALOG}
    tool_checks = {
        "vip-filter": (spot and candles, "فلترة السوق تحتاج أسعاراً وشموعاً", "Bybit / OKX"),
        "smart-chart": (candles, "الشارت يحتاج شموعاً صالحة", "Bybit / OKX"),
        "smart-chart-alpha": (candles, "تحليل ألفا يحتاج شموعاً وحجماً", "Bybit / OKX"),
        "smart-chart-mtf": (mtf, "يلزم نجاح الأطر 5m و15m و1h و4h لدى مزود واحد", "Bybit / OKX"),
        "mean-reversion": (candles, "تحليل المتوسط يحتاج 30 شمعة على الأقل", "Bybit / OKX"),
        "coin-directory": (spot, "دليل العملات يحتاج أسعار السوق", "Bybit / OKX"),
        "alpha-momentum": (minute, "الزخم اللحظي يحتاج شموع الدقيقة", "Bybit / OKX"),
        "smart-money": (depth, "تحليل السيولة يحتاج دفتر أوامر متاحاً", "Bybit / OKX"),
        "spot-momentum": (minute and candles, "زخم السبوت يحتاج شموع الدقيقة و5 دقائق", "Bybit / OKX"),
        "volume-scanner": (spot, "ماسح الفوليوم يحتاج بيانات الحجم", "Bybit / OKX"),
        "market-report": (spot, "تقرير السوق يحتاج أسعاراً من مزود واحد على الأقل", "Bybit / OKX"),
        "strategy-basket": (spot and candles, "السلة تحتاج أسعاراً ونتائج التحليل", "Bybit / OKX"),
        "trade-signals": (spot and candles and depth, "الإشارات تحتاج أسعاراً وشموعاً ودفتر أوامر", "Bybit / OKX"),
    }
    for tool_id, (ok, reason, provider) in tool_checks.items():
        info = catalog_by_id[tool_id]
        states.append(state(tool_id, info["name"], ok, reason, provider))
    states.extend([
        state("derivatives", "Derivatives Intelligence", derivatives,
              "نجح فحص أسعار العقود والفائدة المفتوحة والتمويل", derivatives_provider),
        state("liquidations", "Liquidation Stream", collector.snapshot()["status"] == "ACTIVE",
              "اتصال Bybit WebSocket وتأكيد الاشتراك ناجح" if collector.snapshot()["status"] == "ACTIVE"
              else (collector.snapshot().get("last_error") or "لم يكتمل اتصال WebSocket أو تأكيد الاشتراك"),
              "Bybit Public WebSocket"),
        state("news", "News & Catalyst Engine", False,
              "موصل الأخبار ومفتاح مزود الأخبار غير مهيئين", "News API", True),
        state("mt5", "MetaTrader 5 Bridge", False,
              "يلزم جسر MT5 يعمل على جهاز أو VPS متصل بمحطة الوسيط", "MT5", True),
        state("paper_risk", "Paper Risk Simulator", True,
              "دفتر الصفقات التجريبية المحلي متاح؛ تخزين Render الحالي مؤقت بدون قرص دائم", "Internal"),
    ])
    _CACHE["at"] = monotonic()
    _CACHE["states"] = states
    return states
