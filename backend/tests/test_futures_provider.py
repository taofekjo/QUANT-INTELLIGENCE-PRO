import pytest

from app import providers
from app.scanner import scan_bybit


@pytest.mark.asyncio
async def test_bybit_candles_and_orderbook_accept_linear_category(monkeypatch):
    seen = []

    async def fake_get(url, params):
        seen.append((url, params))
        if url.endswith("/kline"):
            return {"retCode": 0, "result": {"list": [["1700000000000", "1", "2", "0.5", "1.5", "100"]]}}
        return {"retCode": 0, "result": {"b": [["1", "10"]], "a": [["2", "8"]]}}

    monkeypatch.setattr(providers, "_get", fake_get)
    await providers.bybit_klines("BTCUSDT", category="linear")
    await providers.bybit_orderbook("BTCUSDT", category="linear")

    assert seen[0][1]["category"] == "linear"
    assert seen[1][1]["category"] == "linear"


def test_linear_ticker_shape_is_accepted_by_scanner():
    rows = [{
        "symbol": "BTCUSDT",
        "lastPrice": "65000",
        "price24hPcnt": "0.015",
        "turnover24h": "100000000",
    }]
    result = scan_bybit(rows)
    assert len(result) == 1
    assert result[0].symbol == "BTCUSDT"
    assert result[0].last_price == 65000
    assert result[0].provider == "Bybit"
