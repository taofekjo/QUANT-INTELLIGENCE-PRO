"""Pairwise health policy for primary exchange analysis."""

from __future__ import annotations

from typing import Any


def _usable(payload: Any, required_provider: str, shared_provider_errors: list[Any]) -> tuple[bool, str | None]:
    if not isinstance(payload, dict):
        return False, "Provider returned a non-object response"
    if payload.get("error"):
        return False, str(payload["error"])
    if payload.get("ready") is False:
        return False, str(payload.get("reason") or "Required market data is not ready")
    provider_errors = list(payload.get("provider_errors") or []) + list(shared_provider_errors)
    relevant_errors = []
    for item in provider_errors:
        if not isinstance(item, dict):
            relevant_errors.append(item)
            continue
        source = str(item.get("provider") or item.get("source") or "").lower()
        if required_provider.lower() in source:
            relevant_errors.append(item)
    if relevant_errors:
        return False, "Required provider error: " + str(relevant_errors)
    if "count" in payload and payload.get("count") == 0:
        return False, "No matching market data returned"
    for key in ("results", "patterns", "signals", "basket"):
        if key in payload and isinstance(payload[key], list) and not payload[key]:
            return False, f"No {key} returned"
    return True, None


def combine_provider_results(
    tool_id: str,
    symbol: str,
    provider_names: tuple[str, str],
    provider_results: list[Any] | tuple[Any, ...],
) -> dict[str, Any]:
    """Keep per-exchange results separate; never hide a missing primary provider."""
    exchanges: dict[str, Any] = {}
    shared_provider_errors = [
        item
        for result in provider_results
        if isinstance(result, dict)
        for item in (result.get("provider_errors") or [])
    ]
    for name, result in zip(provider_names, provider_results):
        if isinstance(result, BaseException):
            exchanges[name] = {
                "status": "DEGRADED",
                "error": f"{type(result).__name__}: {result}",
                "data": None,
            }
            continue
        usable, reason = _usable(result, name, shared_provider_errors)
        exchanges[name] = {
            "status": "ACTIVE" if usable else "DEGRADED",
            "error": reason,
            "data": result,
        }

    all_ready = len(exchanges) == len(provider_names) and all(
        item["status"] == "ACTIVE" for item in exchanges.values()
    )
    return {
        "tool_id": tool_id,
        "symbol": symbol,
        "providers_required": list(provider_names),
        "provider_results": exchanges,
        "status": "ACTIVE" if all_ready else "DEGRADED",
        "mode": "paper",
        "live_trading_enabled": False,
        "policy": "ACTIVE requires usable results from both Binance and Bybit.",
    }
