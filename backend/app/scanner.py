from .schemas import Opportunity
from .technical import fnum, analyze_structure, normalize_candles, orderbook_imbalance

def evaluate_ticker(row: dict, provider: str, symbol_key: str, price_key: str,
                    change_key: str, volume_key: str) -> Opportunity | None:
    symbol = str(row.get(symbol_key, ""))
    if not symbol or not (symbol.endswith("USDT") or symbol.endswith("-USDT")):
        return None
    price = fnum(row.get(price_key))
    change = fnum(row.get(change_key))
    volume = fnum(row.get(volume_key))
    if price <= 0: return None
    score, evidence = 0.0, []
    if -2 <= change <= 3: score += 8; evidence.append("لا يوجد اندفاع يومي مفرط")
    if volume > 0: score += 5; evidence.append("بيانات حجم التداول متاحة")
    if abs(change) < 1: score += 5; evidence.append("تغير يومي محدود")
    if volume > 1_000_000: score += 7; evidence.append("قيمة تداول يومية مرتفعة")
    return Opportunity(symbol=symbol, score=score, classification="WATCH",
        phase="AWAITING_CANDLE_ANALYSIS", evidence=evidence,
        risk_note="فرز أولي فقط؛ لم يكتمل تحليل الشموع والسيولة.",
        last_price=price, provider=provider)

def enrich_opportunity(base, candles, book, provider):
    structure = analyze_structure(normalize_candles(candles, provider))
    if not structure.get("ready"):
        base.risk_note = "بيانات الشموع غير كافية؛ لا توجد إشارة دخول."
        return base
    imbalance = orderbook_imbalance(book or {}, provider)
    score, evidence = 20.0, list(base.evidence)
    if structure["compression"]: score += 15; evidence.append("انكماش نطاق التذبذب")
    if structure["near_resistance"]: score += 15; evidence.append("السعر قريب من مقاومة حديثة")
    if structure["volume_expansion"]: score += 15; evidence.append("ارتفاع الحجم مقارنة بمتوسط 20 شمعة")
    if imbalance >= 0.15: score += 10; evidence.append("اختلال دفتر الأوامر لصالح الطلب")
    if structure["breakout_confirmed"]: score += 10; evidence.append("اختراق قمة النطاق؛ تحقق متأخر وليس توقعاً مسبقاً")
    if structure["atr_pct"] > 3.5: score -= 10; evidence.append("تقلب مرتفع يرفع المخاطر")
    score = max(0, min(100, round(score,1)))
    if score >= 75: cls, phase = "GOLD", "HIGH_PRIORITY_PRE_BREAKOUT"
    elif score >= 60: cls, phase = "GREEN", "EARLY_SETUP"
    elif score >= 45: cls, phase = "SILVER", "WATCH_SETUP"
    else: cls, phase = "WATCH", "LOW_CONVICTION"
    base.score, base.classification, base.phase = score, cls, phase
    base.evidence = evidence
    base.risk_note = ("مرشح تحليلي وليس أمراً بالدخول. انتظر تأكيد إغلاق الشمعة وفحص المخاطر."
                      f" مقاومة:{structure['resistance']}، RVOL:{structure['rvol']}، "
                      f"اختلال الدفتر:{imbalance}")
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
