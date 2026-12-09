import numpy as np

from app.prediction.regime import classify_regime


def test_regime_requires_full_trailing_window():
    assert classify_regime([100.0] * 20) == "unknown"


def test_flat_market_is_ranging():
    assert classify_regime([100.0] * 60) == "ranging"


def test_directional_market_is_trending():
    closes = (100 * np.exp(np.arange(80) * 0.001)).tolist()
    assert classify_regime(closes) == "trending"


def test_high_volatility_is_detected_before_trend():
    returns = np.tile([0.006, -0.006], 40)
    closes = (100 * np.exp(np.r_[0, np.cumsum(returns)])).tolist()
    assert classify_regime(closes) == "high_volatility"


def test_future_values_do_not_change_past_classification():
    base = (100 * np.exp(np.arange(60) * 0.0005)).tolist()
    expected = classify_regime(base)
    extended = base + [base[-1] * 1.5, base[-1] * 0.5]
    assert classify_regime(extended[: len(base)]) == expected
