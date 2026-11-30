from app.main import app
from app.liquidations import normalize_liquidation_event

def test_pro_suite_routes_are_registered():
    paths = {route.path for route in app.routes}
    assert "/api/pro-tools" in paths
    assert "/api/pro-tools/{tool_id}" in paths
    assert "/api/derivatives/{symbol}" in paths
    assert "/api/liquidations" in paths
    assert "/api/paper/positions" in paths

def test_bybit_liquidation_message_normalization():
    event = normalize_liquidation_event(
        {"s": "BTCUSDT", "S": "Sell", "v": "0.5", "p": "95000", "T": 123456},
    )
    assert event["symbol"] == "BTCUSDT"
    assert event["side"] == "SELL"
    assert event["quantity"] == "0.5"
    assert event["price"] == "95000"
    assert event["event_time_ms"] == 123456


def test_public_tool_catalog_contains_all_legacy_and_added_tools():
    from app.pro_tools import PRO_TOOL_CATALOG
    ids = {tool["tool_id"] for tool in PRO_TOOL_CATALOG}
    assert len(ids) == 25
    assert {
        "vip-filter", "smart-chart", "smart-chart-alpha", "smart-chart-mtf",
        "mean-reversion", "coin-directory", "alpha-momentum", "smart-money",
        "spot-momentum", "volume-scanner", "market-report", "strategy-basket",
        "trade-signals", "futures-radar",
        "japanese-candles", "professional-filter", "orderbook-radar",
        "instant-analyzer", "zone-strength", "lagging-explosive",
        "trade-builder", "ascending-channel", "support-resistance",
        "quick-momentum", "confirmed-breakout",
    }.issubset(ids)
