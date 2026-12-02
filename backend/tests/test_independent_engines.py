from math import sin
import pytest

from app.independent_engines import ENGINE_CATALOG, run_independent_engines


def candles(n=120):
    rows=[]
    price=100.0
    for i in range(n):
        drift=0.12 + 0.35*sin(i/5)
        open_price=price
        close=price+drift
        high=max(open_price,close)+0.25+0.05*sin(i)
        low=min(open_price,close)-0.2
        rows.append({"open":open_price,"high":high,"low":low,"close":close,
                     "volume":1000+150*sin(i/3)+i*2})
        price=close
    return rows


def test_catalog_contains_35_unique_engines_and_implementations():
    ids=[x["engine_id"] for x in ENGINE_CATALOG]
    results=run_independent_engines(candles())
    assert len(ids)==35
    assert len(set(ids))==35
    assert len(results)==35
    assert len({x["engine_id"] for x in results})==35


def test_each_engine_returns_a_structured_result():
    for result in run_independent_engines(candles()):
        assert result["status"]
        assert 0 <= result["score"] <= 100
        assert isinstance(result["metrics"],dict)
        assert result["explanation"]


def test_derivatives_engines_do_not_fabricate_missing_data():
    results=run_independent_engines(candles())
    by_id={x["engine_id"]:x for x in results}
    assert by_id["funding_context_placeholder"]["status"]=="DATA_REQUIRED"
    assert by_id["oi_price_context_placeholder"]["status"]=="DATA_REQUIRED"


def test_insufficient_history_is_not_ready_not_a_false_signal():
    results=run_independent_engines(candles(15))
    assert all(x["status"]=="NOT_READY" for x in results)


def test_single_engine_execution_and_unknown_id():
    result=run_independent_engines(candles(), "wick_rejection")
    assert len(result)==1
    assert result[0]["engine_id"]=="wick_rejection"
    with pytest.raises(KeyError):
        run_independent_engines(candles(), "not-an-engine")


def test_invalid_ohlcv_is_rejected():
    bad=candles()
    bad[-1]["close"]=-1
    with pytest.raises(ValueError):
        run_independent_engines(bad)
