from __future__ import annotations

import math

import numpy as np

REGIMES = ("high_volatility", "trending", "ranging", "unknown")


def classify_regime(closes: list[float] | np.ndarray, window: int = 48) -> str:
    """Classify the latest market state using trailing closes only."""
    values = np.asarray(closes, dtype=float)
    values = values[np.isfinite(values) & (values > 0)]
    if values.size < window + 1:
        return "unknown"
    returns = np.diff(np.log(values[-(window + 1):]))
    volatility = float(np.std(returns, ddof=0))
    if not math.isfinite(volatility):
        return "unknown"
    # A trailing directional efficiency ratio distinguishes persistent movement
    # from noisy/ranging price action without looking beyond the forecast origin.
    net_move = abs(float(np.sum(returns)))
    path_length = float(np.sum(np.abs(returns)))
    efficiency = net_move / path_length if path_length > 0 else 0.0
    if volatility >= 0.0025:
        return "high_volatility"
    if efficiency >= 0.35:
        return "trending"
    return "ranging"
