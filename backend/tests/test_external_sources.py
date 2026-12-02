import pytest
from app.external_sources import twelve_data_probe, mt5_bridge_probe

@pytest.mark.asyncio
async def test_twelve_data_reports_unconfigured_without_faking_health(monkeypatch):
    monkeypatch.delenv("TWELVE_DATA_API_KEY", raising=False)
    result=await twelve_data_probe()
    assert result["ok"] is False
    assert "not configured" in result["reason"]

@pytest.mark.asyncio
async def test_mt5_bridge_reports_missing_external_bridge(monkeypatch):
    monkeypatch.delenv("MT5_BRIDGE_URL", raising=False)
    result=await mt5_bridge_probe()
    assert result["ok"] is False
    assert "bridge required" in result["reason"]
