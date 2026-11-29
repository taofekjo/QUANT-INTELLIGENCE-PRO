from .schemas import Opportunity
from .technical import fnum, analyze_structure, normalize_candles

def evaluate_ticker(row: dict, provider: str, symbol_key: str, price_key: str,
                    change_key: str, volume_key: str) -> Opportunity | None:
    symbol = str(row.get(symbol_key, ""))
    if not symbol or not (symbol.endswith("USDT") or symbol.endswith("-USDT")):
        return None
    price = fnum(row.get(price_key))
    change_raw = fnum(row.get(change_key))
    change = change_raw * 100 if change_key == "price24hPcnt" else change_raw
    turnover = fnum(row.get(volume_key))
    if price <= 0 or turnover <= 0:
        return None
    score, evidence = 10.0, ["زوج USDT ببيانات سعر وحجم صالحة"]
    if -2.0 <= change <= 4.0:
        score += 10
        evidence.append("الحركة اليومية لم تتوسع بشكل مفرط")
    elif change > 12:
        score -= 12
        evidence.append("تحذير: ارتفاع يومي كبير واحتمال تأخر الإشارة")
    if turnover >= 1_000_000:
        score += 8
        evidence.append("سيولة تداول يومية أولية مناسبة")
    return Opportunity(
        symbol=symbol, score=score, classification="WATCH",
        phase="AWAITING_EARLY_ANALYSIS", evidence=evidence,
        risk_note="فرز أولي فقط؛ ينتظر فحص الشموع ودفتر الأوامر.",
        last_price=price, provider=provider
    )

def enrich_opportunity(base, candles, book, provider):
    structure = analyze_structure(normalize_candles(candles, provider))
    if not structure.get("ready"):
        base.risk_note = "بيانات الشموع غير كافية؛ لا توجد إشارة دخول."
        base.phase = "DATA_INCOMPLETE"
        base.score = min(base.score, 15)
        return base
    bids = (book or {}).get("b", (book or {}).get("bids", [])) or []
    asks = (book or {}).get("a", (book or {}).get("asks", [])) or []
    def notional(rows):
        total = 0.0
        for row in rows[:20]:
            try:
                total += float(row[0]) * float(row[1])
            except (TypeError, ValueError, IndexError):
                continue
        return total
    bid_value, ask_value = notional(bids), notional(asks)
    total = bid_value + ask_value
    imbalance = (bid_value - ask_value) / total if total else 0.0
    score = 12.0
    evidence = list(base.evidence)
    if structure.get("compression"):
        score += 20
        evidence.append("انكماش نطاق التذبذب قبل الحركة")
    if structure.get("near_resistance"):
        score += 12
        evidence.append("السعر يقترب من مقاومة النطاق دون اختراق مؤكد")
    rvol = float(structure.get("rvol") or 0)
    if rvol >= 1.5:
        score += min(20, 10 + (rvol - 1.5) * 5)
        evidence.append(f"حجم نسبي أعلى من المعتاد RVOL {rvol:.2f}x")
    elif rvol >= 1.15:
        score += 7
        evidence.append(f"بداية تحسن الحجم RVOL {rvol:.2f}x")
    if imbalance >= 0.15:
        score += 15
        evidence.append("قيمة دفتر الأوامر تميل للطلبات")
    elif imbalance <= -0.2:
        score -= 10
        evidence.append("ضغط عروض واضح في دفتر الأوامر")
    if structure.get("breakout_confirmed"):
        score -= 22
        evidence.append("اختراق حدث بالفعل؛ خفض التقييم لمنع مطاردة الحركة")
    atr_pct = float(structure.get("atr_pct") or 0)
    if atr_pct > 4:
        score -= 15
        evidence.append("تقلب مرتفع جداً يضعف جودة الدخول المبكر")
    change = next((float(x.split(":")[1]) for x in evidence if x.startswith("CHANGE24H:")), None)
    if change is not None and change > 12:
        score -= 25
        evidence.append("تم رفض الحركة اليومية المتأخرة")
    score = round(max(0, min(100, score)), 1)
    if score >= 75:
        classification, phase = "GOLD", "EARLY_PRE_BREAKOUT"
    elif score >= 58:
        classification, phase = "GREEN", "ACCUMULATION_SETUP"
    elif score >= 42:
        classification, phase = "SILVER", "WATCH_SETUP"
    else:
        classification, phase = "WATCH", "LOW_CONVICTION_OR_LATE"
    base.score, base.classification, base.phase = score, classification, phase
    base.evidence = evidence
    base.risk_note = (
        "تقييم مبكر احتمالي وليس تنبؤاً مؤكداً. "
        f"RVOL:{rvol:.2f}x، ATR:{atr_pct:.2f}%، اختلال دفتر القيمة:{imbalance:.3f}. "
        "لا تُطارد الاختراق بعد حدوثه."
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
        item["change24hPct"] = ((last/opening)-1)*100 if last > 0 and opening > 0 else 0
        normalized.append(item)
    results = [evaluate_ticker(r, "OKX", "instId", "last",
                               "change24hPct", "volCcy24h") for r in normalized]
    return sorted([x for x in results if x], key=lambda x: x.score, reverse=True)
