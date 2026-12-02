from app.pro_tools import (
    technical_snapshot, mean_reversion_analysis, smart_money_snapshot,
    momentum_snapshot, build_trade_signal, market_overview,
)

def make_bybit_candles(count=80, rising=True):
    rows = []
    price = 100.0
    for i in range(count):
        step = 0.25 if rising else (-0.08 if i % 4 else 0.12)
        price += step
        rows.append([
            str(1_700_000_000_000 + i * 60_000),
            str(price - 0.1), str(price + 0.4), str(price - 0.4),
            str(price), str(1000 + i * 20),
        ])
    return rows

def test_technical_snapshot_returns_real_indicator_fields():
    result = technical_snapshot(make_bybit_candles(), "bybit")
    assert result["ready"] is True
    assert result["candle_count"] == 80
    assert result["indicators"]["ema20"] is not None
    assert result["indicators"]["rsi14"] > 50
    assert result["levels"]["support"] < result["levels"]["resistance"]
    assert len(result["candles"]) == 80

def test_snapshot_rejects_insufficient_candles():
    result = technical_snapshot(make_bybit_candles(12), "bybit")
    assert result["ready"] is False

def test_mean_reversion_and_momentum_payloads_are_defined():
    snap = technical_snapshot(make_bybit_candles(), "bybit")
    mean = mean_reversion_analysis(snap)
    momentum = momentum_snapshot(snap)
    assert "zone" in mean
    assert momentum["relative_volume"] >= 0
    assert momentum["momentum"] in {"ACCELERATING", "DECELERATING", "MIXED"}

def test_signal_is_paper_candidate_or_no_signal_with_reason():
    snap = technical_snapshot(make_bybit_candles(), "bybit")
    result = build_trade_signal(snap, "BTCUSDT")
    assert result["status"] in {"PAPER_CANDIDATE", "NO_SIGNAL"}
    assert "symbol" in result
    if result["status"] == "PAPER_CANDIDATE":
        assert result["stop_loss"] > 0
        assert result["target_1"] > 0
        assert result["warning"]

def test_smart_money_book_imbalance_is_explicitly_a_snapshot():
    result = smart_money_snapshot({"b": [["100", "15"]], "a": [["101", "5"]]}, "Bybit")
    assert result["imbalance"] > 0
    assert result["bias"] == "BID_DOMINANT"
    assert result["bid_depth_top20_quote"] == 1500
    assert result["ask_depth_top20_quote"] == 505
    assert result["spread_pct"] is not None
    assert result["slippage_estimates"]["buy_1000_quote"]["fully_filled"] is False
    assert result["slippage_estimates"]["buy_1000_quote"]["filled_quote"] == 505.0
    assert "لا يكشف" in result["warning"]

def test_market_overview_counts_breadth_and_ranks_tickers():
    rows = [
        {"symbol": "BTCUSDT", "lastPrice": "100", "price24hPcnt": "0.02", "turnover24h": "1000"},
        {"symbol": "ETHUSDT", "lastPrice": "50", "price24hPcnt": "-0.01", "turnover24h": "2000"},
        {"symbol": "XRPUSDT", "lastPrice": "1", "price24hPcnt": "0.00", "turnover24h": "500"},
    ]
    result = market_overview(rows, "Bybit")
    assert result["count"] == 3
    assert result["advancers"] == 1
    assert result["decliners"] == 1
    assert result["unchanged"] == 1
    assert result["top_volume"][0]["symbol"] == "ETHUSDT"


from app.independent_engines import ENGINE_CATALOG, run_independent_engines


def make_ohlcv(count=100, trend=0.12):
    rows = []
    price = 100.0
    for i in range(count):
        old = price
        price += trend + (0.08 if i % 7 == 0 else -0.02)
        rows.append({
            "open": old, "high": max(old, price) + 0.25,
            "low": min(old, price) - 0.25, "close": price,
            "volume": 1000 + (500 if i == count - 1 else i * 3),
        })
    return rows


def test_independent_engine_catalog_has_35_unique_runners():
    assert len(ENGINE_CATALOG) == 35
    assert len({x["engine_id"] for x in ENGINE_CATALOG}) == 35
    results = run_independent_engines(make_ohlcv())
    assert len(results) == 35
    assert len({x["engine_id"] for x in results}) == 35
    assert all("status" in x and "score" in x and "metrics" in x for x in results)


def test_independent_engine_can_run_one_engine_and_unknown_id_fails():
    result = run_independent_engines(make_ohlcv(), "relative_volume")
    assert len(result) == 1
    assert result[0]["engine_id"] == "relative_volume"
    import pytest
    with pytest.raises(KeyError):
        run_independent_engines(make_ohlcv(), "not-real")


def test_derivatives_context_gates_do_not_fabricate_ohlcv_data():
    results = {x["engine_id"]: x for x in run_independent_engines(make_ohlcv())}
    assert results["funding_context_placeholder"]["status"] == "DATA_REQUIRED"
    assert results["oi_price_context_placeholder"]["status"] == "DATA_REQUIRED"


def test_insufficient_history_is_not_ready_and_invalid_candle_is_rejected():
    short = run_independent_engines(make_ohlcv(12))
    assert all(x["status"] == "NOT_READY" for x in short)
    bad = make_ohlcv()
    bad[-1]["close"] = -1
    import pytest
    with pytest.raises(ValueError):
        run_independent_engines(bad)
