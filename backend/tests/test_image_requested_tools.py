from app.pro_tools import PRO_TOOL_CATALOG


def test_image_requested_tools_are_registered():
    ids = {item["tool_id"] for item in PRO_TOOL_CATALOG}
    assert {
        "japanese-candles",
        "professional-filter",
        "orderbook-radar",
        "instant-analyzer",
        "zone-strength",
        "lagging-explosive",
        "trade-builder",
        "ascending-channel",
        "support-resistance",
        "quick-momentum",
        "confirmed-breakout",
        "market-report",
    }.issubset(ids)
    assert len(ids) == len(PRO_TOOL_CATALOG)
