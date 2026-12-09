from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.models.selective_prediction import selective_metrics, tune_class_thresholds
from app.models.train_baseline import (
    CLASS_TO_ID,
    ID_TO_CLASS,
    NON_FEATURE_COLUMNS,
    multiclass_brier_score,
)
from app.prediction.labels import HORIZON_BARS, build_direction_labels

logger = logging.getLogger("label-balance-analysis")


def _class_weights(y: pd.Series, strategy: str):
    counts = y.value_counts().reindex([0, 1, 2], fill_value=0).astype(float)
    if (counts == 0).any():
        raise ValueError("Every training fold must contain all three classes")
    if strategy == "none":
        return None
    balanced = len(y) / (3.0 * counts)
    if strategy == "balanced":
        return {int(key): float(value) for key, value in balanced.items()}
    if strategy == "sqrt_balanced":
        weights = np.sqrt(balanced)
        weights /= np.average(weights, weights=counts)
        return {int(key): float(value) for key, value in weights.items()}
    raise ValueError(f"Unknown weighting strategy: {strategy}")


def _temperature_scale(probabilities: np.ndarray, temperature: float) -> np.ndarray:
    logits = np.log(np.clip(probabilities, 1e-12, 1.0))
    logits = logits / temperature
    logits -= logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    return exp / exp.sum(axis=1, keepdims=True)


def _fit_temperature(y: pd.Series, probabilities: np.ndarray) -> float:
    def objective(log_temperature: float) -> float:
        temperature = float(np.exp(log_temperature))
        calibrated = _temperature_scale(probabilities, temperature)
        return float(log_loss(y, calibrated, labels=[0, 1, 2]))

    result = minimize_scalar(
        objective, bounds=(np.log(0.25), np.log(4.0)),
        method="bounded", options={"xatol": 1e-3},
    )
    return float(np.exp(result.x))


def _metrics(y: pd.Series, probabilities: np.ndarray) -> dict:
    predicted = probabilities.argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(y, predicted)),
        "balanced_accuracy": float(balanced_accuracy_score(y, predicted)),
        "macro_f1": float(f1_score(y, predicted, average="macro", zero_division=0)),
        "log_loss": float(log_loss(y, probabilities, labels=[0, 1, 2])),
        "brier": multiclass_brier_score(y.to_numpy(), probabilities),
        "true_class_share": {
            str(ID_TO_CLASS[int(k)]): float(v)
            for k, v in y.value_counts(normalize=True).sort_index().items()
        },
        "predicted_class_share": {
            str(ID_TO_CLASS[int(k)]): float(v)
            for k, v in pd.Series(predicted).value_counts(normalize=True).sort_index().items()
        },
    }


def analyze_label_balance(
    dataset_path: Path,
    horizon: str,
    folds: int = 4,
    initial_train_fraction: float = 0.50,
    test_fraction: float = 0.10,
    neutral_floor: float = 0.0005,
    volatility_multiplier: float = 1.0,
) -> dict:
    if horizon not in HORIZON_BARS:
        raise ValueError(f"Unknown horizon: {horizon}")
    if folds < 1 or not 0 < initial_train_fraction < 1 or not 0 < test_fraction < 1:
        raise ValueError("Invalid walk-forward split configuration")
    if initial_train_fraction + folds * test_fraction > 1:
        raise ValueError("Initial train fraction plus test folds cannot exceed 1")

    frame = pd.read_parquet(dataset_path)
    target = f"direction_{horizon}"
    future_quality = f"future_complete_{horizon}"
    required = {"close", "history_complete_50", future_quality}
    if not required.issubset(frame.columns):
        raise ValueError(f"Dataset missing columns: {sorted(required - set(frame.columns))}")

    labels = build_direction_labels(
        frame, horizons={horizon: HORIZON_BARS[horizon]},
        neutral_floor=neutral_floor, volatility_multiplier=volatility_multiplier,
    )
    frame[target] = labels[target]
    features = [
        column for column in frame.select_dtypes(include=[np.number]).columns
        if column not in NON_FEATURE_COLUMNS
    ]
    usable = frame.dropna(subset=features + [target]).copy()
    usable = usable[
        usable["history_complete_50"].astype(bool)
        & usable[future_quality].astype(bool)
    ].copy()
    usable[target] = usable[target].astype(int)
    usable = usable[usable[target].isin(CLASS_TO_ID)].reset_index(drop=True)

    # Keep the timestamp alongside each sample so every fold's date range is auditable.
    n_rows = len(usable)
    purge = HORIZON_BARS[horizon]
    fold_results = []
    for fold_index in range(folds):
        test_start = int(n_rows * (initial_train_fraction + fold_index * test_fraction))
        test_end = min(int(n_rows * (initial_train_fraction + (fold_index + 1) * test_fraction)), n_rows)
        test = usable.iloc[test_start:test_end].copy()
        past = usable.iloc[:max(0, test_start - purge)].copy()
        if len(test) < 50 or len(past) < 200:
            raise ValueError(f"Fold {fold_index + 1} has insufficient train/test rows")

        train_end = int(len(past) * 0.80)
        train = past.iloc[:train_end].copy()
        validation = past.iloc[train_end + purge:].copy()
        if validation.empty:
            raise ValueError(f"Fold {fold_index + 1} has empty validation set")

        y_train = train[target].map(CLASS_TO_ID)
        y_validation = validation[target].map(CLASS_TO_ID)
        y_test = test[target].map(CLASS_TO_ID)
        if set(y_train.unique()) != {0, 1, 2}:
            fold_results.append({
                "fold": fold_index + 1, "status": "skipped",
                "reason": f"Training partition lacks classes: {sorted(train[target].unique())}",
            })
            continue

        strategies = {}
        for strategy in ("none", "sqrt_balanced", "balanced"):
            model = make_pipeline(
                StandardScaler(),
                LogisticRegression(
                    C=0.1, class_weight=_class_weights(y_train, strategy),
                    max_iter=1000, solver="lbfgs", random_state=42,
                ),
            )
            model.fit(train[features], y_train)
            validation_probabilities = model.predict_proba(validation[features])
            test_probabilities = model.predict_proba(test[features])

            # Temperature is fitted only on validation and then frozen for test.
            temperature = _fit_temperature(y_validation, validation_probabilities)
            calibrated_validation = _temperature_scale(validation_probabilities, temperature)
            calibrated_test = _temperature_scale(test_probabilities, temperature)
            thresholds = tune_class_thresholds(calibrated_validation)
            selective_test = selective_metrics(y_test.to_numpy(), calibrated_test, thresholds)
            strategies[strategy] = {
                "class_weights": _class_weights(y_train, strategy),
                "temperature": temperature,
                "validation_log_loss_before": float(log_loss(y_validation, validation_probabilities, labels=[0, 1, 2])),
                "validation_log_loss_after": float(log_loss(
                    y_validation, _temperature_scale(validation_probabilities, temperature), labels=[0, 1, 2]
                )),
                "test_uncalibrated": _metrics(y_test, test_probabilities),
                "test_temperature_calibrated": _metrics(y_test, calibrated_test),
                "test_selective": selective_test,
            }

        distribution = {}
        for name, part in (("train", train), ("validation", validation), ("test", test)):
            counts = part[target].value_counts().reindex([-1, 0, 1], fill_value=0)
            distribution[name] = {
                "rows": int(len(part)),
                "class_counts": {str(int(k)): int(v) for k, v in counts.items()},
                "class_shares": {str(int(k)): float(v) for k, v in (counts / len(part)).items()},
            }

        fold_results.append({
            "fold": fold_index + 1, "status": "evaluated",
            "date_ranges": {
                "train_start": str(train["open_time"].min()),
                "train_end": str(train["open_time"].max()),
                "validation_start": str(validation["open_time"].min()),
                "validation_end": str(validation["open_time"].max()),
                "test_start": str(test["open_time"].min()),
                "test_end": str(test["open_time"].max()),
            },
            "purge_bars": purge,
            "class_distribution": distribution,
            "strategies": strategies,
        })
        logger.info("Completed fold %s/%s", fold_index + 1, folds)

    evaluated = [fold for fold in fold_results if fold["status"] == "evaluated"]
    summary = {"evaluated_folds": len(evaluated), "skipped_folds": len(fold_results) - len(evaluated)}
    for strategy in ("none", "sqrt_balanced", "balanced"):
        for calibration in ("test_uncalibrated", "test_temperature_calibrated"):
            for metric in ("accuracy", "balanced_accuracy", "macro_f1", "log_loss", "brier"):
                values = [fold["strategies"][strategy][calibration][metric] for fold in evaluated]
                if values:
                    summary[f"{strategy}_{calibration}_{metric}_mean"] = float(np.mean(values))
                    summary[f"{strategy}_{calibration}_{metric}_std"] = float(np.std(values))

    return {
        "dataset": str(dataset_path), "horizon": horizon,
        "neutral_floor": neutral_floor, "volatility_multiplier": volatility_multiplier,
        "rows_eligible": n_rows, "feature_count": len(features),
        "folds": fold_results, "summary": summary,
        "notes": [
            "Weighting strategies are none, square-root inverse frequency, and inverse frequency.",
            "Temperature scaling is fitted on each fold's validation partition only; test is untouched.",
            "Temperature scaling changes probability calibration, not argmax class predictions.",
            "Per-class confidence thresholds are optimized on validation only; test is used once for evaluation.",
            "Selective predictions abstain when the predicted class confidence is below its frozen threshold.",
            "This experiment does not select a final model or modify the target definition.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze label drift, class weights, and probability calibration.")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--horizon", choices=tuple(HORIZON_BARS), required=True)
    parser.add_argument("--folds", type=int, default=4)
    parser.add_argument("--initial-train-fraction", type=float, default=0.50)
    parser.add_argument("--test-fraction", type=float, default=0.10)
    parser.add_argument("--neutral-floor", type=float, default=0.0005)
    parser.add_argument("--volatility-multiplier", type=float, default=1.0)
    parser.add_argument("--output-dir", type=Path, default=Path("models/evaluations"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = analyze_label_balance(
        args.dataset, args.horizon, folds=args.folds,
        initial_train_fraction=args.initial_train_fraction,
        test_fraction=args.test_fraction, neutral_floor=args.neutral_floor,
        volatility_multiplier=args.volatility_multiplier,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / f"{args.dataset.stem}_{args.horizon}_label_balance.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"summary": result["summary"], "folds": result["folds"]}, indent=2))
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()
