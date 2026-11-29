import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from .config import settings
from .providers import (bybit_tickers, okx_tickers, bybit_klines, okx_candles,
                        bybit_orderbook, okx_orderbook)
from .scanner import scan_bybit, scan_okx, enrich_opportunity
from .engines import engine_registry

app = FastAPI(title=settings.app_name, version="0.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.get("/")
async def root():
    frontend_index = Path(__file__).resolve().parents[2] / "frontend_dist" / "index.html"
    if frontend_index.exists():
        return FileResponse(frontend_index)
    return {"name":settings.app_name,"version":"0.2.0","mode":"paper","live_trading_enabled":False}

@app.get("/api/health")
async def health():
    return {"status":"ok","mode":"paper","live_trading_enabled":False}

@app.get("/api/engines")
async def engines():
    return await engine_registry()

async def _enrich(item, provider):
    try:
        if provider == "Bybit":
            candles, book = await asyncio.gather(bybit_klines(item.symbol), bybit_orderbook(item.symbol))
            return enrich_opportunity(item, candles, book, "bybit")
        inst = item.symbol.replace("-", "")
        candles, book = await asyncio.gather(okx_candles(item.symbol), okx_orderbook(item.symbol))
        return enrich_opportunity(item, candles, book, "okx")
    except Exception as exc:
        item.risk_note = f"تعذر استكمال تحليل الشموع/الدفتر: {type(exc).__name__}: {exc}"
        item.phase = "DATA_INCOMPLETE"
        item.score = min(item.score, 20)
        return item

@app.get("/api/opportunities")
async def opportunities():
    results, errors = [], []
    try: results.extend(scan_bybit(await bybit_tickers()))
    except Exception as exc: errors.append({"provider":"Bybit","error":f"{type(exc).__name__}: {exc}"})
    try: results.extend(scan_okx(await okx_tickers()))
    except Exception as exc: errors.append({"provider":"OKX","error":f"{type(exc).__name__}: {exc}"})
    best = {}
    for item in results:
        key = item.symbol.replace("-", "")
        if key not in best or item.score > best[key].score: best[key] = item
    candidates = sorted(best.values(),key=lambda x:x.score,reverse=True)[:25]
    semaphore = asyncio.Semaphore(6)
    async def guarded(item):
        async with semaphore: return await _enrich(item,item.provider)
    enriched = await asyncio.gather(*(guarded(x) for x in candidates))
    ordered = sorted(enriched,key=lambda x:x.score,reverse=True)
    return {"mode":"paper","live_trading_enabled":False,"count":len(ordered),
            "opportunities":ordered,"provider_errors":errors,
            "analysis_note":"تحليل مرشحين محدود إلى 25 رمزاً في كل تحديث لتقليل ضغط واجهات المزودين."}


# In production the React build is copied into /app/frontend_dist.
# API routes are registered before the static mount so /api remains authoritative.
_frontend = Path(__file__).resolve().parents[2] / "frontend_dist"
if _frontend.exists():
    app.mount("/", StaticFiles(directory=str(_frontend), html=True), name="frontend")
