import asyncio
from time import monotonic

from .providers import (
    bybit_tickers, okx_tickers, bybit_klines, okx_candles,
    bybit_orderbook, okx_orderbook, bybit_linear_tickers,
    bybit_open_interest, bybit_funding_history, okx_swap_tickers,
    okx_open_interest, okx_funding_rate,
)
from .binance_provider import (spot_tickers as binance_spot_tickers, spot_klines as binance_spot_klines, spot_orderbook as binance_spot_orderbook, futures_tickers as binance_futures_tickers, futures_klines as binance_futures_klines, futures_orderbook as binance_futures_orderbook, futures_open_interest as binance_futures_open_interest, futures_funding_rate as binance_futures_funding_rate)
from .pro_tools import PRO_TOOL_CATALOG
from .liquidations import collector
from .external_sources import twelve_data_probe, mt5_bridge_probe

_CACHE = {"at": 0.0, "states": None}
_CACHE_SECONDS = 45.0


async def _probe(awaitable, minimum=1):
    try:
        result = await awaitable
        count = len(result) if isinstance(result, (list, tuple, dict)) else int(bool(result))
        return {"ok": count >= minimum, "count": count,
                "error": None if count >= minimum else "المصدر أعاد بيانات فارغة"}
    except Exception as exc:
        return {"ok": False, "count": 0, "error": f"{type(exc).__name__}: {exc}"}


async def engine_registry(force: bool = False):
    now = monotonic()
    cached = _CACHE["states"] is not None and now - _CACHE["at"] < _CACHE_SECONDS
    if cached and not force:
        states = [dict(item) for item in _CACHE["states"]]
        # Stream state is volatile: never let a cached ACTIVE label survive a disconnect.
        stream = collector.snapshot()
        for item in states:
            if item["engine_id"] == "liquidations":
                item["status"] = "ACTIVE" if stream["status"] == "ACTIVE" else "DEGRADED"
                item["reason"] = ("اتصال WebSocket والاشتراك مؤكدان" if stream["status"] == "ACTIVE"
                                  else stream.get("last_error") or "الاتصال أو الاشتراك غير مؤكد")
        return states

    calls = {
        "bybit_spot": bybit_tickers(),
        "binance_spot": binance_spot_tickers(),
        "okx_spot": okx_tickers(),
        "bybit_5m": bybit_klines("BTCUSDT", "5", 40),
        "binance_5m": binance_spot_klines("BTCUSDT", "5m", 40),
        "okx_5m": okx_candles("BTC-USDT", "5m", 40),
        "bybit_1m": bybit_klines("BTCUSDT", "1", 40),
        "binance_1m": binance_spot_klines("BTCUSDT", "1m", 40),
        "okx_1m": okx_candles("BTC-USDT", "1m", 40),
        "bybit_15m": bybit_klines("BTCUSDT", "15", 40),
        "binance_15m": binance_spot_klines("BTCUSDT", "15m", 40),
        "okx_15m": okx_candles("BTC-USDT", "15m", 40),
        "bybit_1h": bybit_klines("BTCUSDT", "60", 40),
        "binance_1h": binance_spot_klines("BTCUSDT", "1h", 40),
        "okx_1h": okx_candles("BTC-USDT", "1H", 40),
        "bybit_4h": bybit_klines("BTCUSDT", "240", 40),
        "binance_4h": binance_spot_klines("BTCUSDT", "4h", 40),
        "linear_5m": bybit_klines("BTCUSDT", "5", 40, category="linear"),
        "linear_book": bybit_orderbook("BTCUSDT", category="linear"),
        "okx_4h": okx_candles("BTC-USDT", "4H", 40),
        "bybit_book": bybit_orderbook("BTCUSDT"),
        "binance_book": binance_spot_orderbook("BTCUSDT"),
        "okx_book": okx_orderbook("BTC-USDT"),
        "linear": bybit_linear_tickers(),
        "binance_linear": binance_futures_tickers(),
        "binance_linear_5m": binance_futures_klines("BTCUSDT", "5m", 40),
        "binance_linear_book": binance_futures_orderbook("BTCUSDT"),
        "binance_open_interest": binance_futures_open_interest("BTCUSDT"),
        "binance_funding": binance_futures_funding_rate("BTCUSDT", 5),
        "open_interest": bybit_open_interest("BTCUSDT"),
        "funding": bybit_funding_history("BTCUSDT"),
        "okx_swaps": okx_swap_tickers(),
        "okx_open_interest": okx_open_interest("BTC-USDT"),
        "okx_funding": okx_funding_rate("BTC-USDT"),
    }
    names = list(calls)
    results = await asyncio.gather(*(_probe(calls[name]) for name in names))
    checks = dict(zip(names, results))
    twelve_data_result, mt5_bridge_result = await asyncio.gather(twelve_data_probe(), mt5_bridge_probe())

    def any_ok(*keys):
        return any(checks[key]["ok"] for key in keys)

    # Primary analysis engines require fresh data from BOTH exchanges.
    # OKX remains diagnostic/auxiliary only and cannot mask a missing primary.
    spot = checks["bybit_spot"]["ok"] and checks["binance_spot"]["ok"]
    candles = checks["bybit_5m"]["ok"] and checks["binance_5m"]["ok"]
    minute = checks["bybit_1m"]["ok"] and checks["binance_1m"]["ok"]
    depth = checks["bybit_book"]["ok"] and checks["binance_book"]["ok"]
    bybit_mtf = all(checks[f"bybit_{tf}"]["ok"] for tf in ("5m", "15m", "1h", "4h"))
    binance_mtf = all(checks[f"binance_{tf}"]["ok"] for tf in ("5m", "15m", "1h", "4h"))
    mtf = bybit_mtf and binance_mtf
    bybit_derivatives = all(checks[key]["ok"] for key in ("linear", "open_interest", "funding"))
    binance_derivatives = all(checks[key]["ok"] for key in ("binance_linear", "binance_open_interest", "binance_funding"))
    derivatives = bybit_derivatives and binance_derivatives
    derivatives_provider = "Bybit Linear + Binance USD-M" if derivatives else "Both required: Bybit Linear + Binance USD-M"

    def state(engine_id, name, ok, reason, provider=None, disabled=False, error_keys=()):
        errors = [checks[key]["error"] for key in error_keys if checks[key]["error"]]
        if errors and not ok:
            reason = reason + " — " + " | ".join(errors[:2])
        return {
            "engine_id": engine_id, "name": name,
            "status": "DISABLED" if disabled else "ACTIVE" if ok else "DEGRADED",
            "reason": reason, "provider": provider,
        }

    states = [
        state("market_bybit", "Bybit Spot Market Data", checks["bybit_spot"]["ok"], "فحص أسعار Bybit Spot", "Bybit", error_keys=("bybit_spot",)),
        state("market_binance", "Binance Spot Market Data", checks["binance_spot"]["ok"], "فحص أسعار Binance Spot", "Binance", error_keys=("binance_spot",)),
        state("market_okx", "OKX Spot Market Data", checks["okx_spot"]["ok"], "فحص أسعار OKX Spot", "OKX", error_keys=("okx_spot",)),
        state("candles_orderbook", "Candles & Order Book", candles and depth, "شموع 5m ودفتر أوامر متاحان", "Binance / Bybit / OKX", error_keys=("bybit_5m", "binance_5m", "bybit_book", "binance_book")),
        # Restore the original legacy engine ID so existing clients and dashboards
        # continue to see the pre-breakout engine as a first-class engine.
        state("pre_breakout", "Pre-Breakout Analysis", spot and candles and depth,
              "تحليل ما قبل الاختراق يحتاج أسعار Spot وشموعاً ودفتر أوامر",
              "Bybit / OKX", error_keys=("bybit_spot", "binance_spot", "bybit_5m", "binance_5m", "bybit_book", "binance_book")),
    ]
    catalog = {item["tool_id"]: item for item in PRO_TOOL_CATALOG}
    tool_checks = {
        "vip-filter": (spot and candles, "أسعار السوق + شموع 5m", ("bybit_spot", "binance_spot", "bybit_5m", "binance_5m")),
        "smart-chart": (candles, "شموع 5m", ("bybit_5m", "binance_5m")),
        "smart-chart-alpha": (candles, "شموع وحجم 5m", ("bybit_5m", "binance_5m")),
        "smart-chart-mtf": (mtf, "أطر 5m و15m و1h و4h لدى مزود واحد", ("bybit_5m", "bybit_15m", "bybit_1h", "bybit_4h", "binance_5m", "binance_15m", "binance_1h", "binance_4h")),
        "mean-reversion": (candles, "شموع كافية لحساب المتوسط", ("bybit_5m", "binance_5m")),
        "coin-directory": (spot, "أسعار Spot", ("bybit_spot", "binance_spot")),
        "alpha-momentum": (minute, "شموع الدقيقة", ("bybit_1m", "binance_1m")),
        "smart-money": (depth, "دفتر أوامر", ("bybit_book", "binance_book", "binance_book")),
        "spot-momentum": (minute and candles, "شموع 1m و5m", ("bybit_1m", "binance_1m", "bybit_5m", "binance_5m")),
        "volume-scanner": (spot, "قيمة التداول والحجم", ("bybit_spot", "binance_spot")),
        "market-report": (spot, "أسعار Spot", ("bybit_spot", "binance_spot")),
        "strategy-basket": (spot and candles, "أسعار Spot + تحليل الشموع", ("bybit_spot", "binance_spot", "bybit_5m", "binance_5m")),
        "trade-signals": (spot and candles and depth, "أسعار + شموع + دفتر أوامر", ("bybit_spot", "binance_spot", "bybit_5m", "binance_5m", "bybit_book", "binance_book")),
        "futures-radar": ((checks["linear"]["ok"] and checks["linear_5m"]["ok"] and checks["linear_book"]["ok"]) or (checks["binance_linear"]["ok"] and checks["binance_linear_5m"]["ok"] and checks["binance_linear_book"]["ok"]), "عقود Binance USD-M أو Bybit Linear + شموع ودفتر العقود", ("linear", "linear_5m", "linear_book", "binance_linear", "binance_linear_5m", "binance_linear_book")),
        "japanese-candles": (candles, "شموع 5m لنماذج الشموع اليابانية", ("bybit_5m", "binance_5m")),
        "professional-filter": (spot and candles, "أسعار السوق + شموع 5m", ("bybit_spot", "binance_spot", "bybit_5m", "binance_5m")),
        "orderbook-radar": (depth, "دفتر أوامر صالح", ("bybit_book", "binance_book", "binance_book")),
        "instant-analyzer": (candles, "شموع 5m", ("bybit_5m", "binance_5m")),
        "zone-strength": (candles, "شموع 5m لحساب الدعم والمقاومة", ("bybit_5m", "binance_5m")),
        "lagging-explosive": (spot, "أسعار Spot والحجم", ("bybit_spot", "binance_spot")),
        "trade-builder": (spot and candles and depth, "أسعار + شموع + دفتر أوامر", ("bybit_spot", "binance_spot", "bybit_5m", "binance_5m", "bybit_book", "binance_book")),
        "ascending-channel": (candles, "شموع 5m لرصد القناة السعرية", ("bybit_5m", "binance_5m")),
        "support-resistance": (candles, "شموع 5m لمستويات الدعم والمقاومة", ("bybit_5m", "binance_5m")),
        "quick-momentum": (minute, "شموع الدقيقة", ("bybit_1m", "binance_1m")),
        "confirmed-breakout": (candles, "شموع 5m والحجم النسبي", ("bybit_5m", "binance_5m")),
    }
    for tool_id, (ok, reason, keys) in tool_checks.items():
        info = catalog[tool_id]
        states.append(state(tool_id, info["name"], ok, reason, info.get("source"), error_keys=keys))

    states.extend([
        {"engine_id":"source_twelve_data","name":"Twelve Data — Equities / FX / Macro",
         "status":"ACTIVE" if twelve_data_result.get("ok") else "DEGRADED",
         "reason":"سعر AAPL الحي تم التحقق منه" if twelve_data_result.get("ok") else twelve_data_result.get("reason"),
         "provider":"Twelve Data"},
        {"engine_id":"source_mt5_bridge","name":"MetaTrader 5 External Bridge",
         "status":"ACTIVE" if mt5_bridge_result.get("ok") else "DISABLED",
         "reason":"جسر MT5 أكد اتصال المحطة" if mt5_bridge_result.get("ok") else mt5_bridge_result.get("reason"),
         "provider":"MT5 Bridge"},
    ])
    stream = collector.snapshot()
    states.extend([
        state("derivatives", "Derivatives Intelligence", derivatives,
              "أسعار العقود + الفائدة المفتوحة + التمويل", derivatives_provider,
              error_keys=("linear", "open_interest", "funding", "binance_linear", "binance_open_interest", "binance_funding")),
        {"engine_id": "liquidations", "name": "Liquidation Stream",
         "status": stream["status"],
         "reason": "اتصال WebSocket والاشتراك مؤكدان" if stream["status"] == "ACTIVE"
                   else stream.get("last_error") or "الاتصال أو الاشتراك غير مؤكد",
         "provider": "Bybit Public WebSocket"},
        state("news", "News & Catalyst Engine", False,
              "يتطلب تهيئة مزود أخبار ومفتاح API؛ لم يتم اختلاق اتصال وهمي", "News API", True),
        state("mt5", "MetaTrader 5 Bridge", False,
              "يتطلب تشغيل جسر خارجي على Windows/VPS متصل بمحطة MT5؛ لا يمكن تفعيله من خادم Linux وحده",
              "MT5 Bridge", True),
        state("paper_risk", "Paper Risk Simulator", True,
              "محاكاة محلية فقط؛ استمرارية البيانات تتطلب تخزيناً دائماً", "Internal"),
    ])
    _CACHE["at"] = monotonic()
    _CACHE["states"] = [dict(item) for item in states]
    return states
