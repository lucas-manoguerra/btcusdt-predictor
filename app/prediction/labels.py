import math

import numpy as np
import pandas as pd

HORIZON_BARS = {
    "5m": 1,
    "15m": 3,
    "1h": 12,
    "4h": 48,
    "24h": 288,
}


def build_direction_labels(
    candles: pd.DataFrame,
    horizons: dict[str, int] | None = None,
    neutral_floor: float = 0.0005,
    volatility_window: int = 48,
    volatility_multiplier: float = 1.0,
) -> pd.DataFrame:
    """Create {-1, 0, 1} future-direction labels from a 5m candle series.

    Labels use future close only as the target. The volatility threshold uses
    trailing returns available at the prediction timestamp.
    """
    if "close" not in candles:
        raise ValueError("Candles must contain a close column")
    if neutral_floor < 0 or volatility_multiplier < 0:
        raise ValueError("Neutral threshold parameters must be non-negative")
    if volatility_window < 2:
        raise ValueError("volatility_window must be >= 2")

    horizons = horizons or HORIZON_BARS
    close = pd.to_numeric(candles["close"], errors="coerce").where(
        pd.to_numeric(candles["close"], errors="coerce") > 0
    )
    log_returns = np.log(close).diff()
    historical_vol = log_returns.rolling(
        volatility_window, min_periods=volatility_window
    ).std(ddof=0).fillna(0.0)

    output = pd.DataFrame(index=candles.index)
    for name, bars in horizons.items():
        if not isinstance(bars, int) or bars < 1:
            raise ValueError(f"Invalid horizon for {name}: {bars}")
        future_return = np.log(close.shift(-bars) / close)
        neutral_band = np.maximum(
            neutral_floor,
            historical_vol * math.sqrt(bars) * volatility_multiplier,
        )
        label = pd.Series(np.nan, index=candles.index, dtype="float64")
        valid = future_return.notna()
        label.loc[valid & (future_return > neutral_band)] = 1
        label.loc[valid & (future_return < -neutral_band)] = -1
        label.loc[valid & (future_return.abs() <= neutral_band)] = 0

        output[f"future_log_return_{name}"] = future_return
        output[f"neutral_band_{name}"] = neutral_band
        output[f"direction_{name}"] = label

    return output
