from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.models.train_baseline import (
    CLASS_TO_ID,
    ID_TO_CLASS,
    NON_FEATURE_COLUMNS,
    multiclass_brier_score,
)
from app.prediction.labels import HORIZON_BARS, build_direction_labels

logger = logging.getLogger("model-comparison")
MODEL_NAMES = ("logistic_regression", "hist_gradient_boosting", "lightgbm", "majority_baseline")


def _metrics(y_true: pd.Series, probabilities: np.ndarray) -> dict:
    predictions = probabilities.argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predictions)),
        "macro_f1": float(f1_score(y_true, predictions, average="macro", zero_division=0)),
        "log_loss": float(log_loss(y_true, probabilities, labels=[0, 1, 2])),
        "brier": multiclass_brier_score(y_true.to_numpy(), probabilities),
        "class_distribution": {
            str(ID_TO_CLASS[key]): int(value)
            for key, value in y_true.value_counts().sort_index().items()
        },
    }


def _models(seed: int) -> dict:
    return {
        "logistic_regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(
                C=0.1, class_weight="balanced", max_iter=1000,
                solver="lbfgs", random_state=seed,
            ),
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            learning_rate=0.08, max_iter=250, max_leaf_nodes=31,
            min_samples_leaf=40, l2_regularization=2.0,
            class_weight="balanced", early_stopping=False, random_state=seed,
        ),
        "lightgbm": lgb.LGBMClassifier(
            objective="multiclass", num_class=3, n_estimators=1500,
            learning_rate=0.03, num_leaves=31, min_child_samples=40,
            subsample=0.85, colsample_bytree=0.85, reg_lambda=2.0,
            class_weight="balanced", random_state=seed, n_jobs=-1, verbosity=-1,
        ),
        "majority_baseline": DummyClassifier(strategy="most_frequent"),
    }


def compare_models(
    dataset_path: Path,
    horizon: str,
    folds: int = 4,
    initial_train_fraction: float = 0.50,
    test_fraction: float = 0.10,
    neutral_floor: float = 0.0005,
    volatility_multiplier: float = 1.0,
    importance_repeats: int = 3,
) -> dict:
    if horizon not in HORIZON_BARS:
        raise ValueError(f"Unknown horizon: {horizon}")
    if folds < 1 or not 0 < initial_train_fraction < 1 or not 0 < test_fraction < 1:
        raise ValueError("Invalid walk-forward split configuration")
    if initial_train_fraction + folds * test_fraction > 1.0:
        raise ValueError("Initial train fraction plus all test folds cannot exceed 1")
    if importance_repeats < 0:
        raise ValueError("importance_repeats cannot be negative")

    frame = pd.read_parquet(dataset_path)
    target = f"direction_{horizon}"
    future_quality = f"future_complete_{horizon}"
    required = {"history_complete_50", future_quality, target}
    if not required.issubset(frame.columns):
        raise ValueError(f"Dataset missing columns: {sorted(required - set(frame.columns))}")

    frame[target] = build_direction_labels(
        frame, horizons={horizon: HORIZON_BARS[horizon]},
        neutral_floor=neutral_floor, volatility_multiplier=volatility_multiplier,
    )[target]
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

    n_rows = len(usable)
    purge = HORIZON_BARS[horizon]
    fold_results: list[dict] = []
    importance_values: dict[str, list[np.ndarray]] = {
        name: [] for name in MODEL_NAMES if name != "majority_baseline"
    }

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
        if validation.empty or test.empty:
            raise ValueError(f"Fold {fold_index + 1} has an empty validation/test set")

        y_train = train[target].map(CLASS_TO_ID)
        y_validation = validation[target].map(CLASS_TO_ID)
        y_test = test[target].map(CLASS_TO_ID)
        if set(y_train.unique()) != {0, 1, 2}:
            fold_results.append({
                "fold": fold_index + 1, "status": "skipped",
                "reason": f"Training partition lacks classes: {sorted(train[target].unique())}",
                "train_rows": len(train), "validation_rows": len(validation),
                "test_rows": len(test), "purge_bars": purge,
            })
            continue

        results: dict = {}
        fitted: dict = {}
        for name, model in _models(42).items():
            if name == "lightgbm":
                model.fit(
                    train[features], y_train, eval_X=validation[features],
                    eval_y=y_validation, eval_metric="multi_logloss",
                    callbacks=[lgb.early_stopping(100, verbose=False), lgb.log_evaluation(0)],
                )
            else:
                model.fit(train[features], y_train)
            probabilities = model.predict_proba(test[features])
            results[name] = _metrics(y_test, probabilities)
            fitted[name] = model

            if name != "majority_baseline" and importance_repeats:
                permutation = permutation_importance(
                    model, test[features], y_test, scoring="balanced_accuracy",
                    n_repeats=importance_repeats, random_state=42, n_jobs=1,
                )
                importance_values[name].append(permutation.importances_mean)

        fold_results.append({
            "fold": fold_index + 1, "status": "evaluated",
            "train_rows": len(train), "validation_rows": len(validation),
            "test_rows": len(test), "purge_bars": purge,
            "best_iteration_lightgbm": int(fitted["lightgbm"].best_iteration_ or 1500),
            "models": results,
        })
        logger.info("Completed fold %s/%s", fold_index + 1, folds)

    evaluated = [fold for fold in fold_results if fold["status"] == "evaluated"]
    summary: dict = {"evaluated_folds": len(evaluated), "skipped_folds": len(fold_results) - len(evaluated)}
    for name in MODEL_NAMES:
        for metric in ("accuracy", "balanced_accuracy", "macro_f1", "log_loss", "brier"):
            values = [fold["models"][name][metric] for fold in evaluated]
            if values:
                summary[f"{name}_{metric}_mean"] = float(np.mean(values))
                summary[f"{name}_{metric}_std"] = float(np.std(values))

    importance: dict = {}
    for name, fold_arrays in importance_values.items():
        if not fold_arrays:
            continue
        means = np.mean(np.vstack(fold_arrays), axis=0)
        order = np.argsort(means)[::-1]
        importance[name] = {
            "method": "permutation importance on each out-of-sample fold; scoring=balanced_accuracy",
            "features": [
                {"feature": features[index], "mean_importance": float(means[index])}
                for index in order
            ],
            "negative_or_near_zero_count": int(np.sum(means <= 0.0001)),
        }

    return {
        "dataset": str(dataset_path), "horizon": horizon,
        "neutral_floor": neutral_floor, "volatility_multiplier": volatility_multiplier,
        "rows_eligible": n_rows, "feature_count": len(features),
        "folds": fold_results, "summary": summary, "feature_importance": importance,
        "notes": [
            "All algorithms use identical chronological folds and purging.",
            "Logistic Regression uses standardized features; tree models use original feature scales.",
            "Permutation importance is diagnostic, not a feature-selection decision.",
            "The majority baseline is fitted only on each fold's training partition.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare CPU-friendly classifiers with purged walk-forward evaluation.")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--horizon", choices=tuple(HORIZON_BARS), required=True)
    parser.add_argument("--folds", type=int, default=4)
    parser.add_argument("--initial-train-fraction", type=float, default=0.50)
    parser.add_argument("--test-fraction", type=float, default=0.10)
    parser.add_argument("--neutral-floor", type=float, default=0.0005)
    parser.add_argument("--volatility-multiplier", type=float, default=1.0)
    parser.add_argument("--importance-repeats", type=int, default=3)
    parser.add_argument("--output-dir", type=Path, default=Path("models/evaluations"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = compare_models(
        args.dataset, args.horizon, folds=args.folds,
        initial_train_fraction=args.initial_train_fraction,
        test_fraction=args.test_fraction, neutral_floor=args.neutral_floor,
        volatility_multiplier=args.volatility_multiplier,
        importance_repeats=args.importance_repeats,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / f"{args.dataset.stem}_{args.horizon}_model_comparison.json"
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({"summary": result["summary"], "feature_importance": result["feature_importance"]}, indent=2))
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()
