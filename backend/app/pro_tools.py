from __future__ import annotations

from math import sqrt
from typing import Any

from .technical import analyze_structure, fnum, normalize_candles, orderbook_imbalance


PRO_TOOL_CATALOG = [
    {"tool_id": "vip-filter", "name": "فلتر المحترفين VIP", "source": "Binance / Bybit Spot", "description": "ترتيب العملات حسب السيولة والزخم والبنية الفنية", "capability": "spot"},
    {"tool_id": "smart-chart", "name": "الشارت الذكي", "source": "OHLCV Binance / Bybit", "description": "شموع ومؤشرات EMA وRSI وMACD وATR والدعم والمقاومة", "capability": "candles"},
    {"tool_id": "smart-chart-alpha", "name": "الشارت الذكي Alpha عالي المخاطر", "source": "OHLCV Binance / Bybit", "description": "كشف التقلبات والانضغاط والارتفاع غير المعتاد في الحجم", "capability": "candles"},
    {"tool_id": "smart-chart-mtf", "name": "الشارت الذكي 2 متعدد الأطر", "source": "OHLCV Binance / Bybit", "description": "مقارنة 5m و15m و1h و4h", "capability": "multi-timeframe"},
    {"tool_id": "mean-reversion", "name": "صفقات المتوسط ومناطق التصحيح", "source": "OHLCV Binance / Bybit", "description": "الانحراف عن EMA20 ومستويات فيبوناتشي ومخاطر العودة للمتوسط", "capability": "candles"},
    {"tool_id": "coin-directory", "name": "دليل العملات", "source": "Binance / Bybit Spot", "description": "فهرس العملات والأسعار والتغير والحجم ومصدر السعر", "capability": "spot"},
    {"tool_id": "alpha-momentum", "name": "الزخم اللحظي Alpha عالي المخاطر", "source": "1m OHLCV Binance / Bybit", "description": "تسارع السعر والحجم على إطار الدقيقة", "capability": "candles"},
    {"tool_id": "smart-money", "name": "الزخم والسيولة - العملات الذكية", "source": "Order Book Binance / Bybit", "description": "اختلال دفتر الأوامر وتوزيع أفضل مستويات العرض والطلب", "capability": "orderbook"},
    {"tool_id": "spot-momentum", "name": "الزخم اللحظي Spot", "source": "1m / 5m OHLCV", "description": "زخم السوق الفوري بدون خلط بيانات العقود", "capability": "candles"},
    {"tool_id": "volume-scanner", "name": "ماسح الفوليوم", "source": "Binance / Bybit Spot", "description": "ترتيب العملات حسب قيمة التداول والحجم النسبي المتاح", "capability": "spot"},
    {"tool_id": "market-report", "name": "تقرير السوق اللحظي", "source": "Binance / Bybit Spot", "description": "اتساع السوق وأقوى الرابحين والخاسرين والسيولة", "capability": "spot"},
    {"tool_id": "strategy-basket", "name": "مقارنة العملات وبناء السلة الاستراتيجية", "source": "Binance / Bybit Spot", "description": "سلة مرشحين مرتبة مع أوزان أولية وحدود مخاطر", "capability": "spot"},
    {"tool_id": "trade-signals", "name": "إشارات التداول", "source": "OHLCV + Order Book", "description": "إشارات ورقية مشروطة مع وقف وأهداف مبنية على ATR", "capability": "signals"},
    {"tool_id": "futures-radar", "name": "رادار العقود الآجلة", "source": "Binance USD-M / Bybit Linear", "description": "فرز عقود USDT الدائمة مع تحليل شموع ودفتر أوامر العقود", "capability": "derivatives"},
    {"tool_id": "japanese-candles", "name": "راصد الشموع اليابانية", "source": "Binance / Bybit OHLCV", "description": "كشف نماذج الشموع اليابانية الصاعدة والهابطة من بيانات الشموع الفعلية", "capability": "candles"},
    {"tool_id": "professional-filter", "name": "فلتر السوق الاحترافي", "source": "Binance / Bybit Spot", "description": "فرز السوق حسب السيولة والزخم والتقييم الفني", "capability": "spot"},
    {"tool_id": "orderbook-radar", "name": "رادار العرض والطلب", "source": "Binance / Bybit Order Book", "description": "قياس اختلال دفتر الأوامر والسبريد والعمق المرئي", "capability": "orderbook"},
    {"tool_id": "instant-analyzer", "name": "المحلل اللحظي", "source": "Binance / Bybit OHLCV", "description": "تحليل فني فوري للرمز المحدد", "capability": "candles"},
    {"tool_id": "zone-strength", "name": "صلابة المنطقة السعرية", "source": "Binance / Bybit OHLCV", "description": "تحديد الدعم والمقاومة وعدد مرات الاختبار وقرب السعر", "capability": "candles"},
    {"tool_id": "lagging-explosive", "name": "العملات المتأخرة والانفجارية", "source": "Binance / Bybit Spot", "description": "ترتيب العملات ذات الحجم والسيولة والتغير غير المعتاد؛ لا يتنبأ يقيناً بالانفجار", "capability": "spot"},
    {"tool_id": "trade-builder", "name": "صانع الصفقات", "source": "OHLCV + ATR", "description": "بناء خطة دخول ووقف وأهداف افتراضية للمحاكاة فقط", "capability": "signals"},
    {"tool_id": "ascending-channel", "name": "القناة المتصاعدة", "source": "Binance / Bybit OHLCV", "description": "قياس ميل القمم والقيعان وتوازي حدود القناة", "capability": "candles"},
    {"tool_id": "support-resistance", "name": "الدعم والمقاومة", "source": "Binance / Bybit OHLCV", "description": "استخراج مستويات الدعم والمقاومة القريبة", "capability": "candles"},
    {"tool_id": "quick-momentum", "name": "الحركة السريعة", "source": "1m OHLCV Binance / Bybit", "description": "قياس تغير آخر الشموع والحجم النسبي", "capability": "candles"},
    {"tool_id": "confirmed-breakout", "name": "الكسور المؤكدة", "source": "OHLCV + volume", "description": "تأكيد إغلاق فوق المقاومة مع حجم نسبي؛ لا يعتمد على اختراق لحظي فقط", "capability": "candles"},
]

def _ema(values: list[float], period: int) -> float | None:
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1)
    result = sum(values[:period]) / period
    for value in values[period:]:
        result = alpha * value + (1 - alpha) * result
    return result

def _rsi(values: list[float], period: int = 14) -> float | None:
    if len(values) <= period:
        return None
    changes = [values[i] - values[i - 1] for i in range(1, len(values))]
    gains = [max(x, 0.0) for x in changes[-period:]]
    losses = [max(-x, 0.0) for x in changes[-period:]]
    avg_gain, avg_loss = sum(gains) / period, sum(losses) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return round(100 - 100 / (1 + avg_gain / avg_loss), 2)

def technical_snapshot(rows: list[list], provider: str) -> dict[str, Any]:
    candles = normalize_candles(rows, provider)
    if len(candles) < 30:
        return {"ready": False, "reason": "نحتاج 30 شمعة صالحة على الأقل", "candle_count": len(candles)}
    closes = [x["close"] for x in candles]
    highs = [x["high"] for x in candles]
    lows = [x["low"] for x in candles]
    volumes = [x["volume"] for x in candles]
    ema9, ema20, ema50 = _ema(closes, 9), _ema(closes, 20), _ema(closes, 50)
    ema12, ema26 = _ema(closes, 12), _ema(closes, 26)
    macd = (ema12 - ema26) if ema12 is not None and ema26 is not None else None
    # MACD signal is calculated from the historical EMA spread series, not a constant.
    macd_series = []
    for end in range(26, len(closes) + 1):
        a, b = _ema(closes[:end], 12), _ema(closes[:end], 26)
        if a is not None and b is not None:
            macd_series.append(a - b)
    macd_signal = _ema(macd_series, 9) if len(macd_series) >= 9 else None
    structure = analyze_structure(candles)
    last = closes[-1]
    rsi = _rsi(closes)
    resistance = max(highs[-21:-1])
    support = min(lows[-21:-1])
    recent_high, recent_low = max(highs[-50:]), min(lows[-50:])
    span = max(recent_high - recent_low, 0.0)
    fib = {
        "23.6": round(recent_high - span * 0.236, 10),
        "38.2": round(recent_high - span * 0.382, 10),
        "50.0": round(recent_high - span * 0.5, 10),
        "61.8": round(recent_high - span * 0.618, 10),
        "78.6": round(recent_high - span * 0.786, 10),
    }
    avg_volume = sum(volumes[-21:-1]) / 20
    rvol = volumes[-1] / avg_volume if avg_volume > 0 else 0.0
    return {
        "ready": True,
        "provider": provider,
        "candle_count": len(candles),
        "last_price": last,
        "indicators": {
            "ema9": ema9, "ema20": ema20, "ema50": ema50,
            "rsi14": rsi, "macd": macd, "macd_signal": macd_signal,
            "atr_pct": structure.get("atr_pct"),
            "relative_volume": round(rvol, 3),
        },
        "levels": {"support": support, "resistance": resistance, "fibonacci": fib},
        "structure": structure,
        "candles": candles[-120:],
        "as_of_ms": candles[-1]["ts"],
    }

def _ticker_view(row: dict[str, Any], provider: str) -> dict[str, Any] | None:
    symbol = str(row.get("symbol") or row.get("instId") or "")
    if not symbol or not (symbol.endswith("USDT") or symbol.endswith("-USDT")):
        return None
    price = fnum(row.get("lastPrice", row.get("last")))
    turnover = fnum(row.get("turnover24h", row.get("volCcy24h")))
    change_raw = fnum(row.get("price24hPcnt", row.get("change24hPct")))
    change = change_raw * 100 if "price24hPcnt" in row else change_raw
    if price <= 0:
        return None
    return {
        "symbol": symbol, "price": price, "change_24h_pct": round(change, 4),
        "turnover_24h": turnover, "provider": provider,
    }

def market_overview(rows: list[dict[str, Any]], provider: str) -> dict[str, Any]:
    tickers = [x for x in (_ticker_view(r, provider) for r in rows) if x]
    changes = [x["change_24h_pct"] for x in tickers]
    total_turnover = sum(x["turnover_24h"] for x in tickers)
    return {
        "provider": provider, "count": len(tickers),
        "advancers": sum(x > 0 for x in changes),
        "decliners": sum(x < 0 for x in changes),
        "unchanged": sum(x == 0 for x in changes),
        "breadth_pct": round(100 * sum(x > 0 for x in changes) / len(changes), 2) if changes else None,
        "total_turnover_24h": total_turnover,
        "top_gainers": sorted(tickers, key=lambda x: x["change_24h_pct"], reverse=True)[:10],
        "top_losers": sorted(tickers, key=lambda x: x["change_24h_pct"])[:10],
        "top_volume": sorted(tickers, key=lambda x: x["turnover_24h"], reverse=True)[:20],
    }

def mean_reversion_analysis(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not snapshot.get("ready"):
        return snapshot
    price = snapshot["last_price"]
    ema20 = snapshot["indicators"].get("ema20")
    fib = snapshot["levels"]["fibonacci"]
    deviation = ((price / ema20) - 1) * 100 if ema20 else None
    nearest_fib = min(fib.items(), key=lambda kv: abs(price - kv[1]))
    rsi = snapshot["indicators"].get("rsi14")
    zone = "NEUTRAL"
    if deviation is not None and deviation <= -2 and (rsi is None or rsi < 40):
        zone = "POTENTIAL_MEAN_REVERSION_UP"
    elif deviation is not None and deviation >= 2 and (rsi is None or rsi > 60):
        zone = "POTENTIAL_MEAN_REVERSION_DOWN"
    return {
        "symbol": snapshot.get("symbol"), "last_price": price, "ema20": ema20,
        "deviation_from_ema20_pct": round(deviation, 3) if deviation is not None else None,
        "rsi14": rsi, "nearest_fibonacci": {"level": nearest_fib[0], "price": nearest_fib[1]},
        "fibonacci": fib, "zone": zone,
        "warning": "منطقة مراقبة إحصائية وليست إشارة شراء/بيع مستقلة.",
    }

def smart_money_snapshot(book: dict[str, Any], provider: str) -> dict[str, Any]:
    """Describe visible order-book liquidity using quote notional, spread and depth."""
    book = book or {}
    bids = book.get("b", book.get("bids", [])) or []
    asks = book.get("a", book.get("asks", [])) or []

    def levels(rows: list) -> list[tuple[float, float]]:
        out = []
        for row in rows[:50]:
            try:
                price, qty = float(row[0]), float(row[1])
                if price > 0 and qty >= 0:
                    out.append((price, qty))
            except (TypeError, ValueError, IndexError):
                continue
        return out

    bid_levels, ask_levels = levels(bids), levels(asks)
    bid_notional = sum(price * qty for price, qty in bid_levels[:20])
    ask_notional = sum(price * qty for price, qty in ask_levels[:20])
    total = bid_notional + ask_notional
    imbalance = round((bid_notional - ask_notional) / total, 4) if total else 0.0
    best_bid = max((x[0] for x in bid_levels), default=None)
    best_ask = min((x[0] for x in ask_levels), default=None)
    mid = (best_bid + best_ask) / 2 if best_bid and best_ask else None
    spread_pct = ((best_ask - best_bid) / mid * 100) if mid and best_ask >= best_bid else None

    def estimate_slippage(rows: list[tuple[float, float]], quote_amount: float) -> dict[str, Any]:
        if quote_amount <= 0 or not rows:
            return {"filled_quote": 0.0, "vwap": None, "slippage_pct": None}
        remaining, filled_base, filled_quote = quote_amount, 0.0, 0.0
        for price, qty in rows:
            available_quote = price * qty
            take_quote = min(remaining, available_quote)
            if take_quote <= 0:
                continue
            filled_base += take_quote / price
            filled_quote += take_quote
            remaining -= take_quote
            if remaining <= 1e-9:
                break
        vwap = filled_quote / filled_base if filled_base else None
        reference = best_ask if rows is ask_levels else best_bid
        slippage = abs(vwap - reference) / reference * 100 if vwap and reference else None
        return {"filled_quote": round(filled_quote, 4), "vwap": vwap,
                "slippage_pct": round(slippage, 5) if slippage is not None else None,
                "fully_filled": remaining <= 1e-9}

    return {
        "provider": provider,
        "bid_depth_top20_quote": round(bid_notional, 4),
        "ask_depth_top20_quote": round(ask_notional, 4),
        "imbalance": imbalance,
        "bias": "BID_DOMINANT" if imbalance >= 0.15 else "ASK_DOMINANT" if imbalance <= -0.15 else "BALANCED",
        "best_bid": best_bid, "best_ask": best_ask,
        "spread_pct": round(spread_pct, 5) if spread_pct is not None else None,
        "slippage_estimates": {
            "buy_1000_quote": estimate_slippage(ask_levels, 1000),
            "sell_1000_quote": estimate_slippage(bid_levels, 1000),
        },
        "levels": {"bids": bids[:10], "asks": asks[:10]},
        "warning": "تحليل لقطة دفتر الأوامر المرئية فقط؛ لا يكشف الأوامر المخفية أو النية المؤسسية وقد تتغير السيولة فوراً.",
    }

def momentum_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    if not snapshot.get("ready"):
        return snapshot
    candles = snapshot["candles"]
    closes = [x["close"] for x in candles]
    vols = [x["volume"] for x in candles]
    def pct(n: int) -> float | None:
        if len(closes) <= n or closes[-n-1] == 0:
            return None
        return round((closes[-1] / closes[-n-1] - 1) * 100, 4)
    avg_vol = sum(vols[-21:-1]) / min(20, len(vols[-21:-1])) if len(vols) > 1 else 0
    rvol = vols[-1] / avg_vol if avg_vol else 0
    return {
        "price": closes[-1], "change_1_candle_pct": pct(1),
        "change_5_candles_pct": pct(5), "change_15_candles_pct": pct(15),
        "relative_volume": round(rvol, 3),
        "momentum": "ACCELERATING" if (pct(1) or 0) > 0 and rvol >= 1.5 else "DECELERATING" if (pct(1) or 0) < 0 else "MIXED",
        "note": "تُفسر النسب بعدد الشموع في الإطار المطلوب؛ ليست تغيرات ثوانٍ حقيقية.",
    }

def build_trade_signal(snapshot: dict[str, Any], symbol: str) -> dict[str, Any]:
    if not snapshot.get("ready"):
        return {"symbol": symbol, "status": "NO_SIGNAL", "reason": snapshot.get("reason")}
    indicators = snapshot["indicators"]
    price = snapshot["last_price"]
    atr_pct = fnum(indicators.get("atr_pct"))
    ema20, ema50, rsi = indicators.get("ema20"), indicators.get("ema50"), indicators.get("rsi14")
    direction = "LONG" if ema20 and ema50 and ema20 > ema50 and (rsi or 50) >= 50 else "SHORT" if ema20 and ema50 and ema20 < ema50 and (rsi or 50) <= 50 else None
    if not direction or atr_pct <= 0:
        return {"symbol": symbol, "status": "NO_SIGNAL", "reason": "اتجاه أو ATR غير واضحين"}
    risk_distance = price * max(atr_pct / 100 * 1.5, 0.003)
    stop = price - risk_distance if direction == "LONG" else price + risk_distance
    target1 = price + risk_distance * 1.5 if direction == "LONG" else price - risk_distance * 1.5
    target2 = price + risk_distance * 2.5 if direction == "LONG" else price - risk_distance * 2.5
    return {
        "symbol": symbol, "status": "PAPER_CANDIDATE", "direction": direction,
        "reference_entry": price, "stop_loss": round(stop, 10),
        "target_1": round(target1, 10), "target_2": round(target2, 10),
        "risk_reward_target_1": 1.5, "risk_reward_target_2": 2.5,
        "score_context": {"rsi14": rsi, "ema20": ema20, "ema50": ema50, "atr_pct": atr_pct},
        "warning": "مرشح محاكاة فقط؛ لا يوجد أمر تنفيذ ولا ضمان للنتيجة.",
    }
