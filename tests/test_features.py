import numpy as np
import pandas as pd

from app.features.engineering import build_features
from app.prediction.labels import build_direction_labels


def sample_candles(size=400):
    close = 50_000 + np.arange(size, dtype=float) * 2
    return pd.DataFrame({
        "open_time": pd.date_range("2025-01-01", periods=size, freq="5min", tz="UTC"),
        "open": close - 1,
        "high": close + 4,
        "low": close - 4,
        "close": close,
        "volume": np.full(size, 10.0),
    })


def test_features_are_causal():
    candles = sample_candles()
    original = build_features(candles)
    changed = candles.copy()
    changed.loc[399, ["open", "high", "low", "close", "volume"]] = [1, 2, 0.5, 1.5, 999]
    revised = build_features(changed)
    pd.testing.assert_series_equal(
        original.iloc[:399]["rsi_14"],
        revised.iloc[:399]["rsi_14"],
    )


def test_feature_frame_has_expected_columns():
    features = build_features(sample_candles())
    assert "atr_pct_14" in features
    assert "realized_vol_48" in features
    assert "relative_volume_20" in features
    assert features["rsi_14"].dropna().between(0, 100).all()


def test_direction_labels_mask_unavailable_future():
    candles = sample_candles()
    labels = build_direction_labels(candles, horizons={"5m": 1, "24h": 288})
    assert labels["direction_5m"].iloc[-1] != labels["direction_5m"].iloc[-1]
    assert labels["direction_24h"].tail(288).isna().all()
    assert set(labels["direction_5m"].dropna().unique()).issubset({-1.0, 0.0, 1.0})
