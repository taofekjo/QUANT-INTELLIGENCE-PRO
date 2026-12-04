from app.analysis_engines_156 import ENGINE_156_CATALOG, run_156_engines


def test_catalog_contains_156_unique_engine_definitions():
    ids = [item.engine_id for item in ENGINE_156_CATALOG]
    assert len(ids) == 156
    assert len(set(ids)) == 156
    assert len({item.family for item in ENGINE_156_CATALOG}) == 12


def test_missing_paired_provider_data_never_fabricates_active_results():
    result = run_156_engines({})
    assert result["engine_count"] == 156
    assert result["tested_count"] == 156
    assert result["active_count"] == 0
    assert result["degraded_count"] == 156
    assert result["mode"] == "paper"
    assert result["live_trading_enabled"] is False



def test_long_window_acceleration_requires_two_complete_windows():
    from app.analysis_engines_156 import EngineSpec, _calc

    candles = [
        {"open": 100 + i, "high": 101 + i, "low": 99 + i,
         "close": 100 + i, "volume": 1000 + i}
        for i in range(120)
    ]
    data = {
        "binance": {"candles": candles},
        "bybit": {"candles": candles},
    }
    spec = EngineSpec(
        engine_id="test-acceleration-80",
        name="Acceleration 80",
        family="momentum_acceleration",
        window=80,
        required="candles",
    )
    try:
        _calc(spec, data)
    except ValueError as exc:
        assert "فترتين كاملتين" in str(exc)
    else:
        raise AssertionError("Acceleration must not silently substitute zero for missing history")
