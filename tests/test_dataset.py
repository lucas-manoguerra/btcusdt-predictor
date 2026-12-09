import pandas as pd

from app.datasets.build import create_dataset


def test_dataset_quality_flags_reject_windows_around_missing_candles():
    size = 400
    close = 50_000 + pd.Series(range(size), dtype=float)
    candles = pd.DataFrame({
        "open_time": pd.date_range("2025-01-01", periods=size, freq="5min", tz="UTC"),
        "open": close - 1,
        "high": close + 4,
        "low": close - 4,
        "close": close,
        "volume": 10.0,
    })
    candles.loc[100, ["open", "high", "low", "close", "volume"]] = float("nan")

    dataset = create_dataset(candles)
    assert not bool(dataset.loc[149, "history_complete_50"])
    assert bool(dataset.loc[150, "history_complete_50"])
    assert not bool(dataset.loc[99, "future_complete_5m"])
    assert not bool(dataset.loc[100, "future_complete_5m"])
    assert bool(dataset.loc[101, "future_complete_5m"])
