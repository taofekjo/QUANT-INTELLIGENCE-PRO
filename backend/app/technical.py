from math import sqrt

def fnum(value, default=0.0):
    try: return float(value)
    except (TypeError, ValueError): return default

def normalize_candles(rows, provider):
    """Return chronological candles as dicts; ignore malformed rows."""
    out = []
    for r in rows:
        try:
            if provider == "bybit":
                ts, o, h, l, c, v = r[:6]
            else:  # OKX: ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm
                ts, o, h, l, c, v = r[:6]
            candle = {"ts": int(ts), "open": float(o), "high": float(h),
                      "low": float(l), "close": float(c), "volume": float(v)}
            if candle["close"] > 0 and candle["high"] >= candle["low"]:
                out.append(candle)
        except (TypeError, ValueError, IndexError):
            continue
    return sorted(out, key=lambda item: item["ts"])

def analyze_structure(candles):
    if len(candles) < 25:
        return {"ready": False, "reason": "عدد الشموع غير كافٍ"}
    closes = [x["close"] for x in candles]
    highs = [x["high"] for x in candles]
    lows = [x["low"] for x in candles]
    vols = [x["volume"] for x in candles]
    last = closes[-1]
    recent_high = max(highs[-21:-1])
    prior = closes[-21:-1]
    mean = sum(prior) / len(prior)
    variance = sum((x-mean)**2 for x in prior) / len(prior)
    sd = sqrt(variance)
    upper = mean + 2 * sd
    lower = mean - 2 * sd
    width = ((upper-lower)/mean*100) if mean else 0
    prev_widths = []
    for end in range(max(20, len(closes)-12), len(closes)-1):
        sample = closes[max(0,end-20):end]
        if len(sample) >= 10:
            m = sum(sample)/len(sample)
            s = sqrt(sum((x-m)**2 for x in sample)/len(sample))
            prev_widths.append((4*s/m*100) if m else 0)
    avg_prev_width = sum(prev_widths)/len(prev_widths) if prev_widths else width
    avg_vol = sum(vols[-21:-1])/20
    rvol = vols[-1]/avg_vol if avg_vol > 0 else 0
    tr = []
    for i in range(1,len(candles)):
        cur, prev = candles[i], candles[i-1]
        tr.append(max(cur["high"]-cur["low"], abs(cur["high"]-prev["close"]),
                      abs(cur["low"]-prev["close"])))
    atr = sum(tr[-14:])/min(14,len(tr)) if tr else 0
    atr_pct = atr/last*100 if last else 0
    resistance_gap = (recent_high-last)/last*100 if last else 999
    compression = width < avg_prev_width * 0.85 if avg_prev_width else False
    near_resistance = -0.15 <= resistance_gap <= 1.5
    breakout = last > recent_high
    return {"ready": True, "last": last, "resistance": recent_high,
            "resistance_gap_pct": round(resistance_gap,3),
            "rvol": round(rvol,2), "atr_pct": round(atr_pct,3),
            "band_width_pct": round(width,3), "compression": compression,
            "near_resistance": near_resistance, "breakout_confirmed": breakout,
            "volume_expansion": rvol >= 1.5}

def orderbook_imbalance(book, provider):
    bids = book.get("b", book.get("bids", [])) or []
    asks = book.get("a", book.get("asks", [])) or []
    def qty(level):
        try: return float(level[1])
        except (TypeError, ValueError, IndexError): return 0.0
    bid = sum(qty(x) for x in bids[:20])
    ask = sum(qty(x) for x in asks[:20])
    total = bid + ask
    return round((bid-ask)/total, 4) if total else 0.0
