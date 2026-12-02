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
