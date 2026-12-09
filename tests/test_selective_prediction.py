import numpy as np

from app.models.selective_prediction import selective_metrics, tune_class_thresholds


def test_thresholds_are_selected_per_class():
    probabilities = np.array([
        [0.80, 0.15, 0.05],
        [0.65, 0.25, 0.10],
        [0.10, 0.80, 0.10],
        [0.10, 0.70, 0.20],
        [0.05, 0.15, 0.80],
        [0.10, 0.20, 0.70],
    ])
    thresholds = tune_class_thresholds(probabilities)
    assert set(thresholds) == {0, 1, 2}
    assert all(0.25 <= value <= 0.80 for value in thresholds.values())


def test_selective_predictions_report_coverage_and_abstentions():
    probabilities = np.array([
        [0.90, 0.05, 0.05],
        [0.40, 0.35, 0.25],
        [0.05, 0.10, 0.85],
    ])
    result = selective_metrics(
        np.array([0, 1, 2]),
        probabilities,
        {0: 0.50, 1: 0.50, 2: 0.50},
    )
    assert result["predicted_rows"] == 2
    assert result["abstained_rows"] == 1
    assert result["coverage"] == 2 / 3
    assert result["selective_accuracy"] == 1.0

