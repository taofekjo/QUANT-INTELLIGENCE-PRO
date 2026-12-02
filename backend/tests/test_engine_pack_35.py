from app.engine_pack_35 import ENGINE_CATALOG, run_engine_pack

def candles(n=120):
    rows=[]
    price=100.0
    for i in range(n):
        price *= 1 + (0.001 if i % 7 else -0.0003)
        rows.append({"open":price*.999,"high":price*1.004,"low":price*.996,
                     "close":price,"volume":1000+i*3})
    return rows

def test_catalog_has_35_distinct_algorithms():
    ids=[x["engine_id"] for x in ENGINE_CATALOG]
    assert len(ids)==35
    assert len(set(ids))==35
    assert all(x["independent_algorithm"] for x in ENGINE_CATALOG)

def test_engine_pack_runs_on_realistic_candle_shape_without_live_trading():
    result=run_engine_pack(candles())
    assert result["count"]==35
    assert len(result["engines"])==35
    assert result["live_trading_enabled"] is False
    assert result["mode"]=="paper"
    assert result["active_count"]>=30
    assert any(x["engine_id"]=="rsi-regime" and "rsi14" in x["result"] for x in result["engines"])

def test_engine_pack_rejects_insufficient_candles():
    try:
        run_engine_pack(candles(20))
    except ValueError as exc:
        assert "30" in str(exc)
    else:
        raise AssertionError("insufficient candles must not produce fabricated engine output")
