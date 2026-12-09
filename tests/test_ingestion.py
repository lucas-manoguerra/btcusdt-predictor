from app.ingestion.worker import normalize_candle


def test_normalize_closed_candle():
    row = normalize_candle(
        "binance", "spot", "BTC/USDT", "5m",
        [1_700_000_000_000, 100, 110, 90, 105, 12],
        300_000, 1_800_000_000_000,
    )
    assert row is not None
    assert row["exchange"] == "binance"
    assert row["close"] == 105


def test_skip_open_candle():
    now_ms = 1_700_000_100_000
    row = normalize_candle(
        "binance", "spot", "BTC/USDT", "5m",
        [now_ms - 10_000, 100, 110, 90, 105, 12],
        300_000, now_ms,
    )
    assert row is None


def test_reject_invalid_ohlcv():
    row = normalize_candle(
        "binance", "spot", "BTC/USDT", "5m",
        [1_700_000_000_000, 100, 90, 95, 105, 12],
        300_000, 1_800_000_000_000,
    )
    assert row is None


def test_allow_incomplete_candle_for_live_market_updates():
    now_ms = 1_700_000_100_000
    row = normalize_candle(
        "binance", "spot", "BTC/USDT", "5m",
        [now_ms - 10_000, 100, 110, 90, 105, 12],
        300_000, now_ms, allow_incomplete=True,
    )
    assert row is not None
    assert row["close"] == 105
    assert row["source_timestamp"].timestamp() * 1000 == now_ms
    assert row["close_time"].timestamp() * 1000 > now_ms


def test_live_candle_still_rejects_invalid_ohlcv():
    now_ms = 1_700_000_100_000
    row = normalize_candle(
        "binance", "spot", "BTC/USDT", "5m",
        [now_ms - 10_000, 100, 90, 95, 105, 12],
        300_000, now_ms, allow_incomplete=True,
    )
    assert row is None
