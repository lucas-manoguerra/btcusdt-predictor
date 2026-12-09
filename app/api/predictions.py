from __future__ import annotations

import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Candle
from app.db.session import get_session
from app.features.engineering import build_features
from app.prediction.online_calibration import apply_temperature
from app.prediction.online_service import get_calibration_state, persist_forecasts

router = APIRouter(prefix="/v1/predictions", tags=["predictions"])
ROOT = Path(__file__).resolve().parents[2]
HORIZONS = ("5m", "15m", "1h", "4h", "24h")
CLASS_NAMES = ("bearish", "neutral", "bullish")


@lru_cache(maxsize=5)
def _load_model(horizon: str):
    stem = f"binance_spot_BTCUSDT_5m_{horizon}_lightgbm"
    model_path = ROOT / "models" / "artifacts" / f"{stem}.txt"
    metadata_path = ROOT / "models" / "artifacts" / f"{stem}_metrics.json"
    if not model_path.is_file() or not metadata_path.is_file():
        raise FileNotFoundError(f"Model artifact or metadata missing for horizon {horizon}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    features = metadata.get("feature_columns", [])
    if not features:
        raise ValueError(f"Model metadata has no feature_columns: {horizon}")
    return lgb.Booster(model_file=str(model_path)), metadata


@router.get("")
async def get_predictions(
    exchange: str = Query(default="binance"),
    market_type: str = Query(default="spot"),
    symbol: str = Query(default="BTC/USDT"),
    session: AsyncSession = Depends(get_session),
):
    if exchange != "binance" or market_type != "spot" or symbol != "BTC/USDT":
        raise HTTPException(422, "Available models currently support Binance Spot BTC/USDT only")

    now = datetime.now(timezone.utc)
    query = (
        select(Candle)
        .where(
            Candle.exchange == exchange,
            Candle.market_type == market_type,
            Candle.symbol == symbol,
            Candle.timeframe == "5m",
            Candle.close_time <= now,
        )
        .order_by(Candle.open_time.desc())
        .limit(250)
    )
    rows = list(reversed((await session.execute(query)).scalars().all()))
    if len(rows) < 60:
        raise HTTPException(503, "Insufficient closed 5m candles; at least 60 are required")

    candles = pd.DataFrame(
        [
            {
                "open_time": row.open_time,
                "open": float(row.open),
                "high": float(row.high),
                "low": float(row.low),
                "close": float(row.close),
                "volume": float(row.volume),
            }
            for row in rows
        ]
    )
    candles["open_time"] = pd.to_datetime(candles["open_time"], utc=True)
    features = build_features(candles)
    latest_features = features.iloc[[-1]]

    results = []
    for horizon in HORIZONS:
        try:
            model, metadata = _load_model(horizon)
        except FileNotFoundError as exc:
            raise HTTPException(503, str(exc)) from exc
        columns = metadata["feature_columns"]
        missing = [column for column in columns if column not in latest_features.columns]
        if missing:
            raise HTTPException(500, f"Feature schema mismatch for {horizon}: {missing}")
        vector = latest_features[columns]
        if vector.isna().any(axis=None) or not np.isfinite(vector.to_numpy(dtype=float)).all():
            raise HTTPException(503, f"Latest candle has incomplete features for horizon {horizon}")
        probabilities = np.asarray(model.predict(vector.to_numpy(dtype=float))).reshape(-1)
        if probabilities.size != 3 or not np.isfinite(probabilities).all():
            raise HTTPException(500, f"Invalid model output for horizon {horizon}")
        probabilities = np.clip(probabilities, 0.0, 1.0)
        total = float(probabilities.sum())
        if total <= 0:
            raise HTTPException(500, f"Invalid probability sum for horizon {horizon}")
        probabilities = probabilities / total
        raw_probabilities = probabilities.copy()
        model_version = str(metadata.get("created_at") or "unknown")
        calibration_state = None
        if hasattr(session, "scalar"):
            calibration_state = await get_calibration_state(session, horizon, model_version)
        calibration_active = calibration_state is not None and calibration_state.status == "active"
        if calibration_active:
            probabilities = apply_temperature(
                probabilities.reshape(1, -1), float(calibration_state.temperature)
            )[0]
        best = int(np.argmax(probabilities))
        metrics = metadata.get("metrics", {})
        results.append(
            {
                "horizon": horizon,
                "probabilities": {
                    CLASS_NAMES[index]: round(float(probabilities[index]), 6) for index in range(3)
                },
                "top_class": CLASS_NAMES[best],
                "top_probability": round(float(probabilities[best]), 6),
                "model": metadata.get("model", "LightGBM"),
                "model_created_at": metadata.get("created_at"),
                "test_metrics": {
                    "accuracy": metrics.get("accuracy"),
                    "balanced_accuracy": metrics.get("balanced_accuracy"),
                    "macro_f1": metrics.get("macro_f1"),
                    "multiclass_brier": metrics.get("multiclass_brier"),
                    "majority_accuracy": (metrics.get("majority_baseline") or {}).get("accuracy"),
                },
                "calibration_status": "active" if calibration_active else "collecting_or_rejected",
                "calibration_temperature": (
                    float(calibration_state.temperature) if calibration_active else 1.0
                ),
                "raw_probabilities": {
                    CLASS_NAMES[index]: round(float(raw_probabilities[index]), 6)
                    for index in range(3)
                },
                "decision_status": "abstain_unvalidated",
            }
        )

    latest = rows[-1]
    if hasattr(session, "add") and hasattr(session, "commit") and hasattr(session, "scalar"):
        await persist_forecasts(session, rows, results)
    return {
        "status": "experimental",
        "exchange": exchange,
        "market_type": market_type,
        "symbol": symbol,
        "timeframe": "5m",
        "as_of": latest.close_time.isoformat(),
        "generated_at": now.isoformat(),
        "candle_count": len(rows),
        "predictions": results,
        "disclaimer": "Probabilidades experimentales sin calibración validada. No constituyen señales ni recomendaciones de trading.",
    }
