from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    f1_score,
    log_loss,
)
from sklearn.preprocessing import label_binarize

from app.models.train_baseline import (
    CLASS_TO_ID,
    NON_FEATURE_COLUMNS,
    multiclass_brier_score,
)
from app.prediction.labels import HORIZON_BARS

logger = logging.getLogger("calibrate-selective")
CLASS_NAMES = ("bearish", "neutral", "bullish")


def temperature_scale(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    if temperature <= 0:
        raise ValueError("temperature must be positive")
    logits = np.log(np.clip(probabilities, 1e-12, 1.0)) / temperature
    logits -= logits.max(axis=1, keepdims=True)
    scaled = np.exp(logits)
    return scaled / scaled.sum(axis=1, keepdims=True)


def fit_temperature(probabilities: np.ndarray, y_true: np.ndarray) -> float:
    result = minimize_scalar(
        lambda value: log_loss(
            y_true, temperature_scale(probabilities, float(value)), labels=[0, 1, 2]
        ),
        bounds=(0.05, 10.0),
        method="bounded",
        options={"xatol": 1e-4},
    )
    return float(result.x)


def fit_isotonic(probabilities: np.ndarray, y_true: np.ndarray) -> list[IsotonicRegression]:
    binary = label_binarize(y_true, classes=[0, 1, 2])
    calibrators = []
    for class_index in range(3):
        calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
        calibrator.fit(probabilities[:, class_index], binary[:, class_index])
        calibrators.append(calibrator)
    return calibrators


def apply_isotonic(
    probabilities: np.ndarray, calibrators: list[IsotonicRegression]
) -> np.ndarray:
    calibrated = np.column_stack([
        calibrators[index].predict(probabilities[:, index]) for index in range(3)
    ])
    calibrated = np.clip(calibrated, 1e-8, 1.0)
    return calibrated / calibrated.sum(axis=1, keepdims=True)


def expected_calibration_error(
    y_true: np.ndarray, probabilities: np.ndarray, bins: int = 15
) -> float:
    confidence = probabilities.max(axis=1)
    correct = (probabilities.argmax(axis=1) == y_true).astype(float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    result = 0.0
    for index in range(bins):
        mask = (confidence > edges[index]) & (confidence <= edges[index + 1])
        if mask.any():
            result += float(mask.mean()) * abs(
                float(correct[mask].mean()) - float(confidence[mask].mean())
            )
    return result


def classification_metrics(y_true: np.ndarray, probabilities: np.ndarray) -> dict:
    predicted = probabilities.argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(y_true, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predicted)),
        "macro_f1": float(f1_score(y_true, predicted, average="macro", zero_division=0)),
        "log_loss": float(log_loss(y_true, probabilities, labels=[0, 1, 2])),
        "brier": multiclass_brier_score(y_true, probabilities),
        "ece_top_label_15_bins": expected_calibration_error(y_true, probabilities),
        "classification_report": classification_report(
            y_true, predicted, labels=[0, 1, 2], target_names=CLASS_NAMES,
            output_dict=True, zero_division=0,
        ),
    }


def tune_coverage_threshold(probabilities: np.ndarray, target_coverage: float) -> float:
    if not 0.0 < target_coverage <= 1.0:
        raise ValueError("target_coverage must be in (0, 1]")
    confidence = probabilities.max(axis=1)
    return float(np.quantile(confidence, 1.0 - target_coverage, method="higher"))


def selective_test_metrics(
    y_true: np.ndarray, probabilities: np.ndarray, threshold: float
) -> dict:
    raw = probabilities.argmax(axis=1)
    covered = probabilities.max(axis=1) >= threshold
    selected = raw[covered]
    actual = y_true[covered]
    result = {
        "threshold": float(threshold),
        "coverage": float(covered.mean()),
        "abstention_rate": float((~covered).mean()),
        "selected_rows": int(covered.sum()),
        "abstained_rows": int((~covered).sum()),
        "class_prediction_counts": {
            CLASS_NAMES[index]: int((selected == index).sum()) for index in range(3)
        },
    }
    if covered.any():
        result.update({
            "selective_accuracy": float(accuracy_score(actual, selected)),
            "selective_balanced_accuracy": float(balanced_accuracy_score(actual, selected)),
            "selective_macro_f1": float(
                f1_score(actual, selected, average="macro", zero_division=0)
            ),
            "classification_report": classification_report(
                actual, selected, labels=[0, 1, 2], target_names=CLASS_NAMES,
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


def evaluate_horizon(
    dataset_path: Path,
    horizon: str,
    output_dir: Path,
    target_coverages: tuple[float, ...] = (0.50, 0.70, 0.90),
) -> dict:
    frame = pd.read_parquet(dataset_path)
    target = f"direction_{horizon}"
    quality = f"future_complete_{horizon}"
    required = {"history_complete_50", quality, target}
    if not required.issubset(frame.columns):
        raise ValueError(f"Dataset missing columns: {sorted(required - set(frame.columns))}")

    features = [
        column for column in frame.select_dtypes(include=[np.number]).columns
        if column not in NON_FEATURE_COLUMNS
    ]
    usable = frame.dropna(subset=features + [target]).copy()
    usable = usable[
        usable["history_complete_50"].astype(bool) & usable[quality].astype(bool)
    ].copy()
    usable[target] = usable[target].astype(int)
    usable = usable[usable[target].isin(CLASS_TO_ID)].reset_index(drop=True)

    count = len(usable)
    purge = HORIZON_BARS[horizon]
    train_end = int(count * 0.60)
    early_end = int(count * 0.70)
    calibration_end = int(count * 0.85)
    train = usable.iloc[:train_end].copy()
    early = usable.iloc[train_end + purge:early_end].copy()
    calibration = usable.iloc[early_end + purge:calibration_end].copy()
    test = usable.iloc[calibration_end + purge:].copy()
    if min(len(train), len(early), len(calibration), len(test)) < 100:
        raise ValueError(f"Insufficient partition sizes for horizon {horizon}")
    y_train = train[target].map(CLASS_TO_ID).to_numpy(dtype=int)
    y_early = early[target].map(CLASS_TO_ID).to_numpy(dtype=int)
    y_calibration = calibration[target].map(CLASS_TO_ID).to_numpy(dtype=int)
    y_test = test[target].map(CLASS_TO_ID).to_numpy(dtype=int)
    majority_class = int(np.bincount(y_train, minlength=3).argmax())
    majority_baseline = {
        "predicted_class": CLASS_NAMES[majority_class],
        "accuracy": float(accuracy_score(y_test, np.full(len(y_test), majority_class))),
        "balanced_accuracy": 1.0 / 3.0,
    }
    if set(np.unique(y_train)) != {0, 1, 2}:
        raise ValueError(f"Training partition lacks classes for {horizon}")

    model = lgb.LGBMClassifier(
        objective="multiclass", num_class=3, n_estimators=1500,
        learning_rate=0.03, num_leaves=31, min_child_samples=40,
        subsample=0.85, colsample_bytree=0.85, reg_lambda=2.0,
        class_weight="balanced", random_state=42, n_jobs=4, verbosity=-1,
    )
    model.fit(
        train[features], y_train, eval_X=early[features], eval_y=y_early,
        eval_metric="multi_logloss",
        callbacks=[lgb.early_stopping(100, verbose=False), lgb.log_evaluation(0)],
    )
    raw_calibration = model.predict_proba(calibration[features])
    raw_test = model.predict_proba(test[features])

    temperature = fit_temperature(raw_calibration, y_calibration)
    temp_calibration = temperature_scale(raw_calibration, temperature)
    temp_test = temperature_scale(raw_test, temperature)

    isotonic_models = fit_isotonic(raw_calibration, y_calibration)
    iso_calibration = apply_isotonic(raw_calibration, isotonic_models)
    iso_test = apply_isotonic(raw_test, isotonic_models)

    calibration_metrics = {
        "raw": classification_metrics(y_calibration, raw_calibration),
        "temperature": classification_metrics(y_calibration, temp_calibration),
        "isotonic": classification_metrics(y_calibration, iso_calibration),
    }
    test_metrics = {
        "raw": classification_metrics(y_test, raw_test),
        "temperature": classification_metrics(y_test, temp_test),
        "isotonic": classification_metrics(y_test, iso_test),
    }
    selective = {}
    for method, calibration_probabilities, test_probabilities in (
        ("raw", raw_calibration, raw_test),
        ("temperature", temp_calibration, temp_test),
        ("isotonic", iso_calibration, iso_test),
    ):
        selective[method] = {}
        for coverage in target_coverages:
            threshold = tune_coverage_threshold(calibration_probabilities, coverage)
            selective[method][str(coverage)] = selective_test_metrics(
                y_test, test_probabilities, threshold
            )

    result = {
        "horizon": horizon,
        "dataset": str(dataset_path),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "methodology": {
            "split": "chronological 60% train / 10% early-stopping / 15% calibration / 15% final test",
            "purge_bars_between_partitions": purge,
            "train_rows": len(train), "early_stopping_rows": len(early),
            "calibration_rows": len(calibration), "test_rows": len(test),
            "feature_count": len(features),
            "best_iteration": int(model.best_iteration_ or model.n_estimators),
            "target_coverages": list(target_coverages),
            "threshold_fit": "confidence quantiles on calibration partition; frozen before final test",
        },
        "calibration": {
            "temperature": temperature,
            "calibration_partition_metrics": calibration_metrics,
            "final_test_metrics": test_metrics,
        },
        "selective_final_test": selective,
        "majority_baseline_final_test": majority_baseline,
        "class_distribution": {
            "calibration": {CLASS_NAMES[index]: int((y_calibration == index).sum()) for index in range(3)},
            "test": {CLASS_NAMES[index]: int((y_test == index).sum()) for index in range(3)},
        },
        "notes": [
            "Isotonic is one-vs-rest and renormalized; it can overfit small calibration partitions.",
            "Calibration and confidence thresholds are fitted without final-test labels.",
            "Final test is evaluated once for this experiment; do not tune methods based on these results.",
            "Top-label ECE is a diagnostic and does not establish full multiclass calibration.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{dataset_path.stem}_{horizon}_calibration_selective.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare probability calibration and selective prediction on a final chronological holdout."
    )
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--horizon", choices=tuple(HORIZON_BARS), required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("models/evaluations"))
    parser.add_argument("--target-coverages", type=float, nargs="+", default=[0.50, 0.70, 0.90])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = evaluate_horizon(
        args.dataset, args.horizon, args.output_dir, tuple(args.target_coverages)
    )
    metric_keys = ("accuracy", "balanced_accuracy", "log_loss", "brier", "ece_top_label_15_bins")
    compact = {
        "horizon": result["horizon"],
        "methodology": result["methodology"],
        "majority_baseline_final_test": result["majority_baseline_final_test"],
        "temperature": result["calibration"]["temperature"],
        "final_test": {
            method: {key: metrics[key] for key in metric_keys}
            for method, metrics in result["calibration"]["final_test_metrics"].items()
        },
        "raw_selective_test": {
            coverage: {
                key: result["selective_final_test"]["raw"][coverage][key]
                for key in ("threshold", "coverage", "abstention_rate", "selective_accuracy",
                            "selective_balanced_accuracy", "selective_macro_f1")
            }
            for coverage in ("0.5", "0.7", "0.9")
        },
    }
    print(json.dumps(compact, indent=2))


if __name__ == "__main__":
    main()
