from app.scanner import scan_bybit

def test_ignores_non_usdt_and_bad_price():
    rows=[{"symbol":"BTCUSDT","lastPrice":"100","price24hPcnt":"0.01","turnover24h":"2000000"},
          {"symbol":"BTCUSD","lastPrice":"100","price24hPcnt":"0.01","turnover24h":"2000000"},
          {"symbol":"BADUSDT","lastPrice":"0","price24hPcnt":"0","turnover24h":"0"}]
    result=scan_bybit(rows)
    assert len(result)==1 and result[0].symbol=="BTCUSDT"
