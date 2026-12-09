import numpy as np
import pytest

from app.models.calibrate_selective import (
    apply_isotonic,
    expected_calibration_error,
    fit_isotonic,
    fit_temperature,
    selective_test_metrics,
    temperature_scale,
    tune_coverage_threshold,
)


def test_temperature_scaling_preserves_normalized_probabilities():
    probabilities = np.array([[0.7, 0.2, 0.1], [0.1, 0.3, 0.6]])
    result = temperature_scale(probabilities, 1.5)
    assert np.allclose(result.sum(axis=1), 1.0)
    assert np.all(result >= 0.0)


def test_temperature_must_be_positive():
    with pytest.raises(ValueError):
        temperature_scale(np.array([[0.2, 0.5, 0.3]]), 0.0)


def test_temperature_fitting_returns_positive_scalar():
    probabilities = np.tile([0.7, 0.2, 0.1], (30, 1))
    labels = np.array([0, 1, 2] * 10)
    temperature = fit_temperature(probabilities, labels)
    assert 0.05 <= temperature <= 10.0


def test_isotonic_probabilities_are_renormalized():
    probabilities = np.array([[0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8]] * 10)
    labels = np.array([0, 1, 2] * 10)
    calibrators = fit_isotonic(probabilities, labels)
    result = apply_isotonic(probabilities, calibrators)
    assert np.allclose(result.sum(axis=1), 1.0)
    assert np.all(result > 0.0)


def test_ece_is_zero_for_perfect_confidence_and_accuracy():
    probabilities = np.eye(3)
    assert expected_calibration_error(np.array([0, 1, 2]), probabilities) == 0.0


def test_coverage_threshold_is_fitted_from_calibration_confidence():
    probabilities = np.array([[0.9, 0.05, 0.05], [0.6, 0.2, 0.2], [0.4, 0.35, 0.25]])
    threshold = tune_coverage_threshold(probabilities, 2 / 3)
    assert threshold == pytest.approx(0.6)


def test_selective_metrics_report_abstention():
    probabilities = np.array([[0.9, 0.05, 0.05], [0.4, 0.35, 0.25], [0.05, 0.1, 0.85]])
    result = selective_test_metrics(np.array([0, 1, 2]), probabilities, 0.6)
    assert result["selected_rows"] == 2
    assert result["abstained_rows"] == 1
    assert result["coverage"] == pytest.approx(2 / 3)
