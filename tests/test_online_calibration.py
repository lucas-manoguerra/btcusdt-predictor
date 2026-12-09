import numpy as np
import pytest

from app.prediction.online_calibration import (
    apply_temperature,
    evaluate_temperature,
    multiclass_brier,
)


def test_temperature_scaling_preserves_normalized_probabilities():
    values = np.array([[0.1, 0.8, 0.1], [0.7, 0.2, 0.1]])
    result = apply_temperature(values, 1.5)
    assert result.shape == values.shape
    assert np.allclose(result.sum(axis=1), 1.0)
    assert np.all(result > 0)


def test_temperature_one_is_identity():
    values = np.array([[0.2, 0.6, 0.2]])
    assert np.allclose(apply_temperature(values, 1.0), values)


def test_evaluation_requires_minimum_matured_samples():
    with pytest.raises(ValueError, match="at least"):
        evaluate_temperature(np.tile([0.2, 0.6, 0.2], (50, 1)), np.ones(50, dtype=int))


def test_brier_score_uses_three_class_one_hot_targets():
    assert multiclass_brier(np.array([[0.1, 0.8, 0.1]]), np.array([1])) == pytest.approx(0.06)


def test_evaluation_splits_chronologically_and_reports_holdout():
    rng = np.random.default_rng(7)
    labels = rng.integers(0, 3, size=300)
    probabilities = np.full((300, 3), 0.08)
    probabilities[np.arange(300), labels] = 0.84
    result = evaluate_temperature(probabilities, labels)
    assert result.train_count == 210
    assert result.validation_count == 90
    assert result.sample_count == 300
    assert result.raw_log_loss > 0
