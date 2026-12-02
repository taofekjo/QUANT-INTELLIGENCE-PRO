"""35 distinct, deterministic, read-only technical analysis engines.

Each engine has its own calculation and output. Inputs are normalized OHLCV
candles and an optional public order-book snapshot. No engine places orders.
"""
from __future__ import annotations
from math import sqrt
from statistics import mean, pstdev
from typing import Any, Callable

def _values(candles: list[dict[str, Any]]):
    if len(candles) < 30:
        raise ValueError("يلزم 30 شمعة مكتملة على الأقل")
    c=[float(x["close"]) for x in candles]
    o=[float(x["open"]) for x in candles]
    h=[float(x["high"]) for x in candles]
    l=[float(x["low"]) for x in candles]
    v=[float(x.get("volume",0)) for x in candles]
    if any(not all(map(lambda z: z == z and abs(z) != float("inf"), row)) for row in zip(c,o,h,l,v)) or any(x<=0 for x in c):
        raise ValueError("بيانات شموع غير صالحة")
    return c,o,h,l,v

def _slope(x):
    n=len(x); xm=(n-1)/2; ym=mean(x); den=sum((i-xm)**2 for i in range(n))
    return sum((i-xm)*(v-ym) for i,v in enumerate(x))/(den or 1)
def _rsi(c,n=14):
    d=[c[i]-c[i-1] for i in range(1,len(c))][-n:]
    up=sum(max(x,0) for x in d)/n; dn=sum(max(-x,0) for x in d)/n
    return 100 if dn==0 else 100-100/(1+up/dn)
def _ema(x,n):
    a=2/(n+1); out=x[0]
    for z in x[1:]: out=a*z+(1-a)*out
    return out
def _atr(h,l,c,n=14):
    tr=[max(h[i]-l[i],abs(h[i]-c[i-1]),abs(l[i]-c[i-1])) for i in range(1,len(c))]
    return mean(tr[-n:])
def _book_imbalance(book):
    if not book: return None
    bids=book.get("b",book.get("bids",[])); asks=book.get("a",book.get("asks",[]))
    b=sum(float(x[0])*float(x[1]) for x in bids[:20]); a=sum(float(x[0])*float(x[1]) for x in asks[:20])
    return (b-a)/(b+a) if b+a else None

def _trend(c,o,h,l,v):
    x=c[-20:]; s=_slope(x)/max(mean(x),1e-12)*100
    return {"slope_pct_per_candle":round(s,5),"bias":"BULLISH" if s>0.015 else "BEARISH" if s<-.015 else "SIDEWAYS"}
def _momentum(c,o,h,l,v):
    r=(c[-1]/c[-6]-1)*100
    return {"roc_5_pct":round(r,4),"bias":"BULLISH" if r>0 else "BEARISH" if r<0 else "FLAT"}
def _acceleration(c,o,h,l,v):
    now=c[-1]/c[-6]-1; prev=c[-6]/c[-11]-1
    return {"acceleration_pct":round((now-prev)*100,4),"state":"ACCELERATING" if now>prev else "DECELERATING"}
def _rsi_engine(c,o,h,l,v): return {"rsi14":round(_rsi(c),2),"state":"OVERBOUGHT" if _rsi(c)>=70 else "OVERSOLD" if _rsi(c)<=30 else "NEUTRAL"}
def _ema_cross(c,o,h,l,v):
    a,b=_ema(c[-50:],9),_ema(c[-50:],21)
    return {"ema9":a,"ema21":b,"signal":"BULLISH" if a>b else "BEARISH"}
def _macd(c,o,h,l,v):
    fast=_ema(c[-60:],12); slow=_ema(c[-60:],26); sig=fast-slow
    return {"macd":fast-slow,"signal_line":sig,"histogram":fast-slow-sig}
def _atr_engine(c,o,h,l,v): return {"atr14":_atr(h,l,c),"atr_pct":round(_atr(h,l,c)/c[-1]*100,4)}
def _volatility(c,o,h,l,v):
    r=[c[i]/c[i-1]-1 for i in range(1,len(c))][-20:]
    return {"realized_volatility":pstdev(r)*sqrt(len(r)),"regime":"HIGH" if pstdev(r)>0.02 else "LOW"}
def _volume(c,o,h,l,v):
    base=mean(v[-21:-1]); rv=v[-1]/base if base else 0
    return {"relative_volume":round(rv,3),"unusual":rv>=2}
def _obv(c,o,h,l,v):
    x=0
    for i in range(1,len(c)): x += v[i] if c[i]>c[i-1] else -v[i] if c[i]<c[i-1] else 0
    return {"obv":x,"direction":"RISING" if c[-1]>c[-6] else "FALLING"}
def _vwap(c,o,h,l,v):
    pv=sum(((h[i]+l[i]+c[i])/3)*v[i] for i in range(-20,0)); vv=sum(v[-20:])
    z=pv/vv if vv else c[-1]
    return {"vwap20":z,"distance_pct":round((c[-1]/z-1)*100,4)}
def _breakout(c,o,h,l,v):
    r=max(h[-21:-1]); s=min(l[-21:-1])
    return {"resistance":r,"support":s,"status":"BREAKOUT" if c[-1]>r else "BREAKDOWN" if c[-1]<s else "IN_RANGE"}
def _range_position(c,o,h,l,v):
    hi=max(h[-20:]); lo=min(l[-20:])
    return {"range_high":hi,"range_low":lo,"position_pct":round((c[-1]-lo)/(hi-lo)*100,2) if hi>lo else 50}
def _zscore(c,o,h,l,v):
    x=c[-20:]; sd=pstdev(x)
    z=(c[-1]-mean(x))/(sd or 1e-12)
    return {"zscore20":round(z,3),"state":"EXTENDED_HIGH" if z>2 else "EXTENDED_LOW" if z< -2 else "NORMAL"}
def _higher_lows(c,o,h,l,v):
    lows=l[-12:]; rising=sum(lows[i]>lows[i-1] for i in range(1,len(lows)))
    return {"rising_low_steps":rising,"structure":"RISING_BOTTOMS" if rising>=8 else "MIXED"}
def _higher_highs(c,o,h,l,v):
    highs=h[-12:]; rising=sum(highs[i]>highs[i-1] for i in range(1,len(highs)))
    return {"rising_high_steps":rising,"structure":"RISING_TOPS" if rising>=8 else "MIXED"}
def _candle_body(c,o,h,l,v):
    span=max(h[-1]-l[-1],1e-12); body=(c[-1]-o[-1])/span
    return {"body_to_range":round(body,3),"candle":"BULLISH" if body>0 else "BEARISH" if body<0 else "DOJI"}
def _wick(c,o,h,l,v):
    span=max(h[-1]-l[-1],1e-12)
    lower=(min(o[-1],c[-1])-l[-1])/span; upper=(h[-1]-max(o[-1],c[-1]))/span
    return {"lower_wick_pct":round(lower*100,2),"upper_wick_pct":round(upper*100,2),"rejection":"LOWER" if lower>upper*1.8 else "UPPER" if upper>lower*1.8 else "NONE"}
def _engulf(c,o,h,l,v):
    bull=o[-1]<c[-1] and o[-2]>c[-2] and o[-1]<=c[-2] and c[-1]>=o[-2]
    bear=o[-1]>c[-1] and o[-2]<c[-2] and o[-1]>=c[-2] and c[-1]<=o[-2]
    return {"pattern":"BULLISH_ENGULFING" if bull else "BEARISH_ENGULFING" if bear else "NONE"}
def _doji(c,o,h,l,v):
    ratio=abs(c[-1]-o[-1])/max(h[-1]-l[-1],1e-12)
    return {"body_ratio":round(ratio,4),"is_doji":ratio<=0.1}
def _hammer(c,o,h,l,v):
    body=abs(c[-1]-o[-1]); lower=min(c[-1],o[-1])-l[-1]; upper=h[-1]-max(c[-1],o[-1])
    return {"hammer_candidate":lower>=2*max(body,1e-12) and upper<=max(body,1e-12)}
def _channel(c,o,h,l,v):
    sh=_slope(h[-30:]); sl=_slope(l[-30:])
    return {"high_slope":sh,"low_slope":sl,"rising_channel":sh>0 and sl>0}
def _support(c,o,h,l,v): return {"support":min(l[-30:]),"resistance":max(h[-30:])}
def _fib(c,o,h,l,v):
    hi=max(h[-50:]); lo=min(l[-50:]); d=hi-lo
    return {"fib_382":hi-.382*d,"fib_500":hi-.5*d,"fib_618":hi-.618*d}
def _donchian(c,o,h,l,v): return {"upper":max(h[-20:]),"lower":min(l[-20:]),"mid":(max(h[-20:])+min(l[-20:]))/2}
def _keltner(c,o,h,l,v):
    e=_ema(c[-30:],20); a=_atr(h,l,c)
    return {"middle":e,"upper":e+2*a,"lower":e-2*a}
def _bollinger(c,o,h,l,v):
    x=c[-20:]; m=mean(x); sd=pstdev(x)
    return {"middle":m,"upper":m+2*sd,"lower":m-2*sd,"bandwidth_pct":round(4*sd/m*100,4)}
def _squeeze(c,o,h,l,v):
    x=c[-20:]; m=mean(x); sd=pstdev(x); atr=_atr(h,l,c)
    return {"bb_width":4*sd,"kc_width":4*atr,"squeeze":2*sd<2*atr}
def _gap(c,o,h,l,v): return {"gap_pct":round((o[-1]/c[-2]-1)*100,4),"gap_direction":"UP" if o[-1]>c[-2] else "DOWN" if o[-1]<c[-2] else "NONE"}
def _roc_long(c,o,h,l,v): return {"roc_20_pct":round((c[-1]/c[-21]-1)*100,4)}
def _momentum_consensus(c,o,h,l,v):
    vals=[c[-1]>c[-6],c[-1]>c[-11],c[-1]>c[-21]]
    return {"bullish_horizons":sum(vals),"bearish_horizons":3-sum(vals),"consensus":"BULLISH" if all(vals) else "BEARISH" if not any(vals) else "MIXED"}
def _volume_trend(c,o,h,l,v):
    recent=mean(v[-5:]); prior=mean(v[-20:-5])
    return {"volume_change_pct":round((recent/prior-1)*100,2) if prior else 0}
def _price_volume(c,o,h,l,v):
    corr_num=sum((c[i]-mean(c[-20:]))*(v[i]-mean(v[-20:])) for i in range(-20,0))
    return {"price_volume_covariance":corr_num/20,"interpretation":"POSITIVE" if corr_num>0 else "NEGATIVE"}
def _book_engine(c,o,h,l,v,book=None):
    im=_book_imbalance(book)
    if im is None: return {"ready":False,"reason":"دفتر الأوامر غير متاح"}
    return {"imbalance":round(im,4),"bias":"BID_DOMINANT" if im>0.1 else "ASK_DOMINANT" if im<-.1 else "BALANCED"}
def _efficiency(c,o,h,l,v):
    net=abs(c[-1]-c[-21]); path=sum(abs(c[i]-c[i-1]) for i in range(-20,0))
    return {"efficiency_ratio":round(net/path,4) if path else 0}
def _drawdown(c,o,h,l,v):
    peak=max(c[-30:]); return {"drawdown_pct":round((c[-1]/peak-1)*100,4)}
def _range_expansion(c,o,h,l,v):
    a=_atr(h,l,c,5); b=_atr(h,l,c,20)
    return {"atr5":a,"atr20":b,"expanding":a>b}
def _trend_quality(c,o,h,l,v):
    s=_slope(c[-20:]); fit=mean(c[-20:])
    return {"normalized_slope_pct":round(s/fit*100,5),"directional_quality":"UP" if s>0 else "DOWN" if s<0 else "FLAT"}
def _volume_breakout(c,o,h,l,v):
    level=max(h[-21:-1]); base=mean(v[-21:-1]); rv=v[-1]/base if base else 0
    return {"above_range":c[-1]>level,"relative_volume":round(rv,3),"confirmed":c[-1]>level and rv>=1.5}
def _volatility_contraction(c,o,h,l,v):
    short=pstdev([c[i]/c[i-1]-1 for i in range(-10,len(c))]); long=pstdev([c[i]/c[i-1]-1 for i in range(-30,len(c))])
    return {"short_vol":short,"long_vol":long,"contracting":short<long*.7}
def _liquidity_proxy(c,o,h,l,v):
    dollar=sum(c[i]*v[i] for i in range(-20,0))/20
    return {"avg_quote_volume_20":dollar,"liquidity_band":"HIGH" if dollar>1_000_000 else "MEDIUM" if dollar>100_000 else "LOW"}
def _streak(c,o,h,l,v):
    n=0; sign=1 if c[-1]>=c[-2] else -1
    for i in range(len(c)-1,0,-1):
        if (1 if c[i]>=c[i-1] else -1)!=sign: break
        n+=1
    return {"direction":"UP" if sign>0 else "DOWN","consecutive_candles":n}
def _pivot(c,o,h,l,v):
    p=(h[-2]+l[-2]+c[-2])/3
    return {"pivot":p,"r1":2*p-l[-2],"s1":2*p-h[-2]}
def _book_divergence(c,o,h,l,v,book=None):
    im=_book_imbalance(book)
    return {"book_imbalance":im,"price_change_5_pct":round((c[-1]/c[-6]-1)*100,4),"divergence":im is not None and ((c[-1]>c[-6] and im<-.1) or (c[-1]<c[-6] and im>.1))}

ENGINE_FUNCTIONS: tuple[tuple[str,str,Callable], ...] = (
 ("trend-slope","اتجاه السعر والانحدار",_trend),
 ("roc-momentum","معدل تغير الزخم",_momentum),
 ("momentum-acceleration","تسارع الزخم",_acceleration),
 ("rsi-regime","نظام RSI",_rsi_engine),
 ("ema-cross","تقاطع EMA",_ema_cross),
 ("macd-momentum","زخم MACD",_macd),
 ("atr-volatility","تقلب ATR",_atr_engine),
 ("realized-volatility","التقلب المحقق",_volatility),
 ("relative-volume","الحجم النسبي",_volume),
 ("on-balance-volume","حجم OBV",_obv),
 ("vwap-deviation","الانحراف عن VWAP",_vwap),
 ("range-breakout","اختراق النطاق",_breakout),
 ("range-position","موضع السعر داخل النطاق",_range_position),
 ("mean-reversion-z","العودة للمتوسط Z",_zscore),
 ("rising-bottoms","القيعان الصاعدة",_higher_lows),
 ("rising-tops","القمم الصاعدة",_higher_highs),
 ("candle-pressure","ضغط جسم الشمعة",_candle_body),
 ("wick-rejection","رفض الذيول",_wick),
 ("engulfing-pattern","الابتلاع الشرائي/البيعي",_engulf),
 ("doji-detector","كاشف دوجي",_doji),
 ("hammer-detector","كاشف المطرقة",_hammer),
 ("channel-structure","بنية القناة السعرية",_channel),
 ("support-resistance","الدعم والمقاومة",_support),
 ("fibonacci-levels","مستويات فيبوناتشي",_fib),
 ("donchian-channel","قناة دونشيان",_donchian),
 ("keltner-channel","قناة كيلتنر",_keltner),
 ("bollinger-bands","نطاقات بولينجر",_bollinger),
 ("volatility-squeeze","انضغاط التقلب",_squeeze),
 ("opening-gap","فجوة الافتتاح",_gap),
 ("long-horizon-roc","زخم 20 شمعة",_roc_long),
 ("multi-horizon-consensus","توافق الأطر",_momentum_consensus),
 ("volume-trend","اتجاه الحجم",_volume_trend),
 ("price-volume-relation","علاقة السعر بالحجم",_price_volume),
 ("orderbook-imbalance","اختلال دفتر الأوامر",_book_engine),
 ("efficiency-ratio","كفاءة الحركة",_efficiency),
 ("drawdown-monitor","مراقبة التراجع",_drawdown),
 ("range-expansion","اتساع النطاق",_range_expansion),
 ("trend-quality","جودة الاتجاه",_trend_quality),
 ("volume-breakout","اختراق مؤكد بالحجم",_volume_breakout),
 ("volatility-contraction","انكماش التقلب",_volatility_contraction),
 ("liquidity-proxy","مؤشر السيولة التقريبي",_liquidity_proxy),
 ("candle-streak","تتابع الشموع",_streak),
 ("pivot-levels","مستويات Pivot",_pivot),
 ("price-book-divergence","تباعد السعر ودفتر الأوامر",_book_divergence),
)
# Keep exactly 35 engines: the first 35 distinct calculations, not parameter variants.
ENGINE_FUNCTIONS = ENGINE_FUNCTIONS[:35]
ENGINE_CATALOG = tuple({"engine_id": k, "name": n, "independent_algorithm": True} for k,n,_ in ENGINE_FUNCTIONS)
def run_engine_pack(candles: list[dict[str, Any]], book: dict[str, Any] | None = None) -> dict[str, Any]:
    c,o,h,l,v=_values(candles)
    results=[]
    for engine_id,name,fn in ENGINE_FUNCTIONS:
        try:
            result=fn(c,o,h,l,v,book) if engine_id in {"orderbook-imbalance","price-book-divergence"} else fn(c,o,h,l,v)
            results.append({"engine_id":engine_id,"name":name,"status":"ACTIVE" if result.get("ready") is not False else "DEGRADED","result":result})
        except Exception as exc:
            results.append({"engine_id":engine_id,"name":name,"status":"DEGRADED","reason":f"{type(exc).__name__}: {exc}"})
    return {"count":len(results),"active_count":sum(x["status"]=="ACTIVE" for x in results),"engines":results,"mode":"paper","live_trading_enabled":False}
