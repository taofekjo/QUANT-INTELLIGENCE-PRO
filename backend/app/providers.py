import asyncio
import httpx
from typing import Any

TIMEOUT = 12.0
MAX_ATTEMPTS = 3
BYBIT = "https://api.bybit.com"
OKX = "https://www.okx.com"

async def _get(url: str, params: dict) -> dict:
    """Bounded retry for transient exchange/network failures; never retries API business errors."""
    last_error = None
    for attempt in range(MAX_ATTEMPTS):
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(TIMEOUT, connect=5.0),
                headers={"User-Agent": "QUANT-INTELLIGENCE-PRO/0.4"},
                follow_redirects=True,
            ) as client:
                response = await client.get(url, params=params)
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise RuntimeError("Exchange returned a non-object JSON payload")
                return payload
        except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
            last_error = exc
            retryable = not isinstance(exc, httpx.HTTPStatusError) or (
                exc.response.status_code == 429 or exc.response.status_code >= 500
            )
            if not retryable or attempt + 1 >= MAX_ATTEMPTS:
                raise
            await asyncio.sleep(0.35 * (2 ** attempt))
    raise RuntimeError(f"Exchange request failed after retries: {last_error}")

async def bybit_tickers(category: str = "spot") -> list[dict[str, Any]]:
    payload = await _get(f"{BYBIT}/v5/market/tickers", {"category": category})
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit API error: {payload.get('retMsg', 'unknown')}")
    return payload.get("result", {}).get("list", [])

async def okx_tickers(inst_type: str = "SPOT") -> list[dict[str, Any]]:
    payload = await _get(f"{OKX}/api/v5/market/tickers", {"instType": inst_type})
    if payload.get("code") != "0":
        raise RuntimeError(f"OKX API error: {payload.get('msg', 'unknown')}")
    return payload.get("data", [])

async def bybit_klines(symbol: str, interval: str = "5", limit: int = 80, category: str = "spot") -> list[list]:
    payload = await _get(f"{BYBIT}/v5/market/kline",
                         {"category": category, "symbol": symbol, "interval": interval, "limit": limit})
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit kline error: {payload.get('retMsg', 'unknown')}")
    return list(reversed(payload.get("result", {}).get("list", [])))

async def okx_candles(inst_id: str, bar: str = "5m", limit: int = 80) -> list[list]:
    payload = await _get(f"{OKX}/api/v5/market/candles",
                         {"instId": inst_id, "bar": bar, "limit": str(limit)})
    if payload.get("code") != "0":
        raise RuntimeError(f"OKX candle error: {payload.get('msg', 'unknown')}")
    return list(reversed(payload.get("data", [])))

async def bybit_orderbook(symbol: str, limit: int = 50, category: str = "spot") -> dict:
    payload = await _get(f"{BYBIT}/v5/market/orderbook",
                         {"category": category, "symbol": symbol, "limit": limit})
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit orderbook error: {payload.get('retMsg', 'unknown')}")
    return payload.get("result", {})

async def okx_orderbook(inst_id: str, depth: int = 50) -> dict:
    payload = await _get(f"{OKX}/api/v5/market/books",
                         {"instId": inst_id, "sz": str(depth)})
    if payload.get("code") != "0":
        raise RuntimeError(f"OKX orderbook error: {payload.get('msg', 'unknown')}")
    return (payload.get("data") or [{}])[0]

async def bybit_linear_tickers() -> list[dict[str, Any]]:
    payload = await _get(f"{BYBIT}/v5/market/tickers", {"category": "linear"})
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit linear ticker error: {payload.get('retMsg', 'unknown')}")
    return payload.get("result", {}).get("list", [])

async def okx_swap_tickers() -> list[dict[str, Any]]:
    payload = await _get(f"{OKX}/api/v5/market/tickers", {"instType": "SWAP"})
    if payload.get("code") != "0":
        raise RuntimeError(f"OKX swap ticker error: {payload.get('msg', 'unknown')}")
    return payload.get("data", [])

async def bybit_recent_trades(symbol: str, category: str = "spot", limit: int = 100) -> list[dict[str, Any]]:
    payload = await _get(f"{BYBIT}/v5/market/recent-trade",
                         {"category": category, "symbol": symbol, "limit": min(max(limit, 1), 1000)})
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit recent trades error: {payload.get('retMsg', 'unknown')}")
    return payload.get("result", {}).get("list", [])

async def okx_recent_trades(inst_id: str, limit: int = 100) -> list[dict[str, Any]]:
    payload = await _get(f"{OKX}/api/v5/market/trades",
                         {"instId": inst_id, "limit": str(min(max(limit, 1), 500))})
    if payload.get("code") != "0":
        raise RuntimeError(f"OKX recent trades error: {payload.get('msg', 'unknown')}")
    return payload.get("data", [])

async def bybit_open_interest(symbol: str, interval_time: str = "5min", limit: int = 50) -> list[dict[str, Any]]:
    payload = await _get(f"{BYBIT}/v5/market/open-interest",
                         {"category": "linear", "symbol": symbol, "intervalTime": interval_time,
                          "limit": min(max(limit, 1), 200)})
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit open interest error: {payload.get('retMsg', 'unknown')}")
    return payload.get("result", {}).get("list", [])

async def bybit_funding_history(symbol: str, limit: int = 20) -> list[dict[str, Any]]:
    payload = await _get(f"{BYBIT}/v5/market/funding/history",
                         {"category": "linear", "symbol": symbol, "limit": min(max(limit, 1), 200)})
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit funding history error: {payload.get('retMsg', 'unknown')}")
    return payload.get("result", {}).get("list", [])

async def okx_funding_rate(inst_id: str) -> dict[str, Any]:
    payload = await _get(f"{OKX}/api/v5/public/funding-rate", {"instId": inst_id})
    if payload.get("code") != "0":
        raise RuntimeError(f"OKX funding rate error: {payload.get('msg', 'unknown')}")
    return (payload.get("data") or [{}])[0]

async def okx_open_interest(inst_id: str) -> dict[str, Any]:
    payload = await _get(f"{OKX}/api/v5/public/open-interest", {"instType": "SWAP", "instId": inst_id})
    if payload.get("code") != "0":
        raise RuntimeError(f"OKX open interest error: {payload.get('msg', 'unknown')}")
    return (payload.get("data") or [{}])[0]
