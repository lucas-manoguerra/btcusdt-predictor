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


def test_prequential_baseline_uses_only_prior_labels():
    from app.prediction.online_evaluation import evaluate_prequential

    labels = np.array([0] * 30 + [2] * 40)
    probabilities = np.full((70, 3), 1 / 3)
    probabilities[30:, 2] = 0.98
    probabilities[30:, 0] = 0.01
    probabilities[30:, 1] = 0.01
    origins = np.arange(70)
    maturities = np.array([30] * 30 + list(range(31, 71)))
    result = evaluate_prequential(probabilities, labels, ["trending"] * 70, origins, maturities)

    assert result["status"] == "evaluated"
    assert result["warmup_samples"] == 30
    assert result["scored_samples"] == 40
    # The first scored prior is based on 30 bearish outcomes, not future bullish ones.
    assert result["baselines"]["maturity_aware_expanding_prior"]["accuracy"] < 1.0
    assert result["model"]["accuracy"] == 1.0
    assert result["regimes"]["trending"]["model"]["samples"] == 40


def test_prequential_requires_warmup_history():
    from app.prediction.online_evaluation import evaluate_prequential

    result = evaluate_prequential(
        np.full((30, 3), 1 / 3),
        np.tile([0, 1, 2], 10),
        ["unknown"] * 30,
        np.arange(30),
        np.arange(1, 31),
    )
    assert result["status"] == "insufficient_data"
    assert result["available_samples"] == 30
    assert result["minimum_history"] == 30


def test_prequential_does_not_use_unmatured_prior_outcomes():
    from app.prediction.online_evaluation import evaluate_prequential

    labels = np.tile([0, 1, 2], 20)
    probabilities = np.full((60, 3), 1 / 3)
    origins = np.arange(60)
    maturities = np.arange(31, 91)
    result = evaluate_prequential(probabilities, labels, ["unknown"] * 60, origins, maturities)
    assert result["status"] == "insufficient_data"
    assert result["scored_samples"] == 0
