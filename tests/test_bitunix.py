from app.ingestion.bitunix import TIMEFRAME_MS, BitunixSwapClient


def test_bitunix_swap_symbol_mapping():
    assert BitunixSwapClient.market_symbol("BTC/USDT:USDT") == "BTCUSDT"


def test_bitunix_timeframes_match_collector():
    assert TIMEFRAME_MS["5m"] == 300_000
    assert TIMEFRAME_MS["15m"] == 900_000
    assert TIMEFRAME_MS["1h"] == 3_600_000
    assert TIMEFRAME_MS["4h"] == 14_400_000
