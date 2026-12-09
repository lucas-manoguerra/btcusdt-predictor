from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, log_loss

from app.models.train_baseline import (
    CLASS_TO_ID,
    ID_TO_CLASS,
    NON_FEATURE_COLUMNS,
    multiclass_brier_score,
)
from app.prediction.labels import HORIZON_BARS, build_direction_labels

logger = logging.getLogger("walk-forward")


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


def evaluate_walk_forward(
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
    if initial_train_fraction + folds * test_fraction > 1.0:
        raise ValueError("Initial train fraction plus all test folds cannot exceed 1")

    frame = pd.read_parquet(dataset_path)
    target = f"direction_{horizon}"
    future_quality = f"future_complete_{horizon}"
    required = {"close", "history_complete_50", future_quality, target}
    if not required.issubset(frame.columns):
        raise ValueError(f"Dataset missing columns: {sorted(required - set(frame.columns))}")

    # Recompute targets for each experiment; features remain unchanged and causal.
    frame[target] = build_direction_labels(
        frame,
        horizons={horizon: HORIZON_BARS[horizon]},
        neutral_floor=neutral_floor,
        volatility_multiplier=volatility_multiplier,
    )[f"direction_{horizon}"]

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
    horizon_bars = HORIZON_BARS[horizon]
    fold_results: list[dict] = []

    for fold_index in range(folds):
        test_start = int(n_rows * (initial_train_fraction + fold_index * test_fraction))
        test_end = min(int(n_rows * (initial_train_fraction + (fold_index + 1) * test_fraction)), n_rows)
        test = usable.iloc[test_start:test_end].copy()
        past = usable.iloc[: max(0, test_start - horizon_bars)].copy()

        if len(test) < 50 or len(past) < 200:
            raise ValueError(f"Fold {fold_index + 1} has insufficient train/test rows")

        train_end = int(len(past) * 0.80)
        validation_start = train_end + horizon_bars
        train = past.iloc[:train_end].copy()
        validation = past.iloc[validation_start:].copy()

        y_train = train[target].map(CLASS_TO_ID)
        y_validation = validation[target].map(CLASS_TO_ID)
        y_test = test[target].map(CLASS_TO_ID)
        if set(y_train.unique()) != {0, 1, 2}:
            fold_results.append({
                "fold": fold_index + 1,
                "status": "skipped",
                "reason": f"Training partition lacks one or more classes: {sorted(train[target].unique())}",
                "train_rows": len(train),
                "validation_rows": len(validation),
                "test_rows": len(test),
                "purge_bars": horizon_bars,
            })
            continue
        if validation.empty or test.empty:
            raise ValueError(f"Fold {fold_index + 1} has an empty validation/test set")

        model = lgb.LGBMClassifier(
            objective="multiclass",
            num_class=3,
            n_estimators=1500,
            learning_rate=0.03,
            num_leaves=31,
            min_child_samples=40,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_lambda=2.0,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
            verbosity=-1,
        )
        model.fit(
            train[features],
            y_train,
            eval_X=validation[features],
            eval_y=y_validation,
            eval_metric="multi_logloss",
            callbacks=[lgb.early_stopping(100, verbose=False), lgb.log_evaluation(0)],
        )

        model_probabilities = model.predict_proba(test[features])
        baseline = DummyClassifier(strategy="most_frequent")
        baseline.fit(train[features], y_train)
        baseline_probabilities = baseline.predict_proba(test[features])

        fold_results.append(
            {
                "fold": fold_index + 1,
                "status": "evaluated",
                "train_rows": len(train),
                "validation_rows": len(validation),
                "test_rows": len(test),
                "purge_bars": horizon_bars,
                "best_iteration": int(model.best_iteration_ or model.n_estimators),
                "lightgbm": _metrics(y_test, model_probabilities),
                "majority_baseline": _metrics(y_test, baseline_probabilities),
            }
        )

    evaluated = [fold for fold in fold_results if fold["status"] == "evaluated"]
    summary = {
        "evaluated_folds": len(evaluated),
        "skipped_folds": len(fold_results) - len(evaluated),
    }
    for model_name in ("lightgbm", "majority_baseline"):
        for metric in ("accuracy", "balanced_accuracy", "macro_f1", "log_loss", "brier"):
            values = [fold[model_name][metric] for fold in evaluated]
            if values:
                summary[f"{model_name}_{metric}_mean"] = float(np.mean(values))
                summary[f"{model_name}_{metric}_std"] = float(np.std(values, ddof=0))
    if evaluated:
        summary["balanced_accuracy_delta_mean"] = (
            summary["lightgbm_balanced_accuracy_mean"]
            - summary["majority_baseline_balanced_accuracy_mean"]
        )
        summary["accuracy_delta_mean"] = (
            summary["lightgbm_accuracy_mean"]
            - summary["majority_baseline_accuracy_mean"]
        )

    return {
        "dataset": str(dataset_path),
        "horizon": horizon,
        "neutral_floor": neutral_floor,
        "volatility_multiplier": volatility_multiplier,
        "rows_eligible": n_rows,
        "folds": fold_results,
        "summary": summary,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate LightGBM with expanding-window purged walk-forward folds."
    )
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--horizon", choices=tuple(HORIZON_BARS), required=True)
    parser.add_argument("--folds", type=int, default=4)
    parser.add_argument("--initial-train-fraction", type=float, default=0.50)
    parser.add_argument("--test-fraction", type=float, default=0.10)
    parser.add_argument("--neutral-floor", type=float, default=0.0005)
    parser.add_argument("--volatility-multiplier", type=float, default=1.0)
    parser.add_argument("--output-dir", type=Path, default=Path("models/evaluations"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    result = evaluate_walk_forward(
        args.dataset,
        args.horizon,
        folds=args.folds,
        initial_train_fraction=args.initial_train_fraction,
        test_fraction=args.test_fraction,
        neutral_floor=args.neutral_floor,
        volatility_multiplier=args.volatility_multiplier,
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / (
        f"{args.dataset.stem}_{args.horizon}_floor{args.neutral_floor:g}_"
        f"vol{args.volatility_multiplier:g}_walk_forward.json"
    )
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"Saved: {output}")


if __name__ == "__main__":
    main()


