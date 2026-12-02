from app.provider_pair import combine_provider_results


def test_pair_is_active_only_when_both_primary_providers_are_usable():
    result = combine_provider_results(
        "smart-chart", "BTCUSDT", ("Binance", "Bybit"),
        [{"ready": True, "last_price": 100}, {"ready": True, "last_price": 101}],
    )
    assert result["status"] == "ACTIVE"
    assert result["provider_results"]["Binance"]["status"] == "ACTIVE"
    assert result["provider_results"]["Bybit"]["status"] == "ACTIVE"
    assert result["live_trading_enabled"] is False


def test_one_missing_exchange_degrades_the_whole_pair():
    result = combine_provider_results(
        "orderbook-radar", "BTCUSDT", ("Binance", "Bybit"),
        [{"ready": True}, RuntimeError("Bybit unavailable")],
    )
    assert result["status"] == "DEGRADED"
    assert result["provider_results"]["Bybit"]["status"] == "DEGRADED"


def test_empty_market_result_is_not_marked_active():
    result = combine_provider_results(
        "sonar", "BTCUSDT", ("Binance", "Bybit"),
        [{"count": 0, "results": []}, {"count": 2, "results": [{"symbol": "BTCUSDT"}]}],
    )
    assert result["status"] == "DEGRADED"


def test_provider_error_list_degrades_even_when_partial_results_exist():
    result = combine_provider_results(
        "market-filter", "BTCUSDT", ("Binance", "Bybit"),
        [
            {"count": 4, "results": [{"symbol": "BTCUSDT"}],
             "provider_errors": [{"provider": "Bybit", "error": "timeout"}]},
            {"count": 3, "results": [{"symbol": "BTCUSDT"}]},
        ],
    )
    assert result["status"] == "DEGRADED"
    assert result["provider_results"]["Binance"]["status"] == "DEGRADED"
