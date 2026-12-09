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
                probabilities[:, class_index] < upper
                if bin_index < 9
                else probabilities[:, class_index] <= upper
            )
            count = int(mask.sum())
            if not count:
                continue
            predicted_rate = float(probabilities[mask, class_index].mean())
            observed_rate = float((labels[mask] == class_index).mean())
            ece += count / (len(labels) * 3) * abs(predicted_rate - observed_rate)
            bins.append(
                {
                    "class_name": class_name,
                    "bin": bin_index,
                    "count": count,
                    "mean_probability": predicted_rate,
                    "observed_frequency": observed_rate,
                }
            )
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


def evaluate_prequential(
    probabilities,
    labels,
    regimes,
    forecast_times,
    resolved_times,
    minimum_history: int = 30,
) -> dict:
    """Evaluate forecasts against baselines using only outcomes already mature at origin."""
    probs = np.asarray(probabilities, dtype=float)
    y = np.asarray(labels, dtype=int)
    regime_values = np.asarray(regimes, dtype=str)
    origins = np.asarray(forecast_times, dtype=object)
    maturities = np.asarray(resolved_times, dtype=object)
    valid = (
        np.isfinite(probs).all(axis=1)
        & (probs >= 0).all(axis=1)
        & (probs.sum(axis=1) > 0)
        & np.isin(y, [0, 1, 2])
        & np.asarray([value is not None for value in maturities])
    )
    probs, y = probs[valid], y[valid]
    regime_values, origins, maturities = (regime_values[valid], origins[valid], maturities[valid])
    if len(y) == 0:
        return {
            "status": "insufficient_data",
            "scored_samples": 0,
            "available_samples": 0,
            "minimum_history": minimum_history,
        }

    probs = probs / probs.sum(axis=1, keepdims=True)
    scored_indices = []
    prior_predictions = []
    for index, origin in enumerate(origins):
        # An earlier forecast is usable only if its outcome was resolved by this origin.
        history = [
            previous
            for previous in range(index)
            if origins[previous] < origin and maturities[previous] <= origin
        ]
        if len(history) < minimum_history:
            continue
        counts = np.bincount(y[history], minlength=3).astype(float)
        scored_indices.append(index)
        prior_predictions.append((counts + 1.0) / (counts.sum() + 3.0))

    if not scored_indices:
        return {
            "status": "insufficient_data",
            "scored_samples": 0,
            "available_samples": int(len(y)),
            "minimum_history": minimum_history,
            "reason": "No forecast has enough previously matured outcomes at its origin.",
        }

    indices = np.asarray(scored_indices, dtype=int)
    model_probabilities = probs[indices]
    prior_probabilities = np.asarray(prior_predictions)
    scored_labels = y[indices]
    scored_regimes = regime_values[indices]
    model_scores = _scores(model_probabilities, scored_labels)
    uniform_scores = _scores(np.full_like(model_probabilities, 1.0 / 3.0), scored_labels)
    prior_scores = _scores(prior_probabilities, scored_labels)

    regime_scores = {}
    for regime in ("high_volatility", "trending", "ranging", "unknown"):
        mask = scored_regimes == regime
        count = int(mask.sum())
        regime_scores[regime] = (
            {
                "model": _scores(model_probabilities[mask], scored_labels[mask]),
                "expanding_prior": _scores(prior_probabilities[mask], scored_labels[mask]),
            }
            if count >= minimum_history
            else {
                "status": "insufficient_data",
                "samples": count,
                "minimum_samples": minimum_history,
            }
        )

    return {
        "status": "evaluated",
        "method": "maturity_aware_prequential_expanding_prior",
        "minimum_history": minimum_history,
        "warmup_samples": int(len(y) - len(indices)),
        "scored_samples": int(len(indices)),
        "available_samples": int(len(y)),
        "model": model_scores,
        "baselines": {
            "uniform": uniform_scores,
            "maturity_aware_expanding_prior": prior_scores,
        },
        "regimes": regime_scores,
        "interpretation": (
            "Each forecast is scored only after maturity. Baseline priors use only "
            "earlier forecasts whose outcomes had resolved by the current forecast origin."
        ),
    }
