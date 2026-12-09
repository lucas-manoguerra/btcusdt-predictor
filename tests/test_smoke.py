from app.core.config import Settings


def test_horizons_and_exchange_config():
    config = Settings(exchanges="binance,okx", timeframes="5m,15m,1h,4h")
    assert config.exchange_ids == ["binance", "okx"]
    assert config.timeframe_list == ["5m", "15m", "1h", "4h"]
