"""Public Binance Spot and USD-M Futures market-data adapter (no trading endpoints)."""
import asyncio
from typing import Any

import httpx

SPOT = "https://api.binance.com"
SPOT_HOSTS = (SPOT, "https://data-api.binance.vision", "https://api1.binance.com", "https://api2.binance.com", "https://api3.binance.com")
FUTURES = "https://fapi.binance.com"
FUTURES_HOSTS = (FUTURES, "https://fapi1.binance.com", "https://fapi2.binance.com", "https://fapi3.binance.com")
TIMEOUT = 12.0
MAX_ATTEMPTS = 3


async def _get(base: str | tuple[str, ...], path: str, params: dict | None = None) -> Any:
    """GET public market data with bounded retries and Binance host failover.

    HTTP 418 is an IP-level ban response: do not hammer the same host with
    retries. Move immediately to another documented Binance API hostname.
    """
    hosts = tuple(base) if isinstance(base, (tuple, list)) else (str(base),)
    last_error = None
    for host_index, host in enumerate(hosts):
        for attempt in range(MAX_ATTEMPTS):
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(TIMEOUT, connect=5.0),
                    headers={"User-Agent": "QUANT-INTELLIGENCE-PRO/0.5"},
                    follow_redirects=True,
                ) as client:
                    response = await client.get(f"{host}{path}", params=params or {})
                    if response.status_code == 418:
                        last_error = httpx.HTTPStatusError(
                            f"Binance host returned HTTP 418; rotating endpoint ({host_index + 1}/{len(hosts)})",
                            request=response.request, response=response,
                        )
                        break
                    if response.status_code == 429 or response.status_code >= 500:
                        response.raise_for_status()
                    response.raise_for_status()
                    return response.json()
            except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if isinstance(exc, httpx.HTTPStatusError):
                    status = exc.response.status_code
                    if status == 418:
                        break
                    retryable = status == 429 or status >= 500
                else:
                    retryable = True
                if not retryable or attempt + 1 >= MAX_ATTEMPTS:
                    break
                await asyncio.sleep(0.35 * (2 ** attempt))
    raise RuntimeError(
        f"Binance public API unavailable across {len(hosts)} endpoints for {path}: {last_error}"
    )


async def _get_any(hosts: tuple[str, ...], path: str, params: dict | None = None) -> Any:
    """Try Binance public host aliases one by one; 418 immediately advances."""
    last_error = None
    for host in hosts:
        try:
            return await _get(host, path, params)
        except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.NetworkError, RuntimeError) as exc:
            last_error = exc
            if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code not in (418, 429) and exc.response.status_code < 500:
                raise
    raise RuntimeError(f"All Binance public-data hosts failed for {path}; HTTP 418 or provider error: {last_error}")


def _ticker(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": row.get("symbol"),
        "lastPrice": row.get("lastPrice"),
        "price24hPcnt": float(row.get("priceChangePercent") or 0) / 100,
        "turnover24h": row.get("quoteVolume"),
    }


async def spot_tickers() -> list[dict[str, Any]]:
    rows = await _get_any(SPOT_HOSTS, "/api/v3/ticker/24hr")
    return [_ticker(row) for row in rows if isinstance(row, dict)]


async def spot_klines(symbol: str, interval: str = "5m", limit: int = 80) -> list[list]:
    rows = await _get_any(SPOT_HOSTS, "/api/v3/klines", {
        "symbol": symbol.replace("-", "").upper(), "interval": interval,
        "limit": min(max(int(limit), 1), 1000),
    })
    return rows if isinstance(rows, list) else []


async def spot_orderbook(symbol: str, limit: int = 100) -> dict[str, Any]:
    data = await _get_any(SPOT_HOSTS, "/api/v3/depth", {
        "symbol": symbol.replace("-", "").upper(),
        "limit": min(max(int(limit), 5), 5000),
    })
    return {"b": data.get("bids", []), "a": data.get("asks", []), "lastUpdateId": data.get("lastUpdateId")}


async def futures_tickers() -> list[dict[str, Any]]:
    rows = await _get_any(FUTURES_HOSTS, "/fapi/v1/ticker/24hr")
    return [_ticker(row) for row in rows if isinstance(row, dict)]


async def futures_klines(symbol: str, interval: str = "5m", limit: int = 100) -> list[list]:
    rows = await _get_any(FUTURES_HOSTS, "/fapi/v1/klines", {
        "symbol": symbol.replace("-", "").upper(), "interval": interval,
        "limit": min(max(int(limit), 1), 1500),
    })
    return rows if isinstance(rows, list) else []


async def futures_orderbook(symbol: str, limit: int = 100) -> dict[str, Any]:
    data = await _get_any(FUTURES_HOSTS, "/fapi/v1/depth", {
        "symbol": symbol.replace("-", "").upper(),
        "limit": min(max(int(limit), 5), 1000),
    })
    return {"b": data.get("bids", []), "a": data.get("asks", []), "lastUpdateId": data.get("lastUpdateId")}


async def futures_open_interest(symbol: str) -> dict[str, Any]:
    return await _get_any(FUTURES_HOSTS, "/fapi/v1/openInterest", {"symbol": symbol.replace("-", "").upper()})


async def futures_funding_rate(symbol: str, limit: int = 20) -> list[dict[str, Any]]:
    rows = await _get_any(FUTURES_HOSTS, "/fapi/v1/fundingRate", {
        "symbol": symbol.replace("-", "").upper(), "limit": min(max(int(limit), 1), 1000),
    })
    return rows if isinstance(rows, list) else []
