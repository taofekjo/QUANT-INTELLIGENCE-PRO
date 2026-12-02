"""35 independent, deterministic market-analysis engines.

These engines consume exchange OHLCV candles only. They do not place orders,
do not claim institutional/on-chain visibility, and return NOT_READY when the
input is insufficient. Each engine has a distinct calculation and output.
"""
from __future__ import annotations
from math import sqrt
from statistics import mean, pstdev

ENGINE_CATALOG = [
    {"engine_id":"trend_strength","name":"Trend Strength","group":"trend","min_candles":60},
    {"engine_id":"ema_alignment","name":"EMA Alignment","group":"trend","min_candles":55},
    {"engine_id":"slope_acceleration","name":"Slope Acceleration","group":"trend","min_candles":40},
    {"engine_id":"adx_proxy","name":"Directional Strength","group":"trend","min_candles":30},
    {"engine_id":"supertrend_proxy","name":"ATR Trend Bands","group":"trend","min_candles":25},
    {"engine_id":"rsi_divergence","name":"RSI Divergence","group":"momentum","min_candles":40},
    {"engine_id":"macd_impulse","name":"MACD Impulse","group":"momentum","min_candles":35},
    {"engine_id":"stochastic_turn","name":"Stochastic Turn","group":"momentum","min_candles":20},
    {"engine_id":"roc_burst","name":"Rate-of-Change Burst","group":"momentum","min_candles":25},
    {"engine_id":"momentum_persistence","name":"Momentum Persistence","group":"momentum","min_candles":30},
    {"engine_id":"relative_volume","name":"Relative Volume Expansion","group":"volume","min_candles":25},
    {"engine_id":"volume_price_trend","name":"Volume-Price Trend","group":"volume","min_candles":30},
    {"engine_id":"obv_breakout","name":"OBV Breakout","group":"volume","min_candles":40},
    {"engine_id":"volume_climax","name":"Volume Climax","group":"volume","min_candles":30},
    {"engine_id":"accumulation_pressure","name":"Accumulation Pressure","group":"volume","min_candles":30},
    {"engine_id":"atr_compression","name":"ATR Compression","group":"volatility","min_candles":40},
    {"engine_id":"bollinger_squeeze","name":"Bollinger Squeeze","group":"volatility","min_candles":30},
    {"engine_id":"range_expansion","name":"Range Expansion","group":"volatility","min_candles":25},
    {"engine_id":"volatility_regime","name":"Volatility Regime","group":"volatility","min_candles":50},
    {"engine_id":"gap_and_rejection","name":"Gap and Rejection","group":"price_action","min_candles":20},
    {"engine_id":"breakout_pressure","name":"Breakout Pressure","group":"price_action","min_candles":30},
    {"engine_id":"support_resistance_proximity","name":"Support/Resistance Proximity","group":"price_action","min_candles":30},
    {"engine_id":"higher_low_structure","name":"Higher-Low Structure","group":"price_action","min_candles":30},
    {"engine_id":"wick_rejection","name":"Wick Rejection","group":"price_action","min_candles":20},
    {"engine_id":"orderflow_candle_proxy","name":"Candle Order-Flow Proxy","group":"flow_proxy","min_candles":25},
    {"engine_id":"buy_sell_volume_proxy","name":"Buy/Sell Volume Proxy","group":"flow_proxy","min_candles":25},
    {"engine_id":"liquidity_sweep_proxy","name":"Liquidity Sweep Proxy","group":"flow_proxy","min_candles":30},
    {"engine_id":"spreadless_depth_proxy","name":"Range Liquidity Proxy","group":"flow_proxy","min_candles":30},
    {"engine_id":"funding_context_placeholder","name":"Funding Context Gate","group":"derivatives","min_candles":20},
    {"engine_id":"oi_price_context_placeholder","name":"Open-Interest Context Gate","group":"derivatives","min_candles":20},
    {"engine_id":"multi_window_consensus","name":"Multi-Window Consensus","group":"composite","min_candles":60},
    {"engine_id":"early_breakout_score","name":"Early Breakout Score","group":"composite","min_candles":40},
    {"engine_id":"risk_reward_quality","name":"Risk/Reward Quality","group":"risk","min_candles":30},
    {"engine_id":"drawdown_stability","name":"Drawdown Stability","group":"risk","min_candles":40},
    {"engine_id":"market_readiness","name":"Market Readiness Gate","group":"composite","min_candles":60},
]

def _series(candles):
    rows = candles[-240:]
    if not isinstance(rows, (list, tuple)):
        raise ValueError("candles must be a sequence")
    out=[]
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("each candle must be an object")
        c={k:float(row.get(k, 0) or 0) for k in ("open","high","low","close","volume")}
        if c["close"] <= 0 or c["high"] < c["low"] or c["volume"] < 0:
            raise ValueError("invalid OHLCV candle")
        out.append(c)
    return out

def _ema(xs, n):
    alpha=2/(n+1); value=xs[0]
    for x in xs[1:]: value=alpha*x+(1-alpha)*value
    return value

def _rsi(xs, n=14):
    dif=[b-a for a,b in zip(xs[-n-1:],xs[-n:])]
    gains=sum(max(x,0) for x in dif)/n
    losses=sum(max(-x,0) for x in dif)/n
    return 100.0 if losses==0 else 100-100/(1+gains/losses)

def _atr(rows, n=14):
    tail=rows[-n:]; vals=[]
    for i,r in enumerate(tail):
        prev=tail[i-1]["close"] if i else rows[-n-1]["close"]
        vals.append(max(r["high"]-r["low"],abs(r["high"]-prev),abs(r["low"]-prev)))
    return mean(vals)

def _result(status, score, metrics, explanation):
    return {"status":status,"score":round(max(0,min(100,score)),2),
            "metrics":metrics,"explanation":explanation}

def _trend_strength(r):
    x=[z["close"] for z in r]; fast=_ema(x[-30:],10); slow=_ema(x[-60:],30)
    pct=(fast/slow-1)*100
    return _result("BULLISH" if pct>0.15 else "BEARISH" if pct<-.15 else "NEUTRAL",
        50+min(45,abs(pct)*12)*(1 if pct>=0 else -1),{"ema10":fast,"ema30":slow,"separation_pct":pct},"EMA separation measures directional trend strength.")
def _ema_alignment(r):
    x=[z["close"] for z in r]; vals=[_ema(x[-n:],n) for n in (8,21,55)]
    aligned=vals[0]>vals[1]>vals[2] or vals[0]<vals[1]<vals[2]
    bull=vals[0]>vals[1]>vals[2]
    return _result("BULLISH" if bull else "BEARISH" if aligned else "MIXED",85 if aligned else 35,{"ema8":vals[0],"ema21":vals[1],"ema55":vals[2],"aligned":aligned},"Three moving averages must be ordered.")
def _slope_acceleration(r):
    x=[z["close"] for z in r]; a=x[-10:]; b=x[-20:-10]
    s1=(a[-1]/a[0]-1)*100; s0=(b[-1]/b[0]-1)*100
    d=s1-s0
    return _result("ACCELERATING" if d>0.2 else "DECELERATING" if d<-.2 else "FLAT",50+d*12,{"recent_return_pct":s1,"prior_return_pct":s0,"acceleration_pct":d},"Compares consecutive window returns.")
def _adx_proxy(r):
    t=r[-15:]; up=sum(max(0,t[i]["high"]-t[i-1]["high"]) for i in range(1,len(t))); dn=sum(max(0,t[i-1]["low"]-t[i]["low"]) for i in range(1,len(t)))
    strength=abs(up-dn)/max(up+dn,1e-12)*100
    return _result("DIRECTIONAL" if strength>25 else "WEAK",strength,{"directional_strength_proxy":strength,"up_move":up,"down_move":dn},"Directional-movement proxy, not a full Wilder ADX.")
def _supertrend_proxy(r):
    a=_atr(r,14); mid=(r[-1]["high"]+r[-1]["low"])/2; band=mid-3*a; c=r[-1]["close"]
    return _result("BULLISH" if c>mid else "BEARISH",70 if c>mid else 30,{"atr14":a,"midpoint":mid,"lower_band_proxy":band,"close":c},"ATR-based trend context; simplified band, not canonical Supertrend.")
def _rsi_divergence(r):
    x=[z["close"] for z in r]; old=_rsi(x[-29:-14]); new=_rsi(x[-14:])
    price=(x[-1]/x[-15]-1)*100; div=price<-.5 and new>old+4 or price>.5 and new<old-4
    return _result("DIVERGENCE_CANDIDATE" if div else "NO_DIVERGENCE",75 if div else 30,{"rsi_prior":old,"rsi_recent":new,"price_change_pct":price},"Momentum divergence candidate over two adjacent windows.")
def _macd_impulse(r):
    x=[z["close"] for z in r]; macd=_ema(x[-40:],12)-_ema(x[-40:],26); prev=_ema(x[-41:-1],12)-_ema(x[-41:-1],26)
    delta=macd-prev
    return _result("BULLISH_IMPULSE" if delta>0 else "BEARISH_IMPULSE" if delta<0 else "FLAT",50+delta/max(x[-1]*.001,1e-12)*10,{"macd_line":macd,"one_bar_change":delta},"MACD line change proxy; signal-line crossover not inferred.")
def _stochastic_turn(r):
    t=r[-14:]; lo=min(z["low"] for z in t); hi=max(z["high"] for z in t); k=(r[-1]["close"]-lo)/max(hi-lo,1e-12)*100
    return _result("OVERSOLD" if k<20 else "OVERBOUGHT" if k>80 else "MID_RANGE",80 if k<20 or k>80 else 40,{"stochastic_k":k,"range_low":lo,"range_high":hi},"14-candle stochastic location.")
def _roc_burst(r):
    x=[z["close"] for z in r]; roc=(x[-1]/x[-13]-1)*100
    return _result("POSITIVE_BURST" if roc>2 else "NEGATIVE_BURST" if roc< -2 else "NORMAL",50+roc*8,{"roc12_pct":roc},"Twelve-candle rate of change.")
def _momentum_persistence(r):
    d=[b["close"]-a["close"] for a,b in zip(r[-21:-1],r[-20:])]; pos=sum(v>0 for v in d)/len(d)*100
    return _result("BUYER_PERSISTENCE" if pos>=65 else "SELLER_PERSISTENCE" if pos<=35 else "MIXED",pos,{"positive_candle_pct":pos,"sample":len(d)},"Share of positive closes in the latest 20 transitions.")
def _relative_volume(r):
    vols=[z["volume"] for z in r]; base=mean(vols[-21:-1]); rv=vols[-1]/max(base,1e-12)
    return _result("VOLUME_EXPANSION" if rv>=1.8 else "NORMAL",min(100,rv*35),{"relative_volume":rv,"last_volume":vols[-1],"baseline":base},"Latest volume versus preceding 20-candle average.")
def _volume_price_trend(r):
    x=r[-21:]; vpt=sum(((b["close"]-a["close"])/max(a["close"],1e-12))*b["volume"] for a,b in zip(x,x[1:]))
    return _result("POSITIVE" if vpt>0 else "NEGATIVE" if vpt<0 else "FLAT",50+vpt/max(sum(z["volume"] for z in x),1e-12)*500,{"vpt_change":vpt},"Twenty-transition volume-price trend.")
def _obv_breakout(r):
    x=r[-30:]; obv=[0]
    for a,b in zip(x,x[1:]): obv.append(obv[-1]+(b["volume"] if b["close"]>a["close"] else -b["volume"] if b["close"]<a["close"] else 0))
    recent=obv[-5:]; prior=obv[:-5]; breakout=recent[-1]>max(prior) or recent[-1]<min(prior)
    return _result("OBV_BREAKOUT" if breakout else "NO_BREAKOUT",75 if breakout else 35,{"obv":obv[-1],"prior_obv_high":max(prior),"prior_obv_low":min(prior)},"OBV range escape over 30 candles.")
def _volume_climax(r):
    vols=[z["volume"] for z in r[-21:]]; rv=vols[-1]/max(mean(vols[:-1]),1e-12); spread=(r[-1]["high"]-r[-1]["low"])/max(r[-1]["close"],1e-12)*100
    return _result("CLIMAX_CANDIDATE" if rv>2.5 and spread>1 else "NO_CLIMAX",min(100,rv*20+spread*5),{"relative_volume":rv,"range_pct":spread},"High relative volume combined with wide candle range.")
def _accumulation_pressure(r):
    x=r[-20:]; vals=[((2*z["close"]-z["high"]-z["low"])/max(z["high"]-z["low"],1e-12))*z["volume"] for z in x]; ratio=sum(vals)/max(sum(z["volume"] for z in x),1e-12)
    return _result("ACCUMULATION" if ratio>.15 else "DISTRIBUTION" if ratio<-.15 else "BALANCED",50+ratio*100,{"money_flow_volume_ratio":ratio},"Close-location weighted volume proxy.")
def _atr_compression(r):
    a=_atr(r[-20:],10); b=_atr(r[-40:-20],10); ratio=a/max(b,1e-12)
    return _result("COMPRESSING" if ratio<.75 else "EXPANDING" if ratio>1.25 else "STABLE",80 if ratio<.75 else 30,{"recent_atr":a,"prior_atr":b,"ratio":ratio},"Compares recent ATR with prior ATR.")
def _bollinger_squeeze(r):
    x=[z["close"] for z in r[-20:]]; m=mean(x); sd=pstdev(x); width=4*sd/max(m,1e-12)*100
    hist=[pstdev([z["close"] for z in r[i-20:i]])/max(mean([z["close"] for z in r[i-20:i]]),1e-12)*4*100 for i in range(20,len(r)+1)]
    rank=sum(v<=width for v in hist)/len(hist)*100
    return _result("SQUEEZE" if rank<=20 else "NORMAL",100-rank,{"band_width_pct":width,"historical_percentile":rank},"Bollinger width percentile over available history.")
def _range_expansion(r):
    ranges=[z["high"]-z["low"] for z in r]; base=mean(ranges[-21:-1]); ratio=ranges[-1]/max(base,1e-12)
    return _result("EXPANSION" if ratio>1.8 else "NORMAL",min(100,ratio*35),{"range_ratio":ratio,"last_range":ranges[-1],"baseline":base},"Latest candle range versus previous 20.")
def _volatility_regime(r):
    x=[z["close"] for z in r[-31:]]; returns=[(b/a-1)*100 for a,b in zip(x,x[1:])]; vol=pstdev(returns)
    return _result("HIGH" if vol>2 else "LOW" if vol<.5 else "NORMAL",min(100,vol*25),{"realized_volatility_pct":vol},"Standard deviation of 30 close-to-close returns.")
def _gap_and_rejection(r):
    a,b=r[-2:]; gap=(b["open"]/max(a["close"],1e-12)-1)*100; wick=max(0,min(b["open"],b["close"])-b["low"])+max(0,b["high"]-max(b["open"],b["close"]))
    rejected=abs(gap)>.3 and wick/(b["high"]-b["low"]+1e-12)>.55
    return _result("GAP_REJECTION" if rejected else "NONE",75 if rejected else 25,{"gap_pct":gap,"wick_fraction":wick/(b["high"]-b["low"]+1e-12)},"Gap and wick rejection pattern from OHLC candles.")
def _breakout_pressure(r):
    x=r[-21:-1]; hi=max(z["high"] for z in x); lo=min(z["low"] for z in x); c=r[-1]["close"]; pos=(c-lo)/max(hi-lo,1e-12)*100
    return _result("RESISTANCE_TEST" if pos>90 else "SUPPORT_TEST" if pos<10 else "MID_RANGE",pos,{"range_high":hi,"range_low":lo,"close_position_pct":pos},"Close location within preceding 20-candle range.")
def _support_resistance_proximity(r):
    x=r[-30:-1]; hi=max(z["high"] for z in x); lo=min(z["low"] for z in x); c=r[-1]["close"]; dh=abs(hi-c)/c*100; dl=abs(c-lo)/c*100
    return _result("NEAR_RESISTANCE" if dh<.5 else "NEAR_SUPPORT" if dl<.5 else "BETWEEN_LEVELS",80 if min(dh,dl)<.5 else 35,{"resistance":hi,"support":lo,"distance_resistance_pct":dh,"distance_support_pct":dl},"Nearest 29-candle high/low levels; not order-book liquidity.")
def _higher_low_structure(r):
    lows=[min(z["low"] for z in r[i:i+5]) for i in range(0,30,5)]; rising=sum(b>a for a,b in zip(lows,lows[1:]))
    return _result("HIGHER_LOWS" if rising>=4 else "LOWER_LOWS" if rising<=1 else "MIXED",rising*20,{"swing_lows":lows,"rising_transitions":rising},"Compares six non-overlapping five-candle swing-low windows.")
def _wick_rejection(r):
    z=r[-1]; span=max(z["high"]-z["low"],1e-12); lower=(min(z["open"],z["close"])-z["low"])/span; upper=(z["high"]-max(z["open"],z["close"]))/span
    return _result("BULLISH_REJECTION" if lower>.6 else "BEARISH_REJECTION" if upper>.6 else "NO_STRONG_REJECTION",max(lower,upper)*100,{"lower_wick_fraction":lower,"upper_wick_fraction":upper},"Wick proportions of latest candle.")
def _orderflow_candle_proxy(r):
    x=r[-20:]; signed=sum((z["close"]-z["open"])/max(z["high"]-z["low"],1e-12)*z["volume"] for z in x); total=sum(z["volume"] for z in x); ratio=signed/max(total,1e-12)
    return _result("BUY_PRESSURE" if ratio>.1 else "SELL_PRESSURE" if ratio<-.1 else "BALANCED",50+ratio*250,{"signed_volume_proxy":signed,"normalized_pressure":ratio},"OHLC candle-direction volume proxy, not exchange trade-side flow.")
def _buy_sell_volume_proxy(r):
    x=r[-25:]; buy=sum(z["volume"] for z in x if z["close"]>z["open"]); sell=sum(z["volume"] for z in x if z["close"]<z["open"]); total=buy+sell
    ratio=buy/max(total,1e-12)*100
    return _result("BUY_DOMINANT" if ratio>60 else "SELL_DOMINANT" if ratio<40 else "BALANCED",ratio,{"buy_candle_volume_pct":ratio,"buy_volume_proxy":buy,"sell_volume_proxy":sell},"Classifies volume by candle direction; not true aggressor volume.")
def _liquidity_sweep_proxy(r):
    x=r[-21:-1]; hi=max(z["high"] for z in x); lo=min(z["low"] for z in x); z=r[-1]; sweep_hi=z["high"]>hi and z["close"]<hi; sweep_lo=z["low"]<lo and z["close"]>lo
    return _result("HIGH_SWEEP" if sweep_hi else "LOW_SWEEP" if sweep_lo else "NO_SWEEP",80 if sweep_hi or sweep_lo else 20,{"prior_high":hi,"prior_low":lo,"swept_high":sweep_hi,"swept_low":sweep_lo},"Candle-based stop-run proxy; cannot identify resting liquidity.")
def _spreadless_depth_proxy(r):
    x=r[-20:]; ranges=[(z["high"]-z["low"])/max(z["close"],1e-12)*100 for z in x]; vols=[z["volume"] for z in x]
    efficiency=sum(ranges)/max(sum(vols),1e-12)
    baseline=mean(ranges[:-1])/max(mean(vols[:-1]),1e-12)
    relative=efficiency/max(baseline,1e-12)
    return _result("THIN_RANGE_LIQUIDITY_PROXY" if relative>1.5 else "NORMAL",min(100,relative*35),{"range_per_volume":efficiency,"relative_range_per_volume":relative},"Range per volume proxy only; does not replace order-book depth.")
def _funding_context_placeholder(r):
    return _result("DATA_REQUIRED",0,{"required_provider_field":"funding_rate","available":False},"Requires a derivatives funding-rate feed; OHLCV alone cannot infer funding.")
def _oi_price_context_placeholder(r):
    return _result("DATA_REQUIRED",0,{"required_provider_field":"open_interest","available":False},"Requires open-interest history; OHLCV alone cannot infer OI.")
def _multi_window_consensus(r):
    x=[z["close"] for z in r]; signs=[]
    for n in (10,20,40,60):
        signs.append(1 if x[-1]>_ema(x[-n:],min(n,20)) else -1)
    score=(sum(signs)/len(signs)+1)*50
    return _result("BULLISH_CONSENSUS" if score>=75 else "BEARISH_CONSENSUS" if score<=25 else "MIXED",score,{"window_votes":signs,"agreement_pct":max(score,100-score)},"Four independently sized windows vote against their EMA baseline.")
def _early_breakout_score(r):
    x=r[-20:-1]; hi=max(z["high"] for z in x); c=r[-1]["close"]; dist=(hi-c)/max(c,1e-12)*100; rv=r[-1]["volume"]/max(mean(z["volume"] for z in x),1e-12)
    score=max(0,100-min(100,dist*25))+min(30,rv*10)
    return _result("BREAKOUT_WATCH" if dist<1.5 and rv>1.2 else "NOT_READY",score,{"distance_to_prior_high_pct":dist,"relative_volume":rv,"prior_high":hi},"Pre-breakout proximity and volume watch; not a prediction guarantee.")
def _risk_reward_quality(r):
    a=_atr(r,14); c=r[-1]["close"]; hi=max(z["high"] for z in r[-20:-1]); lo=min(z["low"] for z in r[-20:-1]); risk=max(a,abs(c-lo)); reward=max(0,hi-c); rr=reward/max(risk,1e-12)
    return _result("FAVORABLE" if rr>=2 else "MODERATE" if rr>=1 else "UNFAVORABLE",min(100,rr*35),{"atr14":a,"reference_support":lo,"reference_resistance":hi,"upside_downside_ratio":rr},"Illustrative long-side range/ATR ratio, not a trade recommendation.")
def _drawdown_stability(r):
    x=[z["close"] for z in r[-40:]]; peak=x[0]; dd=0
    for v in x: peak=max(peak,v); dd=min(dd,(v/peak-1)*100)
    returns=[(b/a-1)*100 for a,b in zip(x,x[1:])]; vol=pstdev(returns)
    return _result("STABLE" if dd> -5 and vol<1.5 else "UNSTABLE",max(0,100-abs(dd)*8-vol*10),{"max_drawdown_pct":dd,"return_volatility_pct":vol},"Recent 40-close drawdown and return variability.")
def _market_readiness(r):
    x=[z["close"] for z in r]; rv=r[-1]["volume"]/max(mean(z["volume"] for z in r[-21:-1]),1e-12); trend=abs(_ema(x[-20:],10)/_ema(x[-40:],20)-1)*100
    ready=rv>=1.2 and trend>=.15
    return _result("READY_FOR_DEEP_REVIEW" if ready else "WAIT",min(100,rv*25+trend*30),{"relative_volume":rv,"trend_separation_pct":trend,"minimum_candles":60},"Readiness gate combines trend separation and relative volume; requires analyst risk review.")

_RUNNERS = [
    _trend_strength,_ema_alignment,_slope_acceleration,_adx_proxy,_supertrend_proxy,
    _rsi_divergence,_macd_impulse,_stochastic_turn,_roc_burst,_momentum_persistence,
    _relative_volume,_volume_price_trend,_obv_breakout,_volume_climax,_accumulation_pressure,
    _atr_compression,_bollinger_squeeze,_range_expansion,_volatility_regime,_gap_and_rejection,
    _breakout_pressure,_support_resistance_proximity,_higher_low_structure,_wick_rejection,
    _orderflow_candle_proxy,_buy_sell_volume_proxy,_liquidity_sweep_proxy,_spreadless_depth_proxy,
    _funding_context_placeholder,_oi_price_context_placeholder,_multi_window_consensus,
    _early_breakout_score,_risk_reward_quality,_drawdown_stability,_market_readiness,
]
assert len(ENGINE_CATALOG)==35 and len(_RUNNERS)==35

def run_independent_engines(candles, engine_id=None):
    rows=_series(candles)
    outputs=[]
    for meta, runner in zip(ENGINE_CATALOG,_RUNNERS):
        if engine_id and meta["engine_id"] != engine_id:
            continue
        if len(rows)<meta["min_candles"]:
            out={"status":"NOT_READY","score":0,"metrics":{"required_candles":meta["min_candles"],"available_candles":len(rows)},"explanation":"Insufficient candle history."}
        else:
            out=runner(rows)
        outputs.append({"engine_id":meta["engine_id"],"name":meta["name"],"group":meta["group"],**out})
    if engine_id and not outputs:
        raise KeyError(engine_id)
    return outputs
