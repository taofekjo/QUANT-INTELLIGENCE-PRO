from app.scanner import scan_bybit

def test_ignores_non_usdt_and_bad_price():
    rows=[{"symbol":"BTCUSDT","lastPrice":"100","price24hPcnt":"0.01","turnover24h":"2000000"},
          {"symbol":"BTCUSD","lastPrice":"100","price24hPcnt":"0.01","turnover24h":"2000000"},
          {"symbol":"BADUSDT","lastPrice":"0","price24hPcnt":"0","turnover24h":"0"}]
    result=scan_bybit(rows)
    assert len(result)==1 and result[0].symbol=="BTCUSDT"

from app.scanner import canonical_symbol, enrich_opportunity
from app.schemas import Opportunity


def test_canonical_symbol_merges_exchange_notation():
    assert canonical_symbol("BTC-USDT") == "BTCUSDT"
    assert canonical_symbol("btcUsdt") == "BTCUSDT"


def test_enrichment_exposes_auditable_metrics_and_never_overstates_grade():
    base = Opportunity(
        symbol="BTCUSDT", score=20, classification="WATCH",
        phase="AWAITING_STRUCTURE_CHECK", evidence=["valid ticker"],
        risk_note="pending", last_price=100, provider="Bybit",
        change_24h_pct=1.0,
    )
    candles = []
    # Stable, gently rising candles with low volume: not enough for a GOLD grade.
    for i in range(60):
        close = 95 + i * 0.08
        candles.append([str(i + 1), str(close - 0.03), str(close + 0.12),
                        str(close - 0.12), str(close), "100"])
    book = {"b": [["99.9", "100"]], "a": [["100.1", "100"]]}
    result = enrich_opportunity(base, candles, book, "bybit")
    assert result.symbol == "BTCUSDT"
    assert result.classification in {"WATCH", "SILVER", "GREEN"}
    assert "rvol" in result.metrics
    assert "confirmation_count" in result.metrics
    assert "orderbook" in result.score_breakdown
    assert result.score <= 100
