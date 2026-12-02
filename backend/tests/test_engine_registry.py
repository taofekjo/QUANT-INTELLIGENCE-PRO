import asyncio

from app import engines


def test_original_engine_ids_and_pro_tools_are_preserved(monkeypatch):
    async def rows(*args, **kwargs):
        return [{"symbol": "BTCUSDT", "lastPrice": "100", "turnover24h": "1000000"}]

    async def book(*args, **kwargs):
        return {"b": [["99", "10"]], "a": [["101", "10"]]}

    for name in (
        "bybit_tickers", "okx_tickers", "bybit_klines", "okx_candles",
        "binance_spot_tickers", "binance_spot_klines", "binance_futures_tickers",
        "binance_futures_klines", "binance_futures_open_interest", "binance_futures_funding_rate",
        "bybit_linear_tickers", "bybit_open_interest", "bybit_funding_history",
        "okx_swap_tickers", "okx_open_interest", "okx_funding_rate",
    ):
        monkeypatch.setattr(engines, name, rows)
    monkeypatch.setattr(engines, "bybit_orderbook", book)
    monkeypatch.setattr(engines, "binance_spot_orderbook", book)
    monkeypatch.setattr(engines, "binance_futures_orderbook", book)
    monkeypatch.setattr(engines, "okx_orderbook", book)
    monkeypatch.setattr(
        engines.collector,
        "snapshot",
        lambda: {"status": "ACTIVE", "last_error": None},
    )
    engines._CACHE.update(at=0.0, states=None)

    states = asyncio.run(engines.engine_registry(force=True))
    ids = {item["engine_id"] for item in states}

    # Original nine engine identifiers from the initial repository registry.
    assert {
        "market_bybit", "market_binance", "market_okx", "candles_orderbook", "pre_breakout",
        "derivatives", "liquidations", "news", "mt5", "paper_risk",
    }.issubset(ids)
    # The professional tools added later remain present as independent entries.
    assert {tool["tool_id"] for tool in engines.PRO_TOOL_CATALOG}.issubset(ids)
    assert next(x for x in states if x["engine_id"] == "pre_breakout")["status"] == "ACTIVE"


def test_primary_engines_require_both_binance_and_bybit(monkeypatch):
    async def rows(*args, **kwargs):
        return [{"symbol": "BTCUSDT", "lastPrice": "100", "turnover24h": "1000000"}]

    async def unavailable(*args, **kwargs):
        raise RuntimeError("Binance unavailable in test")

    async def book(*args, **kwargs):
        return {"b": [["99", "10"]], "a": [["101", "10"]]}

    for name in (
        "bybit_tickers", "okx_tickers", "bybit_klines", "okx_candles",
        "binance_spot_klines", "binance_futures_tickers", "binance_futures_klines",
        "binance_futures_open_interest", "binance_futures_funding_rate",
        "bybit_linear_tickers", "bybit_open_interest", "bybit_funding_history",
        "okx_swap_tickers", "okx_open_interest", "okx_funding_rate",
    ):
        monkeypatch.setattr(engines, name, rows)
    monkeypatch.setattr(engines, "binance_spot_tickers", unavailable)
    monkeypatch.setattr(engines, "bybit_orderbook", book)
    monkeypatch.setattr(engines, "binance_spot_orderbook", book)
    monkeypatch.setattr(engines, "binance_futures_orderbook", book)
    monkeypatch.setattr(engines, "okx_orderbook", book)
    monkeypatch.setattr(
        engines.collector, "snapshot",
        lambda: {"status": "ACTIVE", "last_error": None},
    )
    engines._CACHE.update(at=0.0, states=None)

    states = asyncio.run(engines.engine_registry(force=True))
    by_id = {item["engine_id"]: item for item in states}
    assert by_id["market_bybit"]["status"] == "ACTIVE"
    assert by_id["market_binance"]["status"] == "DEGRADED"
    assert by_id["coin-directory"]["status"] == "DEGRADED"
    assert by_id["pre_breakout"]["status"] == "DEGRADED"
