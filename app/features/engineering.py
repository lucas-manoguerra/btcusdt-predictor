import numpy as np
import pandas as pd

REQUIRED_COLUMNS = {"open", "high", "low", "close", "volume"}


def build_features(candles: pd.DataFrame) -> pd.DataFrame:
    """Build causal features from closed OHLCV candles ordered by open time.

    The function never reads future rows. Warm-up periods intentionally remain NaN;
    callers should not backfill them from future observations.
    """
    missing = REQUIRED_COLUMNS.difference(candles.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {sorted(missing)}")
    if candles.empty:
        return pd.DataFrame(index=candles.index)

    data = candles.copy()
    for column in REQUIRED_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data = data.sort_values("open_time") if "open_time" in data.columns else data

    close = data["close"].where(data["close"] > 0)
    high = data["high"]
    low = data["low"]
    open_ = data["open"]
    volume = data["volume"].clip(lower=0)
    log_close = np.log(close)
    one_bar_return = log_close.diff()

    features = pd.DataFrame(index=data.index)
    for period in (1, 3, 6, 12, 24, 48):
        features[f"log_return_{period}"] = log_close.diff(period)

    for span in (9, 21, 50):
        ema = close.ewm(span=span, adjust=False, min_periods=span).mean()
        features[f"ema_gap_{span}"] = close / ema - 1

    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    avg_loss = losses.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    relative_strength = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + relative_strength))
    features["rsi_14"] = rsi.where(avg_loss.ne(0), 100.0)
    features.loc[(avg_gain == 0) & (avg_loss == 0), "rsi_14"] = 50.0

    previous_close = close.shift(1)
    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr = true_range.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    features["atr_pct_14"] = atr / close

    for window in (12, 24, 48):
        features[f"realized_vol_{window}"] = one_bar_return.rolling(
            window, min_periods=window
        ).std(ddof=0)

    volume_mean = volume.rolling(20, min_periods=5).mean()
    volume_std = volume.rolling(20, min_periods=5).std(ddof=0)
    features["relative_volume_20"] = volume / volume_mean.replace(0, np.nan)
    features["volume_zscore_20"] = (
        (volume - volume_mean) / volume_std.replace(0, np.nan)
    )

    candle_range = (high - low).replace(0, np.nan)
    features["body_pct_range"] = (close - open_) / candle_range
    features["upper_wick_pct_range"] = (
        high - pd.concat([open_, close], axis=1).max(axis=1)
    ) / candle_range
    features["lower_wick_pct_range"] = (
        pd.concat([open_, close], axis=1).min(axis=1) - low
    ) / candle_range

    rolling_high = high.rolling(20, min_periods=10).max()
    rolling_low = low.rolling(20, min_periods=10).min()
    features["range_position_20"] = (
        (close - rolling_low) / (rolling_high - rolling_low).replace(0, np.nan)
    )

    return features.replace([np.inf, -np.inf], np.nan)
