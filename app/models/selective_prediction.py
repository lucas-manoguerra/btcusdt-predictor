from __future__ import annotations

import numpy as np
from sklearn.metrics import accuracy_score, balanced_accuracy_score, classification_report, f1_score


def tune_class_thresholds(
    probabilities: np.ndarray,
    target_coverage: float = 0.80,
) -> dict[int, float]:
    """Set per-class confidence cutoffs to target coverage on validation predictions."""
    if not 0.0 < target_coverage <= 1.0:
        raise ValueError("target_coverage must be in (0, 1]")
    predicted_classes = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    thresholds: dict[int, float] = {}
    for class_id in range(probabilities.shape[1]):
        class_confidence = confidence[predicted_classes == class_id]
        if class_confidence.size == 0:
            thresholds[class_id] = 1.01
        else:
            thresholds[class_id] = float(
                np.quantile(class_confidence, 1.0 - target_coverage, method="higher")
            )
    return thresholds


def selective_metrics(
    y_true: np.ndarray,
    probabilities: np.ndarray,
    thresholds: dict[int, float],
) -> dict:
    """Apply frozen per-class thresholds; -2 means abstain/no signal."""
    raw_predictions = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    required = np.array([thresholds[int(label)] for label in raw_predictions])
    predictions = np.where(confidence >= required, raw_predictions, -2)
    covered = predictions != -2
    count = int(covered.sum())
    result = {
        "thresholds": {str(key): float(value) for key, value in thresholds.items()},
        "coverage": float(covered.mean()) if len(covered) else 0.0,
        "abstention_rate": float((~covered).mean()) if len(covered) else 0.0,
        "predicted_rows": count,
        "abstained_rows": int((~covered).sum()),
        "class_prediction_counts": {
            str(class_id): int((predictions == class_id).sum()) for class_id in range(3)
        },
    }
    if count:
        result.update({
            "selective_accuracy": float(accuracy_score(y_true[covered], predictions[covered])),
            "selective_balanced_accuracy": float(
                balanced_accuracy_score(y_true[covered], predictions[covered])
            ),
            "selective_macro_f1": float(
                f1_score(y_true[covered], predictions[covered], average="macro", zero_division=0)
            ),
            "classification_report": classification_report(
                y_true[covered], predictions[covered], labels=[0, 1, 2],
                target_names=["bearish", "neutral", "bullish"],
                output_dict=True, zero_division=0,
            ),
        })
    else:
        result.update({
            "selective_accuracy": None,
            "selective_balanced_accuracy": None,
            "selective_macro_f1": None,
            "classification_report": {},
        })
    return result
