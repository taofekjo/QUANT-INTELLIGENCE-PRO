import asyncio
from app.external_sources import twelve_data_probe, mt5_bridge_probe

def test_twelve_data_reports_unconfigured_without_faking_health(monkeypatch):
    monkeypatch.delenv("TWELVE_DATA_API_KEY", raising=False)
    result=asyncio.run(twelve_data_probe())
    assert result["ok"] is False
    assert "not configured" in result["reason"]

def test_mt5_bridge_reports_missing_external_bridge(monkeypatch):
    monkeypatch.delenv("MT5_BRIDGE_URL", raising=False)
    result=asyncio.run(mt5_bridge_probe())
    assert result["ok"] is False
    assert "bridge required" in result["reason"]
