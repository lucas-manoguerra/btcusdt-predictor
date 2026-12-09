from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, log_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.models.train_baseline import (
    CLASS_TO_ID,
    ID_TO_CLASS,
    NON_FEATURE_COLUMNS,
    chronological_purged_split,
)
from app.prediction.labels import HORIZON_BARS, build_direction_labels

logger = logging.getLogger("label-validation-sweep")
DEFAULT_HORIZONS = ("1h", "4h", "24h")
DEFAULT_FLOORS = (0.00025, 0.0005, 0.00075)
DEFAULT_MULTIPLIERS = (0.25, 0.5, 0.75, 1.0)


def class_distribution(values: pd.Series) -> dict[str, float]:
    shares = values.value_counts(normalize=True)
    return {
        name: round(float(shares.get(value, 0.0)), 4)
        for value, name in ((-1, "bearish"), (0, "neutral"), (1, "bullish"))
    }


def validation_metrics(y_true: pd.Series, probabilities: np.ndarray) -> dict:
    predictions = probabilities.argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predictions)),
        "macro_f1": float(f1_score(y_true, predictions, average="macro", zero_division=0)),
        "log_loss": float(log_loss(y_true, probabilities, labels=[0, 1, 2])),
        "predicted_class_distribution": {
            str(ID_TO_CLASS[key]): int(value)
            for key, value in pd.Series(predictions).value_counts().sort_index().items()
        },
    }


def majority_validation_metrics(y_true: pd.Series, majority_class: int) -> dict:
    predictions = np.full(len(y_true), majority_class, dtype=int)
    return {
        "accuracy": float(accuracy_score(y_true, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predictions)),
        "macro_f1": float(f1_score(y_true, predictions, average="macro", zero_division=0)),
        "predicted_class": str(ID_TO_CLASS[majority_class]),
    }

def _validation_models(seed: int) -> dict:
    return {
        "logistic_regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(
                C=0.1, class_weight="balanced", max_iter=1000,
                solver="lbfgs", random_state=seed,
            ),
        ),
        "lightgbm": lgb.LGBMClassifier(
            objective="multiclass", num_class=3, n_estimators=600,
            learning_rate=0.03, num_leaves=31, min_child_samples=40,
            subsample=0.85, colsample_bytree=0.85, reg_lambda=2.0,
            class_weight="balanced", random_state=seed, n_jobs=4, verbosity=-1,
        ),
    }


def evaluate_label_configuration(
    frame: pd.DataFrame,
    horizon: str,
    neutral_floor: float,
    volatility_multiplier: float,
) -> dict:
    if horizon not in HORIZON_BARS:
        raise ValueError(f"Unknown horizon: {horizon}")
    if neutral_floor < 0 or volatility_multiplier < 0:
        raise ValueError("Label thresholds must be non-negative")

    future_quality = f"future_complete_{horizon}"
    if not {"close", "history_complete_50", future_quality}.issubset(frame.columns):
        raise ValueError(f"Dataset is missing required columns for {horizon}")

    target = build_direction_labels(
        frame,
        horizons={horizon: HORIZON_BARS[horizon]},
        neutral_floor=neutral_floor,
        volatility_multiplier=volatility_multiplier,
    )[f"direction_{horizon}"]

    feature_columns = [
        column for column in frame.select_dtypes(include=[np.number]).columns
        if column not in NON_FEATURE_COLUMNS
    ]
    if not feature_columns:
        raise ValueError("No numeric feature columns found")

    usable = frame.dropna(subset=feature_columns).copy()
    usable["_target"] = target.loc[usable.index]
    usable = usable[
        usable["history_complete_50"].astype(bool)
        & usable[future_quality].astype(bool)
        & usable["_target"].notna()
    ].copy()
    usable["_target"] = usable["_target"].astype(int)
    usable = usable[usable["_target"].isin(CLASS_TO_ID)].reset_index(drop=True)

    train, validation, _unused_test = chronological_purged_split(
        usable, HORIZON_BARS[horizon]
    )
    y_train = train["_target"].map(CLASS_TO_ID)
    y_validation = validation["_target"].map(CLASS_TO_ID)
    if set(y_train.unique()) != {0, 1, 2}:
        raise ValueError("Training partition does not contain all three classes")
    if validation.empty:
        raise ValueError("Validation partition is empty")

    majority_class = int(y_train.value_counts().idxmax())
    results = {"majority_baseline": majority_validation_metrics(y_validation, majority_class)}
    for name, model in _validation_models(42).items():
        if name == "lightgbm":
            model.fit(
                train[feature_columns], y_train,
                eval_X=validation[feature_columns], eval_y=y_validation,
                eval_metric="multi_logloss",
                callbacks=[lgb.early_stopping(60, verbose=False), lgb.log_evaluation(0)],
            )
        else:
            model.fit(train[feature_columns], y_train)
        probabilities = model.predict_proba(validation[feature_columns])
        results[name] = validation_metrics(y_validation, probabilities)
        if name == "lightgbm":
            results[name]["best_iteration"] = int(model.best_iteration_ or model.n_estimators)

    return {
        "horizon": horizon,
        "neutral_floor": neutral_floor,
        "volatility_multiplier": volatility_multiplier,
        "train_rows": len(train),
        "validation_rows": len(validation),
        "train_class_shares": class_distribution(train["_target"]),
        "validation_class_shares": class_distribution(validation["_target"]),
        "models": results,
        "evaluation": "chronological train/validation only; test partition is not evaluated",
    }


def run_sweep(
    dataset_path: Path,
    horizons: tuple[str, ...] = DEFAULT_HORIZONS,
    neutral_floors: tuple[float, ...] = DEFAULT_FLOORS,
    volatility_multipliers: tuple[float, ...] = DEFAULT_MULTIPLIERS,
) -> dict:
    frame = pd.read_parquet(dataset_path)
    results = [
        evaluate_label_configuration(frame, horizon, floor, multiplier)
        for horizon in horizons
        for floor in neutral_floors
        for multiplier in volatility_multipliers
    ]
    return {
        "dataset": str(dataset_path),
        "horizons": list(horizons),
        "configurations": len(results),
        "results": results,
        "selection_policy": (
            "Use validation metrics for diagnosis only. Do not select a production "
            "configuration or report test performance from this sweep."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare causal label configurations on train/validation only."
    )
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--horizons", nargs="+", choices=tuple(HORIZON_BARS), default=list(DEFAULT_HORIZONS))
    parser.add_argument("--neutral-floors", nargs="+", type=float, default=list(DEFAULT_FLOORS))
    parser.add_argument(
        "--volatility-multipliers", nargs="+", type=float,
        default=list(DEFAULT_MULTIPLIERS),
    )
    parser.add_argument(
        "--output", type=Path,
        default=Path("models/evaluations/label-validation-sweep.json"),
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = run_sweep(
        args.dataset, tuple(args.horizons),
        tuple(args.neutral_floors), tuple(args.volatility_multipliers),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Saved {result['configurations']} train/validation comparisons to {args.output}")
    for item in result["results"]:
        print(
            f"{item['horizon']:>3} floor={item['neutral_floor']:.5f} "
            f"vol={item['volatility_multiplier']:.2f} "
            f"val={item['validation_class_shares']} "
            f"LR bal_acc={item['models']['logistic_regression']['balanced_accuracy']:.4f} "
            f"LGBM bal_acc={item['models']['lightgbm']['balanced_accuracy']:.4f}"
        )


if __name__ == "__main__":
    main()
