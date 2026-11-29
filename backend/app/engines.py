from .providers import bybit_tickers, okx_tickers

async def engine_registry():
    specs = [
        ("market_bybit","Bybit Public Market Data","Bybit"),
        ("market_okx","OKX Public Market Data","OKX"),
        ("candles_orderbook","Candles & Order Book","Bybit/OKX"),
        ("pre_breakout","Pre-Breakout Analysis","OHLCV + order book"),
        ("derivatives","Derivatives Intelligence",None),
        ("liquidations","Liquidation Radar",None),
        ("news","News & Catalyst Engine",None),
        ("mt5","MetaTrader 5 Bridge",None),
        ("paper_risk","Paper Risk Simulator","Internal"),
    ]
    states=[]
    for eid,name,provider in specs:
        status,reason="BUILDING","لم يكتمل التنفيذ والاختبار"
        try:
            if eid=="market_bybit":
                await bybit_tickers(); status,reason="ACTIVE","نجح فحص بيانات السوق العامة"
            elif eid=="market_okx":
                await okx_tickers(); status,reason="ACTIVE","نجح فحص بيانات السوق العامة"
            elif eid in ("candles_orderbook","pre_breakout"):
                status,reason="DEGRADED","الكود مدمج؛ يلزم نجاح اختبار حي لشموع ودفتر كل رمز"
            elif eid=="mt5":
                status,reason="DISABLED","جسر MT5 غير مدمج"
            elif eid=="paper_risk":
                status,reason="BUILDING","محاكاة المخاطر غير مكتملة"
        except Exception as exc:
            status,reason="DEGRADED",f"فشل فحص المصدر: {type(exc).__name__}: {exc}"
        states.append({"engine_id":eid,"name":name,"status":status,"reason":reason,"provider":provider})
    return states
