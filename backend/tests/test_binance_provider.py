import asyncio

from app import binance_provider


def test_binance_spot_tickers_normalize_to_shared_ticker_contract(monkeypatch):
    async def fake_get(base, path, params=None):
        assert base == binance_provider.SPOT
        assert path == "/api/v3/ticker/24hr"
        return [{
            "symbol": "BTCUSDT",
            "lastPrice": "65000",
            "priceChangePercent": "1.5",
            "quoteVolume": "123456789",
        }]

    monkeypatch.setattr(binance_provider, "_get", fake_get)
    rows = asyncio.run(binance_provider.spot_tickers())
    assert rows == [{
        "symbol": "BTCUSDT",
        "lastPrice": "65000",
        "price24hPcnt": 0.015,
        "turnover24h": "123456789",
    }]


def test_binance_klines_and_orderbook_use_public_spot_endpoints(monkeypatch):
    seen = []

    async def fake_get(base, path, params=None):
        seen.append((base, path, params))
        if path.endswith("/klines"):
            return [[1700000000000, "1", "2", "0.5", "1.5", "100"]]
        return {"bids": [["1", "10"]], "asks": [["2", "8"]], "lastUpdateId": 1}

    monkeypatch.setattr(binance_provider, "_get", fake_get)
    candles, book = asyncio.run(asyncio.gather(
        binance_provider.spot_klines("BTCUSDT", "5m", 40),
        binance_provider.spot_orderbook("BTCUSDT"),
    )) if False else (None, None)
    async def collect():
        return await asyncio.gather(
            binance_provider.spot_klines("BTCUSDT", "5m", 40),
            binance_provider.spot_orderbook("BTCUSDT"),
        )
    candles, book = asyncio.run(collect())
    assert candles[0][0] == 1700000000000
    assert book["b"] == [["1", "10"]]
    assert book["a"] == [["2", "8"]]
    assert {entry[1] for entry in seen} == {"/api/v3/klines", "/api/v3/depth"}


def test_binance_futures_endpoints_are_market_data_only(monkeypatch):
    seen = []

    async def fake_get(base, path, params=None):
        seen.append((base, path, params))
        if path.endswith("/ticker/24hr"):
            return [{"symbol": "ETHUSDT", "lastPrice": "3000", "priceChangePercent": "2", "quoteVolume": "500000"}]
        if path.endswith("/openInterest"):
            return {"symbol": "ETHUSDT", "openInterest": "123"}
        if path.endswith("/fundingRate"):
            return [{"symbol": "ETHUSDT", "fundingRate": "0.0001"}]
        if path.endswith("/klines"):
            return []
        return {"bids": [], "asks": []}

    monkeypatch.setattr(binance_provider, "_get", fake_get)
    async def collect():
        return await asyncio.gather(
            binance_provider.futures_tickers(),
            binance_provider.futures_klines("ETHUSDT"),
            binance_provider.futures_orderbook("ETHUSDT"),
            binance_provider.futures_open_interest("ETHUSDT"),
            binance_provider.futures_funding_rate("ETHUSDT"),
        )
    rows, _, _, oi, funding = asyncio.run(collect())
    assert rows[0]["symbol"] == "ETHUSDT"
    assert oi["openInterest"] == "123"
    assert funding[0]["fundingRate"] == "0.0001"
    assert all(base == binance_provider.FUTURES for base, _, _ in seen)
    assert all(not any(word in path.lower() for word in ("order", "trade")) for _, path, _ in seen)
