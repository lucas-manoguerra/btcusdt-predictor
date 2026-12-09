from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    f1_score,
    log_loss,
)

from app.prediction.labels import HORIZON_BARS

logger = logging.getLogger("baseline-trainer")
CLASS_TO_ID = {-1: 0, 0: 1, 1: 2}
ID_TO_CLASS = {value: key for key, value in CLASS_TO_ID.items()}
NON_FEATURE_COLUMNS = {
    "open_time", "open", "high", "low", "close", "volume",
    "history_complete_50",
    *[f"future_complete_{name}" for name in HORIZON_BARS],
    *[f"future_log_return_{name}" for name in HORIZON_BARS],
    *[f"neutral_band_{name}" for name in HORIZON_BARS],
    *[f"direction_{name}" for name in HORIZON_BARS],
}


def chronological_purged_split(
    frame: pd.DataFrame,
    horizon_bars: int,
    train_fraction: float = 0.70,
    validation_fraction: float = 0.15,
):
    count = len(frame)
    train_end = int(count * train_fraction)
    validation_end = int(count * (train_fraction + validation_fraction))
    validation_start = train_end + horizon_bars
    test_start = validation_end + horizon_bars

    if train_end < 100 or validation_start >= validation_end or test_start >= count:
        raise ValueError(
            f"Insufficient labeled rows ({count}) for horizon purge ({horizon_bars} bars). "
            "Collect more history before training."
        )
    return (
        frame.iloc[:train_end].copy(),
        frame.iloc[validation_start:validation_end].copy(),
        frame.iloc[test_start:].copy(),
    )


def multiclass_brier_score(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    one_hot = np.eye(3, dtype=float)[y_true.astype(int)]
    return float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))


def train_one(dataset_path: Path, horizon: str, output_dir: Path) -> dict:
    if horizon not in HORIZON_BARS:
        raise ValueError(f"Unknown horizon: {horizon}")
    frame = pd.read_parquet(dataset_path)
    target_column = f"direction_{horizon}"
    future_quality_column = f"future_complete_{horizon}"
    required_quality = {"history_complete_50", future_quality_column}
    if target_column not in frame or not required_quality.issubset(frame.columns):
        raise ValueError(
            f"Dataset must contain {target_column} and quality columns "
            f"{sorted(required_quality)}. Rebuild the dataset with the current version."
        )

    feature_columns = [
        column for column in frame.select_dtypes(include=[np.number]).columns
        if column not in NON_FEATURE_COLUMNS
    ]
    if not feature_columns:
        raise ValueError("No numeric feature columns found")

    usable = frame.dropna(subset=feature_columns + [target_column]).copy()
    usable = usable[
        usable["history_complete_50"].astype(bool)
        & usable[future_quality_column].astype(bool)
    ]
    usable[target_column] = usable[target_column].astype(int)
    usable = usable[usable[target_column].isin(CLASS_TO_ID)].reset_index(drop=True)
    if len(usable) < 1000:
        raise ValueError(
            f"Only {len(usable)} complete, gap-free rows available; require at least 1000 "
            "for an initial baseline."
        )

    train, validation, test = chronological_purged_split(
        usable, HORIZON_BARS[horizon]
    )
    y_train = train[target_column].map(CLASS_TO_ID)
    y_validation = validation[target_column].map(CLASS_TO_ID)
    y_test = test[target_column].map(CLASS_TO_ID)
    if set(y_train.unique()) != {0, 1, 2}:
        raise ValueError(
            f"Training partition does not contain all three classes: "
            f"{sorted(train[target_column].unique())}"
        )

    model = lgb.LGBMClassifier(
        objective="multiclass",
        num_class=3,
        n_estimators=1500,
        learning_rate=0.03,
        num_leaves=31,
        max_depth=-1,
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
        train[feature_columns],
        y_train,
        eval_X=validation[feature_columns],
        eval_y=y_validation,
        eval_metric="multi_logloss",
        callbacks=[lgb.early_stopping(100, verbose=False), lgb.log_evaluation(0)],
    )

    probabilities = model.predict_proba(test[feature_columns])
    predictions = probabilities.argmax(axis=1)

    # A train-only majority-class baseline makes the model's incremental value
    # explicit and avoids comparing against a baseline fitted on test data.
    majority = DummyClassifier(strategy="most_frequent")
    majority.fit(train[feature_columns], y_train)
    majority_probabilities = majority.predict_proba(test[feature_columns])
    majority_predictions = majority.predict(test[feature_columns])
    majority_metrics = {
        "accuracy": float(accuracy_score(y_test, majority_predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y_test, majority_predictions)),
        "macro_f1": float(
            f1_score(y_test, majority_predictions, average="macro", zero_division=0)
        ),
        "multiclass_log_loss": float(
            log_loss(y_test, majority_probabilities, labels=[0, 1, 2])
        ),
        "multiclass_brier": multiclass_brier_score(
            y_test.to_numpy(), majority_probabilities
        ),
        "predicted_class": int(majority_predictions[0]),
    }
    metrics = {
        "rows_total": int(len(usable)),
        "rows_train": int(len(train)),
        "rows_validation": int(len(validation)),
        "rows_test": int(len(test)),
        "purge_bars": HORIZON_BARS[horizon],
        "best_iteration": int(model.best_iteration_ or model.n_estimators),
        "accuracy": float(accuracy_score(y_test, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y_test, predictions)),
        "macro_f1": float(f1_score(y_test, predictions, average="macro", zero_division=0)),
        "multiclass_log_loss": float(log_loss(y_test, probabilities, labels=[0, 1, 2])),
        "multiclass_brier": multiclass_brier_score(y_test.to_numpy(), probabilities),
        "classification_report": classification_report(
            y_test, predictions, labels=[0, 1, 2],
            target_names=["bearish", "neutral", "bullish"],
            output_dict=True, zero_division=0,
        ),
        "majority_baseline": majority_metrics,
        "accuracy_delta_vs_majority": float(accuracy_score(y_test, predictions)) - majority_metrics["accuracy"],
        "balanced_accuracy_delta_vs_majority": float(balanced_accuracy_score(y_test, predictions)) - majority_metrics["balanced_accuracy"],
        "test_class_distribution": {
            str(ID_TO_CLASS[key]): int(value)
            for key, value in y_test.value_counts().sort_index().items()
        },
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    model_stem = f"{dataset_path.stem}_{horizon}_lightgbm"
    model_path = output_dir / f"{model_stem}.txt"
    metrics_path = output_dir / f"{model_stem}_metrics.json"
    model.booster_.save_model(str(model_path))
    metadata = {
        "model": "LightGBM multiclass baseline",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dataset": str(dataset_path),
        "target": target_column,
        "class_mapping": {"-1": "bearish", "0": "neutral", "1": "bullish"},
        "feature_columns": feature_columns,
        "metrics": metrics,
    }
    metrics_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    logger.info("Saved model: %s", model_path)
    logger.info(
        "Test metrics: accuracy=%.4f balanced_accuracy=%.4f macro_f1=%.4f "
        "log_loss=%.4f brier=%.4f",
        metrics["accuracy"], metrics["balanced_accuracy"], metrics["macro_f1"],
        metrics["multiclass_log_loss"], metrics["multiclass_brier"],
    )
    return metadata


def main():
    parser = argparse.ArgumentParser(description="Train a purged LightGBM baseline.")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--horizon", choices=tuple(HORIZON_BARS), required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("models/artifacts"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    result = train_one(args.dataset, args.horizon, args.output_dir)
    print(json.dumps(result["metrics"], indent=2))


if __name__ == "__main__":
    main()
