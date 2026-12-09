import numpy as np

from app.prediction.online_evaluation import evaluate_probabilities


def test_evaluation_uses_chronological_split_and_reports_baselines():
    labels = np.tile([0, 1, 2], 100)
    probabilities = np.full((300, 3), 0.05)
    probabilities[np.arange(300), labels] = 0.9
    regimes = np.array(["trending"] * 300)
    result = evaluate_probabilities(probabilities, labels, regimes)
    assert result["status"] == "evaluated"
    assert result["train_samples"] == 210
    assert result["validation_samples"] == 90
    assert result["model"]["accuracy"] == 1.0
    assert result["model"]["log_loss"] < result["baselines"]["uniform"]["log_loss"]
    assert result["regimes"]["trending"]["samples"] == 90


def test_regime_metrics_require_minimum_sample_count():
    labels = np.tile([0, 1, 2], 40)
    probabilities = np.full((120, 3), 1 / 3)
    regimes = np.array(["ranging"] * 89 + ["unknown"] * 31)
    result = evaluate_probabilities(probabilities, labels, regimes)
    assert result["regimes"]["ranging"]["status"] == "insufficient_data"
    assert result["regimes"]["unknown"]["samples"] == 31


def test_small_samples_are_not_scored():
    result = evaluate_probabilities(np.full((20, 3), 1 / 3), np.zeros(20), ["unknown"] * 20)
    assert result["status"] == "insufficient_data"
