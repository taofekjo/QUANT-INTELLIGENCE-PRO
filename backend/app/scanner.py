from .schemas import Opportunity
from .technical import fnum, analyze_structure, normalize_candles


def canonical_symbol(value: str) -> str:
    value = str(value or "").upper().strip()
    return value.replace("-", "")


def evaluate_ticker(row: dict, provider: str, symbol_key: str, price_key: str,
                    change_key: str, volume_key: str) -> Opportunity | None:
    raw_symbol = str(row.get(symbol_key, ""))
    symbol = canonical_symbol(raw_symbol)
    if not symbol.endswith("USDT") or len(symbol) < 6:
        return None
    price = fnum(row.get(price_key))
    change_raw = fnum(row.get(change_key))
    change = change_raw * 100 if change_key == "price24hPcnt" else change_raw
    turnover = fnum(row.get(volume_key))
    if price <= 0 or turnover <= 0:
        return None
    score, evidence = 8.0, ["زوج USDT بسعر وحجم صالحين"]
    if turnover >= 10_000_000:
        score += 12
        evidence.append("سيولة يومية مرتفعة")
    elif turnover >= 1_000_000:
        score += 8
        evidence.append("سيولة يومية مقبولة")
    elif turnover < 250_000:
        score -= 8
        evidence.append("سيولة يومية منخفضة؛ خطر الانزلاق أعلى")
    if -2 <= change <= 4:
        score += 8
        evidence.append("الحركة اليومية غير ممتدة")
    elif change > 12:
        score -= 15
        evidence.append("ارتفاع يومي ممتد؛ خطر مطاردة السعر")
    elif change < -12:
        score -= 8
        evidence.append("هبوط يومي حاد؛ يلزم تأكيد انعكاس")
    return Opportunity(
        symbol=symbol, score=round(max(0, min(100, score)), 1),
        classification="WATCH", phase="AWAITING_STRUCTURE_CHECK",
        evidence=evidence, risk_note="فرز أولي فقط؛ لا توجد إشارة دخول قبل اكتمال فحص الشموع والسيولة.",
        last_price=price, provider=provider, change_24h_pct=change,
    )


def _notional(levels):
    total = 0.0
    for level in (levels or [])[:20]:
        try:
            total += float(level[0]) * float(level[1])
        except (TypeError, ValueError, IndexError):
            continue
    return total


def _ema(values, period):
    if len(values) < period:
        return None
    alpha = 2 / (period + 1)
    value = sum(values[:period]) / period
    for item in values[period:]:
        value = alpha * item + (1 - alpha) * value
    return value


def enrich_opportunity(base, candles, book, provider):
    rows = normalize_candles(candles, provider)
    structure = analyze_structure(rows)
    if not structure.get("ready") or len(rows) < 25:
        base.risk_note = "بيانات الشموع غير كافية؛ تم منع تصنيف فرصة مبكرة."
        base.phase = "DATA_INCOMPLETE"
        base.score = min(base.score, 10)
        base.score_breakdown = {"data_quality": 0}
        base.metrics = {"candle_count": len(rows)}
        return base

    bids = (book or {}).get("b", (book or {}).get("bids", [])) or []
    asks = (book or {}).get("a", (book or {}).get("asks", [])) or []
    bid_value, ask_value = _notional(bids), _notional(asks)
    total_depth = bid_value + ask_value
    imbalance = (bid_value - ask_value) / total_depth if total_depth else 0.0
    best_bid = fnum(bids[0][0]) if bids else 0.0
    best_ask = fnum(asks[0][0]) if asks else 0.0
    mid = (best_bid + best_ask) / 2 if best_bid > 0 and best_ask > 0 else 0.0
    spread_pct = ((best_ask - best_bid) / mid * 100) if mid and best_ask >= best_bid else None

    closes = [x["close"] for x in rows]
    highs = [x["high"] for x in rows]
    lows = [x["low"] for x in rows]
    volumes = [x["volume"] for x in rows]
    ema20, ema50 = _ema(closes, 20), _ema(closes, 50)
    trend_up = bool(ema20 and ema50 and closes[-1] > ema20 and ema20 > ema50)
    trend_down = bool(ema20 and ema50 and closes[-1] < ema20 and ema20 < ema50)
    recent = rows[-1]
    candle_range = max(recent["high"] - recent["low"], 1e-12)
    close_location = (recent["close"] - recent["low"]) / candle_range
    upper_wick_ratio = (recent["high"] - max(recent["open"], recent["close"])) / candle_range
    avg_volume = sum(volumes[-21:-1]) / 20 if len(volumes) >= 21 else 0
    rvol = volumes[-1] / avg_volume if avg_volume else 0.0
    rvol_prev = (sum(volumes[-4:-1]) / 3) / (sum(volumes[-24:-4]) / 20) if len(volumes) >= 24 and sum(volumes[-24:-4]) > 0 else 0.0

    score = 25.0
    breakdown = {"liquidity": 0, "compression": 0, "resistance": 0,
                 "volume": 0, "trend": 0, "orderbook": 0, "risk": 0}
    evidence = list(base.evidence)

    if base.provider == "Bybit" or base.provider == "OKX":
        turnover = 0.0
        # The base score already reflects the provider's reported turnover.
        if base.score >= 25:
            breakdown["liquidity"] += 5
            score += 5

    if structure.get("compression"):
        breakdown["compression"] += 14
        score += 14
        evidence.append("انضغاط نطاق التذبذب مقارنة بالفترات السابقة")
    gap = float(structure.get("resistance_gap_pct") or 999)
    if 0 <= gap <= 1.25 and not structure.get("breakout_confirmed"):
        points = 12 if gap <= 0.6 else 8
        breakdown["resistance"] += points
        score += points
        evidence.append(f"اقتراب من مقاومة النطاق بمسافة {gap:.2f}% دون اختراق متأخر")
    if rvol >= 1.5:
        points = min(16, 10 + (rvol - 1.5) * 4)
        breakdown["volume"] += points
        score += points
        evidence.append(f"توسع حجم التداول RVOL {rvol:.2f}x")
    elif rvol >= 1.15:
        breakdown["volume"] += 5
        score += 5
        evidence.append(f"تحسن أولي في الحجم RVOL {rvol:.2f}x")
    if rvol_prev >= 1.1 and rvol >= rvol_prev:
        breakdown["volume"] += 3
        score += 3
        evidence.append("استمرار تحسن الحجم عبر عدة شموع")
    if trend_up:
        breakdown["trend"] += 10
        score += 10
        evidence.append("اتجاه قصير ومتوسط متوافق فوق EMA20 وEMA50")
    elif trend_down:
        breakdown["trend"] -= 10
        score -= 10
        evidence.append("الاتجاه قصير ومتوسط هابط؛ خصم من التقييم")
    if imbalance >= 0.18:
        breakdown["orderbook"] += 12
        score += 12
        evidence.append("عمق دفتر الأوامر بالقيمة يميل للطلبات")
    elif imbalance <= -0.2:
        breakdown["orderbook"] -= 10
        score -= 10
        evidence.append("عمق دفتر الأوامر بالقيمة يميل للعروض")
    if total_depth < 20_000:
        breakdown["risk"] -= 8
        score -= 8
        evidence.append("عمق أفضل 20 مستوى ضعيف نسبياً")
    if spread_pct is not None and spread_pct > 0.15:
        penalty = min(15, 5 + spread_pct * 10)
        breakdown["risk"] -= penalty
        score -= penalty
        evidence.append(f"اتساع السبريد {spread_pct:.3f}% يرفع تكلفة التنفيذ")
    if close_location < 0.35 and upper_wick_ratio > 0.45:
        breakdown["risk"] -= 8
        score -= 8
        evidence.append("رفض سعري قرب القمة وفتيل علوي طويل")
    atr_pct = float(structure.get("atr_pct") or 0)
    if atr_pct > 4:
        breakdown["risk"] -= 12
        score -= 12
        evidence.append("تقلب مرتفع جداً يضعف جودة التوقيت")
    elif atr_pct > 2.5:
        breakdown["risk"] -= 5
        score -= 5
        evidence.append("تقلب مرتفع؛ يلزم خفض حجم المخاطرة")
    if structure.get("breakout_confirmed"):
        breakdown["risk"] -= 18
        score -= 18
        evidence.append("السعر تجاوز مقاومة النطاق بالفعل؛ لا تطارد الاختراق")
    if base.change_24h_pct > 12:
        breakdown["risk"] -= 18
        score -= 18
        evidence.append("ارتفاع يومي أكبر من 12%؛ احتمال تأخر الفرصة")
    if close_location >= 0.7:
        score += 3
        evidence.append("إغلاق الشمعة قرب أعلى نطاقها")
    score = round(max(0, min(100, score)), 1)

    # High grades require multiple independent confirmations and adequate data.
    confirmations = sum([
        bool(structure.get("compression")),
        0 <= gap <= 1.25 and not structure.get("breakout_confirmed"),
        rvol >= 1.15,
        trend_up,
        imbalance >= 0.18,
    ])
    if score >= 78 and confirmations >= 3 and not structure.get("breakout_confirmed"):
        classification, phase = "GOLD", "EARLY_PRE_BREAKOUT"
    elif score >= 62 and confirmations >= 2:
        classification, phase = "GREEN", "ACCUMULATION_SETUP"
    elif score >= 45:
        classification, phase = "SILVER", "WATCH_SETUP"
    else:
        classification, phase = "WATCH", "LOW_CONVICTION_OR_LATE"

    base.score, base.classification, base.phase = score, classification, phase
    base.evidence = evidence
    base.score_breakdown = breakdown
    base.metrics = {
        "rvol": round(rvol, 3), "rvol_trend": round(rvol_prev, 3),
        "atr_pct": round(atr_pct, 3), "resistance_gap_pct": round(gap, 3),
        "bid_ask_imbalance": round(imbalance, 4),
        "depth_top20_quote": round(total_depth, 2),
        "spread_pct": round(spread_pct, 5) if spread_pct is not None else None,
        "ema20": round(ema20, 10) if ema20 else None,
        "ema50": round(ema50, 10) if ema50 else None,
        "trend_up": trend_up, "compression": bool(structure.get("compression")),
        "breakout_confirmed": bool(structure.get("breakout_confirmed")),
        "confirmation_count": confirmations,
    }
    base.risk_note = (
        "تقييم احتمالي متعدد العوامل وليس توقعاً مؤكداً. "
        f"تأكيدات مستقلة: {confirmations}/5؛ RVOL {rvol:.2f}x؛ ATR {atr_pct:.2f}%； "
        f"سبريد {spread_pct:.3f}%." if spread_pct is not None else
        f"تقييم احتمالي متعدد العوامل وليس توقعاً مؤكداً. تأكيدات مستقلة: {confirmations}/5؛ RVOL {rvol:.2f}x؛ ATR {atr_pct:.2f}%."
    )
    return base


def scan_bybit(rows: list[dict]) -> list[Opportunity]:
    results = [evaluate_ticker(r, "Bybit", "symbol", "lastPrice",
                               "price24hPcnt", "turnover24h") for r in rows]
    return sorted([x for x in results if x], key=lambda x: x.score, reverse=True)


def scan_okx(rows: list[dict]) -> list[Opportunity]:
    normalized = []
    for row in rows:
        item = dict(row)
        last, opening = fnum(item.get("last")), fnum(item.get("open24h"))
        item["change24hPct"] = ((last / opening) - 1) * 100 if last > 0 and opening > 0 else 0
        normalized.append(item)
    results = [evaluate_ticker(r, "OKX", "instId", "last",
                               "change24hPct", "volCcy24h") for r in normalized]
    return sorted([x for x in results if x], key=lambda x: x.score, reverse=True)
