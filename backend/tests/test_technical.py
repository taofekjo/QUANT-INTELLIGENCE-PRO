from app.technical import normalize_candles, analyze_structure, orderbook_imbalance

def test_normalize_bybit_candles():
    rows=[["2","10","12","9","11","100"],["1","9","11","8","10","80"]]
    out=normalize_candles(rows,"bybit")
    assert [x["ts"] for x in out]==[1,2]

def test_insufficient_candles_is_not_signal():
    assert analyze_structure([])["ready"] is False

def test_orderbook_imbalance():
    book={"b":[["10","10"]],"a":[["11","5"]]}
    assert orderbook_imbalance(book,"bybit")==round(5/15,4)
