from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from app.models.train_baseline import chronological_purged_split
from app.prediction.labels import HORIZON_BARS, build_direction_labels


def class_shares(labels: pd.Series) -> dict[str, float]:
    counts = labels.value_counts(normalize=True)
    return {
        name: round(float(counts.get(value, 0.0)), 4)
        for value, name in ((-1, "bearish"), (0, "neutral"), (1, "bullish"))
    }


def run_sweep(
    dataset_path: Path,
    neutral_floors: list[float],
    volatility_multipliers: list[float],
) -> list[dict]:
    frame = pd.read_parquet(dataset_path)
    required = {"close", "history_complete_50"}
    if not required.issubset(frame.columns):
        raise ValueError(f"Dataset missing columns: {sorted(required - set(frame.columns))}")

    results: list[dict] = []
    for floor in neutral_floors:
        for multiplier in volatility_multipliers:
            labels = build_direction_labels(
                frame,
                neutral_floor=floor,
                volatility_multiplier=multiplier,
            )
            for horizon, bars in HORIZON_BARS.items():
                target = labels[f"direction_{horizon}"]
                eligible = (
                    frame["history_complete_50"].astype(bool)
                    & frame[f"future_complete_{horizon}"].astype(bool)
                    & target.notna()
                )
                sample = pd.DataFrame({"target": target[eligible].astype(int)})
                train, validation, _ = chronological_purged_split(sample, bars)
                results.append(
                    {
                        "horizon": horizon,
                        "neutral_floor": floor,
                        "volatility_multiplier": multiplier,
                        "train_rows": len(train),
                        "validation_rows": len(validation),
                        "train_class_shares": class_shares(train["target"]),
                        "validation_class_shares": class_shares(validation["target"]),
                    }
                )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Explore causal label thresholds on train/validation only."
    )
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument(
        "--neutral-floors", type=float, nargs="+",
        default=[0.00025, 0.0005, 0.00075, 0.001],
    )
    parser.add_argument(
        "--volatility-multipliers", type=float, nargs="+",
        default=[0.5, 1.0, 1.5, 2.0],
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/processed/label_sensitivity.json")
    )
    args = parser.parse_args()

    results = run_sweep(
        args.dataset, args.neutral_floors, args.volatility_multipliers
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved {len(results)} train/validation comparisons to {args.output}")
    for item in results:
        print(
            f"{item['horizon']:>3} floor={item['neutral_floor']:.5f} "
            f"vol={item['volatility_multiplier']:.1f} "
            f"train={item['train_class_shares']} "
            f"validation={item['validation_class_shares']}"
        )


if __name__ == "__main__":
    main()

