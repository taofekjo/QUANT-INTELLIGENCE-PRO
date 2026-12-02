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
            {"count": 4, "results": [{"symbol": "BTCUSDT"}]},
            {"count": 3, "results": [{"symbol": "BTCUSDT"}],
             "provider_errors": [{"provider": "Bybit", "error": "timeout"}]},
        ],
    )
    assert result["status"] == "DEGRADED"
    assert result["provider_results"]["Bybit"]["status"] == "DEGRADED"
    assert result["provider_results"]["Binance"]["status"] == "ACTIVE"


def test_non_primary_provider_error_does_not_fail_primary_exchange():
    result = combine_provider_results(
        "volume-scanner", "BTCUSDT", ("Binance", "Bybit"),
        [
            {"count": 3, "results": [{"symbol": "BTCUSDT"}],
             "provider_errors": [{"provider": "OKX", "error": "timeout"}]},
            {"count": 2, "results": [{"symbol": "ETHUSDT"}],
             "provider_errors": [{"provider": "OKX", "error": "timeout"}]},
        ],
    )
    assert result["status"] == "ACTIVE"
    assert result["provider_results"]["Binance"]["status"] == "ACTIVE"
    assert result["provider_results"]["Bybit"]["status"] == "ACTIVE"


def test_binance_error_only_degrades_binance_side():
    result = combine_provider_results(
        "vip-filter", "BTCUSDT", ("Binance", "Bybit"),
        [
            {"count": 0, "results": [],
             "provider_errors": [{"provider": "Binance", "error": "timeout"}]},
            {"count": 2, "results": [{"symbol": "BTCUSDT"}],
             "provider_errors": [{"provider": "Binance", "error": "timeout"}]},
        ],
    )
    assert result["status"] == "DEGRADED"
    assert result["provider_results"]["Binance"]["status"] == "DEGRADED"
    assert result["provider_results"]["Bybit"]["status"] == "ACTIVE"


def test_optional_provider_errors_do_not_break_binance_bybit_primary_pair():
    from app.provider_pair import combine_provider_results
    result = combine_provider_results(
        "market-filter", "BTCUSDT", ("Binance", "Bybit"),
        [
            {"count": 2, "results": [{"symbol": "BTCUSDT"}],
             "provider_errors": [{"provider": "OKX", "error": "optional source unavailable"}]},
            {"count": 2, "results": [{"symbol": "BTCUSDT"}],
             "provider_errors": [{"provider": "OKX", "error": "optional source unavailable"}]},
        ],
    )
    assert result["status"] == "ACTIVE"


def test_required_provider_error_still_degrades_its_result():
    result = combine_provider_results(
        "market-filter", "BTCUSDT", ("Binance", "Bybit"),
        [
            {"count": 2, "results": [{"symbol": "BTCUSDT"}],
             "provider_errors": [{"provider": "Binance", "error": "timeout"}]},
            {"count": 2, "results": [{"symbol": "BTCUSDT"}]},
        ],
    )
    assert result["status"] == "DEGRADED"
    assert result["provider_results"]["Binance"]["status"] == "DEGRADED"


def test_runtime_provider_error_filter_is_exchange_specific():
    errors = [
        {"provider": "Binance", "error": "HTTP 403"},
        {"provider": "OKX", "error": "timeout"},
    ]
    binance_errors = [x for x in errors if "binance" in str(x.get("provider", "")).lower()]
    bybit_errors = [x for x in errors if "bybit" in str(x.get("provider", "")).lower()]
    assert len(binance_errors) == 1
    assert bybit_errors == []
