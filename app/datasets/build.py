from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import select

from app.core.config import settings
from app.db.models import Candle
from app.db.session import SessionLocal
from app.features.engineering import build_features
from app.prediction.labels import HORIZON_BARS, build_direction_labels

logger = logging.getLogger("dataset-builder")


async def load_candles(exchange: str, market_type: str, symbol: str) -> pd.DataFrame:
    async with SessionLocal() as session:
        query = (
            select(
                Candle.open_time, Candle.open, Candle.high,
                Candle.low, Candle.close, Candle.volume,
            )
            .where(
                Candle.exchange == exchange,
                Candle.market_type == market_type,
                Candle.symbol == symbol,
                Candle.timeframe == "5m",
            )
            .order_by(Candle.open_time.asc())
        )
        rows = (await session.execute(query)).all()

    if not rows:
        raise RuntimeError(
            f"No 5m candles found for {exchange}/{market_type}/{symbol}; "
            "start the collector and wait for historical data."
        )

    frame = pd.DataFrame([
        {
            "open_time": row.open_time,
            "open": float(row.open),
            "high": float(row.high),
            "low": float(row.low),
            "close": float(row.close),
            "volume": float(row.volume),
        }
        for row in rows
    ])
    frame["open_time"] = pd.to_datetime(frame["open_time"], utc=True)
    frame = frame.drop_duplicates("open_time", keep="last").set_index("open_time")
    frame = frame.sort_index()

    # Strict grid: missing intervals stay NaN; no synthetic price filling.
    full_index = pd.date_range(
        frame.index.min().floor("5min"),
        frame.index.max().floor("5min"),
        freq="5min",
        tz="UTC",
    )
    frame = frame.reindex(full_index)
    frame.index.name = "open_time"
    return frame.reset_index()


def create_dataset(candles: pd.DataFrame) -> pd.DataFrame:
    features = build_features(candles)
    labels = build_direction_labels(candles)
    missing = candles["close"].isna()
    result = pd.concat(
        [
            candles[["open_time", "open", "high", "low", "close", "volume"]],
            features,
            labels,
        ],
        axis=1,
    )
    # A sample is eligible only if its entire trailing feature lookback exists.
    result["history_complete_50"] = (
        missing.rolling(50, min_periods=50).sum().eq(0)
    )
    for horizon, bars in HORIZON_BARS.items():
        # Include current bar and all future bars used by this target.
        future_missing = (
            missing.iloc[::-1]
            .rolling(bars + 1, min_periods=bars + 1)
            .sum()
            .iloc[::-1]
        )
        result[f"future_complete_{horizon}"] = future_missing.eq(0)
    return result


async def build(exchange: str, market_type: str, symbol: str, output_dir: Path) -> list[Path]:
    candles = await load_candles(exchange, market_type, symbol)
    dataset = create_dataset(candles)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{exchange}_{market_type}_{symbol.replace('/', '').replace(':', '')}_5m"
    output_path = output_dir / f"{stem}.parquet"
    dataset.to_parquet(output_path, index=False)

    summary = {
        "exchange": exchange,
        "market_type": market_type,
        "symbol": symbol,
        "base_timeframe": "5m",
        "rows": int(len(dataset)),
        "first_open_time": str(dataset["open_time"].min()),
        "last_open_time": str(dataset["open_time"].max()),
        "missing_candle_rows": int(dataset["close"].isna().sum()),
        "horizons": {
            name: {
                "bars": bars,
                "labeled_rows": int(dataset[f"direction_{name}"].notna().sum()),
                "eligible_rows": int(
                    (
                        dataset[f"direction_{name}"].notna()
                        & dataset["history_complete_50"]
                        & dataset[f"future_complete_{name}"]
                    ).sum()
                ),
                "class_counts": {
                    str(int(key)): int(value)
                    for key, value in dataset[f"direction_{name}"].value_counts().items()
                },
            }
            for name, bars in HORIZON_BARS.items()
        },
    }
    metadata_path = output_dir / f"{stem}.json"
    metadata_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info("Dataset saved: %s (%d rows)", output_path, len(dataset))
    return [output_path, metadata_path]


def main():
    parser = argparse.ArgumentParser(description="Build a causal BTCUSDT training dataset.")
    parser.add_argument("--exchange", default="binance")
    parser.add_argument("--market-type", choices=("spot", "swap"), default="spot")
    parser.add_argument("--symbol", default=settings.symbol)
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    args = parser.parse_args()
    logging.basicConfig(level=settings.log_level)
    paths = asyncio.run(build(args.exchange, args.market_type, args.symbol, args.output_dir))
    for path in paths:
        print(path.resolve())


if __name__ == "__main__":
    main()
