import numpy as np
import pandas as pd

from app.models.analyze_label_balance import (
    _class_weights,
    _fit_temperature,
    _temperature_scale,
)


def test_class_weight_strategies_are_finite_and_ordered():
    labels = pd.Series([0] * 8 + [1] + [2])
    balanced = _class_weights(labels, "balanced")
    square_root = _class_weights(labels, "sqrt_balanced")
    assert balanced[1] > square_root[1] > balanced[0]
    assert _class_weights(labels, "none") is None


def test_temperature_scaling_preserves_argmax_and_normalizes_probabilities():
    probabilities = np.array([[0.7, 0.2, 0.1], [0.1, 0.3, 0.6]])
    calibrated = _temperature_scale(probabilities, 0.7)
    assert np.array_equal(probabilities.argmax(axis=1), calibrated.argmax(axis=1))
    assert np.allclose(calibrated.sum(axis=1), 1.0)


def test_temperature_is_fitted_from_validation_probabilities():
    labels = pd.Series([0, 1, 2, 0, 1, 2])
    probabilities = np.array([
        [0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8],
        [0.6, 0.2, 0.2], [0.2, 0.6, 0.2], [0.2, 0.2, 0.6],
    ])
    temperature = _fit_temperature(labels, probabilities)
    assert 0.25 <= temperature <= 4.0
