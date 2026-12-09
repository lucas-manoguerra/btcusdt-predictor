import numpy as np
import pandas as pd
import pytest

from app.models.label_validation_sweep import (
    class_distribution,
    majority_validation_metrics,
    validation_metrics,
)


def test_class_distribution_includes_missing_classes():
    result = class_distribution(pd.Series([-1, -1, 0]))
    assert result == {"bearish": 0.6667, "neutral": 0.3333, "bullish": 0.0}


def test_validation_metrics_reports_discrimination_and_prediction_mix():
    result = validation_metrics(
        pd.Series([0, 1, 2]),
        np.array([[0.8, 0.1, 0.1], [0.1, 0.8, 0.1], [0.1, 0.1, 0.8]]),
    )
    assert result["accuracy"] == 1.0
    assert result["balanced_accuracy"] == 1.0
    assert result["macro_f1"] == 1.0
    assert result["predicted_class_distribution"] == {"-1": 1, "0": 1, "1": 1}


def test_validation_metrics_rejects_malformed_probability_rows():
    with pytest.raises(ValueError):
        validation_metrics(pd.Series([0, 1]), np.array([[0.9, 0.1, 0.0]]))


def test_majority_baseline_is_explicitly_weaker_than_balanced_prediction():
    result = majority_validation_metrics(pd.Series([0, 1, 2, 1]), 1)
    assert result["accuracy"] == 0.5
    assert result["balanced_accuracy"] == pytest.approx(1 / 3)
    assert result["predicted_class"] == "0"
