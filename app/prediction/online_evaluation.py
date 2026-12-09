from __future__ import annotations

import numpy as np


def _scores(probabilities: np.ndarray, labels: np.ndarray) -> dict:
    if len(labels) == 0:
        return {}
    clipped = np.clip(probabilities, 1e-12, 1.0)
    one_hot = np.eye(3)[labels]
    confidence = probabilities.max(axis=1)
    predicted = probabilities.argmax(axis=1)
    bins = []
    ece = 0.0
    for class_index, class_name in enumerate(("bearish", "neutral", "bullish")):
        for bin_index in range(10):
            lower, upper = bin_index / 10, (bin_index + 1) / 10
            mask = (probabilities[:, class_index] >= lower) & (
                probabilities[:, class_index] < upper if bin_index < 9
                else probabilities[:, class_index] <= upper
            )
            count = int(mask.sum())
            if not count:
                continue
            predicted_rate = float(probabilities[mask, class_index].mean())
            observed_rate = float((labels[mask] == class_index).mean())
            ece += count / (len(labels) * 3) * abs(predicted_rate - observed_rate)
            bins.append({
                "class_name": class_name,
                "bin": bin_index,
                "count": count,
                "mean_probability": predicted_rate,
                "observed_frequency": observed_rate,
            })
    return {
        "samples": int(len(labels)),
        "accuracy": float((predicted == labels).mean()),
        "log_loss": float(-np.log(clipped[np.arange(len(labels)), labels]).mean()),
        "brier": float(np.square(probabilities - one_hot).sum(axis=1).mean()),
        "ece": float(ece),
        "reliability": bins,
        "class_distribution": {
            name: float((labels == index).mean())
            for index, name in enumerate(("bearish", "neutral", "bullish"))
        },
        "mean_confidence": float(confidence.mean()),
    }


def evaluate_probabilities(probabilities, labels, regimes) -> dict:
    """Chronological 70/30 holdout; baseline priors come only from the first 70%."""
    probs = np.asarray(probabilities, dtype=float)
    y = np.asarray(labels, dtype=int)
    regimes = np.asarray(regimes, dtype=str)
    valid = (
        np.isfinite(probs).all(axis=1)
        & (probs >= 0).all(axis=1)
        & (probs.sum(axis=1) > 0)
        & np.isin(y, [0, 1, 2])
    )
    probs, y, regimes = probs[valid], y[valid], regimes[valid]
    if len(y) < 30:
        return {"status": "insufficient_data", "samples": int(len(y)), "minimum_samples": 30}
    probs = probs / probs.sum(axis=1, keepdims=True)
    split = int(len(y) * 0.7)
    split = min(max(split, 1), len(y) - 1)
    test_p, test_y, test_regimes = probs[split:], y[split:], regimes[split:]
    model = _scores(test_p, test_y)
    uniform = np.full_like(test_p, 1 / 3)
    prior = np.bincount(y[:split], minlength=3).astype(float)
    prior = prior / prior.sum()
    baselines = {
        "uniform": _scores(uniform, test_y),
        "training_class_prior": _scores(np.tile(prior, (len(test_y), 1)), test_y),
    }
    regime_results = {}
    for regime in ("high_volatility", "trending", "ranging", "unknown"):
        mask = test_regimes == regime
        if int(mask.sum()) >= 30:
            regime_results[regime] = _scores(test_p[mask], test_y[mask])
        else:
            regime_results[regime] = {
                "status": "insufficient_data",
                "samples": int(mask.sum()),
                "minimum_samples": 30,
            }
    return {
        "status": "evaluated",
        "total_samples": int(len(y)),
        "train_samples": int(split),
        "validation_samples": int(len(test_y)),
        "split_policy": "chronological_70_30",
        "model": model,
        "baselines": baselines,
        "regimes": regime_results,
        "interpretation": "ECE is classwise one-vs-rest, equally averaged across three classes and probability bins.",
    }
