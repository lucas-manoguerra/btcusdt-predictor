from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize_scalar
from sklearn.metrics import log_loss

CLASS_ORDER = (0, 1, 2)


def apply_temperature(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    values = np.asarray(probabilities, dtype=float)
    if values.ndim != 2 or values.shape[1] != 3:
        raise ValueError("Expected an Nx3 probability matrix")
    if not np.isfinite(values).all() or temperature <= 0:
        raise ValueError("Probabilities and temperature must be finite and valid")
    logits = np.log(np.clip(values, 1e-9, 1.0)) / temperature
    logits -= logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    return exp / exp.sum(axis=1, keepdims=True)


def multiclass_brier(probabilities: np.ndarray, labels: np.ndarray) -> float:
    one_hot = np.eye(3)[np.asarray(labels, dtype=int)]
    return float(np.mean(np.sum((np.asarray(probabilities) - one_hot) ** 2, axis=1)))


@dataclass(frozen=True)
class CalibrationEvaluation:
    accepted: bool
    temperature: float
    sample_count: int
    train_count: int
    validation_count: int
    raw_log_loss: float
    calibrated_log_loss: float
    raw_brier: float
    calibrated_brier: float
    reason: str


def evaluate_temperature(
    probabilities: np.ndarray,
    labels: np.ndarray,
    min_samples: int = 100,
    min_relative_improvement: float = 0.005,
) -> CalibrationEvaluation:
    probs = np.asarray(probabilities, dtype=float)
    target = np.asarray(labels, dtype=int)
    if probs.ndim != 2 or probs.shape[1] != 3 or len(target) != len(probs):
        raise ValueError("Mismatched multiclass probability and label arrays")
    if len(target) < min_samples:
        raise ValueError(f"Need at least {min_samples} matured forecasts")
    if not np.isfinite(probs).all() or not np.isin(target, CLASS_ORDER).all():
        raise ValueError("Invalid probabilities or class labels")
    probs = np.clip(probs, 1e-9, 1.0)
    probs /= probs.sum(axis=1, keepdims=True)

    split = int(len(target) * 0.70)
    if split < 50 or len(target) - split < 30:
        raise ValueError("Insufficient chronological train/validation samples")
    train_p, valid_p = probs[:split], probs[split:]
    train_y, valid_y = target[:split], target[split:]

    def objective(log_temperature: float) -> float:
        candidate = apply_temperature(train_p, float(np.exp(log_temperature)))
        return float(log_loss(train_y, candidate, labels=CLASS_ORDER))

    result = minimize_scalar(objective, bounds=(-2.3, 2.3), method="bounded")
    temperature = float(np.exp(result.x))
    raw_ll = float(log_loss(valid_y, valid_p, labels=CLASS_ORDER))
    calibrated = apply_temperature(valid_p, temperature)
    calibrated_ll = float(log_loss(valid_y, calibrated, labels=CLASS_ORDER))
    raw_brier = multiclass_brier(valid_p, valid_y)
    calibrated_brier = multiclass_brier(calibrated, valid_y)
    ll_improvement = (raw_ll - calibrated_ll) / max(raw_ll, 1e-12)
    brier_improvement = (raw_brier - calibrated_brier) / max(raw_brier, 1e-12)
    accepted = (
        result.success
        and np.isfinite(temperature)
        and 0.05 <= temperature <= 20.0
        and ll_improvement >= min_relative_improvement
        and brier_improvement > 0
    )
    return CalibrationEvaluation(
        accepted=bool(accepted),
        temperature=temperature,
        sample_count=len(target),
        train_count=split,
        validation_count=len(target) - split,
        raw_log_loss=raw_ll,
        calibrated_log_loss=calibrated_ll,
        raw_brier=raw_brier,
        calibrated_brier=calibrated_brier,
        reason=(
            "temporal_holdout_improved" if accepted else "no_consistent_out_of_sample_improvement"
        ),
    )
