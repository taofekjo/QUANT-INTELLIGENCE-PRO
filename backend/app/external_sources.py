"""Optional external market-data connectors. A source is ACTIVE only after a real probe."""
from __future__ import annotations
import os
import httpx

async def twelve_data_probe() -> dict:
    key=os.getenv("TWELVE_DATA_API_KEY","").strip()
    if not key:
        return {"ok":False,"provider":"Twelve Data","reason":"TWELVE_DATA_API_KEY is not configured"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0,connect=4.0)) as client:
            r=await client.get("https://api.twelvedata.com/quote",params={"symbol":"AAPL","apikey":key})
            r.raise_for_status()
            data=r.json()
        if data.get("status")=="error" or not data.get("close"):
            return {"ok":False,"provider":"Twelve Data","reason":str(data.get("message") or "Quote payload missing close")}
        return {"ok":True,"provider":"Twelve Data","symbol":"AAPL","price":data.get("close")}
    except Exception as exc:
        return {"ok":False,"provider":"Twelve Data","reason":f"{type(exc).__name__}: {exc}"}

async def mt5_bridge_probe() -> dict:
    base=os.getenv("MT5_BRIDGE_URL","").strip().rstrip("/")
    if not base:
        return {"ok":False,"provider":"MT5 Bridge","reason":"MT5_BRIDGE_URL is not configured; external Windows/VPS bridge required"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(5.0,connect=3.0)) as client:
            r=await client.get(base+"/health")
            r.raise_for_status()
            data=r.json()
        if not isinstance(data,dict) or data.get("status") not in {"ok","healthy","connected"}:
            return {"ok":False,"provider":"MT5 Bridge","reason":"Bridge health response did not confirm a connected terminal","response":data}
        return {"ok":True,"provider":"MT5 Bridge","terminal":data}
    except Exception as exc:
        return {"ok":False,"provider":"MT5 Bridge","reason":f"{type(exc).__name__}: {exc}"}
