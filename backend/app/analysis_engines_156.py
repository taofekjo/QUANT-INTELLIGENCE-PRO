"""156 deterministic analysis configurations using Binance and Bybit public data.

The catalogue currently comprises 12 calculation families, each parameterized across 13 lookback windows.
No engine places orders. Missing required provider data yields DEGRADED, never a fabricated score.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import log, sqrt
from statistics import mean, pstdev
from typing import Any

WINDOWS = (5, 8, 10, 12, 14, 16, 20, 24, 30, 40, 50, 64, 80)
FAMILIES = (
    ("trend_slope", "اتجاه وانحدار السعر", "candles"),
    ("momentum_roc", "زخم معدل التغير", "candles"),
    ("momentum_acceleration", "تسارع الزخم", "candles"),
    ("volatility_regime", "نظام التقلب", "candles"),
    ("range_breakout", "اختراق النطاق", "candles"),
    ("mean_reversion_z", "العودة للمتوسط Z-score", "candles"),
    ("relative_volume", "الحجم النسبي", "candles"),
    ("candle_pressure", "ضغط جسم الشمعة", "candles"),
    ("wick_rejection", "رفض الذيول السعرية", "candles"),
    ("orderbook_imbalance", "اختلال دفتر الأوامر", "orderbook"),
    ("cross_exchange_basis", "فرق السعر بين المنصتين", "dual_candles"),
    ("derivatives_pressure", "ضغط المشتقات والتمويل والفائدة", "derivatives"),
)

@dataclass(frozen=True)
class EngineSpec:
    engine_id: str
    name: str
    family: str
    window: int
    required: str

ENGINE_156_CATALOG = tuple(
    EngineSpec(
        engine_id=f"qh156-{family}-{window}",
        name=f"{label} {window}",
        family=family,
        window=window,
        required=required,
    )
    for family, label, required in FAMILIES
    for window in WINDOWS
)

def _series(snapshot: dict[str, Any]) -> tuple[list[float], list[float], list[float], list[float]]:
    candles = snapshot.get("candles") or []
    closes = [float(c.get("close", 0)) for c in candles]
    highs = [float(c.get("high", 0)) for c in candles]
    lows = [float(c.get("low", 0)) for c in candles]
    volumes = [float(c.get("volume", 0)) for c in candles]
    return closes, highs, lows, volumes

def _score(value: float) -> float:
    if value != value:
        return 0.0
    return round(max(-100.0, min(100.0, value)), 2)

def _book_imbalance(book: dict[str, Any]) -> float | None:
    bids = book.get("b", book.get("bids", [])) or []
    asks = book.get("a", book.get("asks", [])) or []
    def notional(rows: list) -> float:
        total = 0.0
        for row in rows[:20]:
            try:
                total += float(row[0]) * float(row[1])
            except (TypeError, ValueError, IndexError):
                continue
        return total
    bid, ask = notional(bids), notional(asks)
    return (bid - ask) / (bid + ask) if bid + ask > 0 else None

def _calc(spec: EngineSpec, data: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    a = data["binance"]
    b = data["bybit"]
    ca, ha, la, va = _series(a)
    cb, hb, lb, vb = _series(b)
    n = spec.window
    if spec.required in ("candles", "dual_candles") and (len(ca) < n + 2 or len(cb) < n + 2):
        raise ValueError("يلزم توفر شموع كافية من Binance وBybit")
    if spec.family == "momentum_acceleration" and (len(ca) < 2 * n + 2 or len(cb) < 2 * n + 2):
        raise ValueError("تسارع الزخم يحتاج فترتين كاملتين من الشموع من كلا المزودين")
    if spec.required == "orderbook" and not (data.get("binance_book") and data.get("bybit_book")):
        raise ValueError("دفتر الأوامر غير متاح من المنصتين")
    if spec.required == "derivatives" and not all(data.get(k) is not None for k in
        ("binance_oi_level", "bybit_oi_level", "binance_funding", "bybit_funding")):
        raise ValueError("بيانات OI والتمويل غير مكتملة من Binance وBybit")

    if spec.family == "trend_slope":
        def slope(xs: list[float]) -> float:
            y = xs[-n:]
            xbar = (n - 1) / 2
            ybar = mean(y)
            den = sum((i - xbar) ** 2 for i in range(n))
            return sum((i - xbar) * (v - ybar) for i, v in enumerate(y)) / den / (ybar or 1)
        v = (slope(ca) + slope(cb)) * 5000
        details = {"binance_slope": slope(ca), "bybit_slope": slope(cb)}
    elif spec.family == "momentum_roc":
        ra = (ca[-1] / ca[-n-1] - 1) * 100
        rb = (cb[-1] / cb[-n-1] - 1) * 100
        v = (ra + rb) * 8
        details = {"binance_roc_pct": round(ra, 4), "bybit_roc_pct": round(rb, 4)}
    elif spec.family == "momentum_acceleration":
        ra1 = ca[-1] / ca[-n-1] - 1
        ra0 = ca[-n-1] / ca[-2*n-1] - 1 if len(ca) >= 2*n+2 else 0
        rb1 = cb[-1] / cb[-n-1] - 1
        rb0 = cb[-n-1] / cb[-2*n-1] - 1 if len(cb) >= 2*n+2 else 0
        v = ((ra1-ra0)+(rb1-rb0))*5000
        details = {"binance_acceleration": ra1-ra0, "bybit_acceleration": rb1-rb0}
    elif spec.family == "volatility_regime":
        def vol(xs: list[float]) -> float:
            returns = [xs[i]/xs[i-1]-1 for i in range(len(xs)-n, len(xs))]
            return pstdev(returns) * sqrt(n) if len(returns) > 1 else 0
        va_, vb_ = vol(ca), vol(cb)
        v = (va_ + vb_) * 10000 - 10
        details = {"binance_realized_vol": va_, "bybit_realized_vol": vb_}
    elif spec.family == "range_breakout":
        upper_a, lower_a = max(ha[-n-1:-1]), min(la[-n-1:-1])
        upper_b, lower_b = max(hb[-n-1:-1]), min(lb[-n-1:-1])
        pa = (ca[-1]-upper_a)/(upper_a-lower_a or 1)
        pb = (cb[-1]-upper_b)/(upper_b-lower_b or 1)
        v = (pa+pb)*100
        details = {"binance_range_position": pa, "bybit_range_position": pb}
    elif spec.family == "mean_reversion_z":
        def z(xs: list[float]) -> float:
            window = xs[-n:]
            sd = pstdev(window)
            return (window[-1]-mean(window))/(sd or 1e-12)
        za, zb = z(ca), z(cb)
        v = -(za+zb)*25
        details = {"binance_zscore": za, "bybit_zscore": zb}
    elif spec.family == "relative_volume":
        def rv(xs: list[float]) -> float:
            base = mean(xs[-n-1:-1])
            return xs[-1]/base if base > 0 else 0
        rva, rvb = rv(va), rv(vb)
        direction = ((ca[-1]/ca[-2]-1) + (cb[-1]/cb[-2]-1)) * 100
        v = ((rva+rvb)/2 - 1) * 35 * (1 if direction >= 0 else -1)
        details = {"binance_relative_volume": rva, "bybit_relative_volume": rvb}
    elif spec.family == "candle_pressure":
        def pressure(candles: list[dict[str, Any]]) -> float:
            total = 0.0
            for c in candles[-n:]:
                span = float(c.get("high", 0))-float(c.get("low", 0))
                total += (float(c.get("close", 0))-float(c.get("open", 0)))/(span or 1e-12)
            return total/n
        pa = pressure(a["candles"])
        pb = pressure(b["candles"])
        v = (pa+pb)*50
        details = {"binance_body_pressure": pa, "bybit_body_pressure": pb}
    elif spec.family == "wick_rejection":
        def rejection(candles: list[dict[str, Any]]) -> float:
            vals=[]
            for c in candles[-n:]:
                o,h,l,cl = (float(c.get(k, 0)) for k in ("open","high","low","close"))
                span=h-l or 1e-12
                vals.append(((min(o,cl)-l)-(h-max(o,cl)))/span)
            return mean(vals)
        ra, rb = rejection(a["candles"]), rejection(b["candles"])
        v = (ra+rb)*50
        details = {"binance_rejection": ra, "bybit_rejection": rb}
    elif spec.family == "orderbook_imbalance":
        ia = _book_imbalance(data["binance_book"])
        ib = _book_imbalance(data["bybit_book"])
        if ia is None or ib is None:
            raise ValueError("دفتر أوامر فارغ أو غير صالح")
        v = (ia+ib)*100
        details = {"binance_imbalance": ia, "bybit_imbalance": ib}
    elif spec.family == "cross_exchange_basis":
        pa, pb = ca[-1], cb[-1]
        basis = (pa/pb-1)*100 if pb else 0
        v = basis*20
        details = {"binance_price": pa, "bybit_price": pb, "basis_pct": basis}
    elif spec.family == "derivatives_pressure":
        binance_oi = float(data["binance_oi_level"])
        bybit_oi = float(data["bybit_oi_level"])
        funding = (float(data["binance_funding"])+float(data["bybit_funding"]))/2
        oi_basis_pct = ((binance_oi / bybit_oi) - 1) * 100 if bybit_oi else 0.0
        v = oi_basis_pct * 2 - funding * 10000
        details = {"open_interest_basis_pct": oi_basis_pct, "mean_funding_rate": funding}
    else:
        raise ValueError("Unknown analysis family")
    return _score(v), details

def run_156_engines(data: dict[str, Any]) -> dict[str, Any]:
    """Run all 156 specs. Every successful result consumes paired Binance+Bybit inputs."""
    results = []
    for spec in ENGINE_156_CATALOG:
        try:
            score, details = _calc(spec, data)
            direction = ("VOLATILITY_EXPANSION" if score >= 20 else "VOLATILITY_COMPRESSION" if score <= -20 else "NORMAL_VOLATILITY") if spec.family == "volatility_regime" else ("BINANCE_PREMIUM" if score >= 5 else "BYBIT_PREMIUM" if score <= -5 else "PRICE_PARITY") if spec.family == "cross_exchange_basis" else ("BULLISH_BIAS" if score >= 20 else "BEARISH_BIAS" if score <= -20 else "NEUTRAL")
            results.append({
                "engine_id": spec.engine_id, "name": spec.name,
                "family": spec.family, "window": spec.window,
                "status": "ACTIVE", "score": score, "signal": direction,
                "providers": ["Binance", "Bybit"], "details": details,
            })
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
            results.append({
                "engine_id": spec.engine_id, "name": spec.name,
                "family": spec.family, "window": spec.window,
                "status": "DEGRADED", "score": None, "signal": "NO_DATA",
                "providers": ["Binance", "Bybit"], "reason": str(exc),
            })
    active = sum(x["status"] == "ACTIVE" for x in results)
    return {
        "engine_count": len(ENGINE_156_CATALOG), "tested_count": len(results),
        "active_count": active, "degraded_count": len(results)-active,
        "providers_required": ["Binance", "Bybit"], "results": results,
        "mode": "paper", "live_trading_enabled": False,
    }
