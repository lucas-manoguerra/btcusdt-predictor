from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import Candle, ForecastSnapshot, OnlineCalibrationState
from app.prediction.labels import HORIZON_BARS
from app.prediction.online_calibration import evaluate_temperature
from app.prediction.regime import classify_regime

HORIZON_MIN_BARS = {"5m": 1, "15m": 3, "1h": 12, "4h": 48, "24h": 288}
NEUTRAL_FLOOR = 0.0005
VOLATILITY_MULTIPLIER = 1.0
VOLATILITY_WINDOW = 48
MAX_ROLLING_SAMPLES = 1000


def _neutral_band(closes: list[float], bars: int) -> float:
    returns = np.diff(np.log(np.asarray(closes, dtype=float)))
    volatility = (
        float(np.std(returns[-VOLATILITY_WINDOW:], ddof=0))
        if len(returns) >= VOLATILITY_WINDOW
        else 0.0
    )
    return max(NEUTRAL_FLOOR, volatility * math.sqrt(bars) * VOLATILITY_MULTIPLIER)


async def persist_forecasts(session, latest_rows, predictions: list[dict]) -> None:
    latest = latest_rows[-1]
    closes = [float(row.close) for row in latest_rows]
    for prediction in predictions:
        horizon = prediction["horizon"]
        bars = HORIZON_MIN_BARS[horizon]
        model_version = str(prediction["model_created_at"] or "unknown")
        existing = await session.scalar(
            select(ForecastSnapshot.id).where(
                ForecastSnapshot.exchange == latest.exchange,
                ForecastSnapshot.market_type == latest.market_type,
                ForecastSnapshot.symbol == latest.symbol,
                ForecastSnapshot.horizon == horizon,
                ForecastSnapshot.model_version == model_version,
                ForecastSnapshot.forecast_open_time == latest.open_time,
            )
        )
        if existing is not None:
            continue
        session.add(
            ForecastSnapshot(
                exchange=latest.exchange,
                market_type=latest.market_type,
                symbol=latest.symbol,
                horizon=horizon,
                horizon_bars=bars,
                model_version=model_version,
                forecast_open_time=latest.open_time,
                reference_close=float(latest.close),
                neutral_band=_neutral_band(closes, bars),
                regime=classify_regime(closes),
                probabilities_json=json.dumps(
                    [
                        prediction["raw_probabilities"][name]
                        for name in ("bearish", "neutral", "bullish")
                    ]
                ),
            )
        )
    try:
        await session.commit()
    except IntegrityError:
        # A user-triggered inference and the background scheduler can race on
        # the same candle. The unique forecast key makes the retry idempotent.
        await session.rollback()


async def resolve_matured_forecasts(session, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    pending = (await session.execute(
        select(ForecastSnapshot).where(
            ForecastSnapshot.outcome_class.is_(None),
            ForecastSnapshot.forecast_open_time < now,
        ).order_by(ForecastSnapshot.forecast_open_time).limit(2000)
    )).scalars().all()
    if not pending:
        return 0

    target_times = {
        item.forecast_open_time + timedelta(minutes=5 * item.horizon_bars)
        for item in pending
    }
    groups = {
        (item.exchange, item.market_type, item.symbol)
        for item in pending
    }
    candles_by_key = {}
    for exchange, market_type, symbol in groups:
        rows = (await session.execute(select(Candle).where(
            Candle.exchange == exchange,
            Candle.market_type == market_type,
            Candle.symbol == symbol,
            Candle.timeframe == "5m",
            Candle.open_time.in_(target_times),
            Candle.close_time <= now,
        ))).scalars().all()
        for row in rows:
            candles_by_key[(exchange, market_type, symbol, row.open_time)] = row

    resolved = 0
    for forecast in pending:
        target_open = forecast.forecast_open_time + timedelta(minutes=5 * forecast.horizon_bars)
        target = candles_by_key.get((
            forecast.exchange, forecast.market_type, forecast.symbol, target_open
        ))
        if target is None:
            continue
        future_return = math.log(float(target.close) / float(forecast.reference_close))
        if future_return > forecast.neutral_band:
            label = 2
        elif future_return < -forecast.neutral_band:
            label = 0
        else:
            label = 1
        forecast.outcome_class = label
        forecast.outcome_return = future_return
        forecast.resolved_at = now
        resolved += 1
    if resolved:
        await session.commit()
    return resolved


async def refresh_calibration_states(session) -> dict[str, dict]:
    await resolve_matured_forecasts(session)
    result: dict[str, dict] = {}
    for horizon in HORIZON_BARS:
        snapshots = (
            (
                await session.execute(
                    select(ForecastSnapshot)
                    .where(
                        ForecastSnapshot.horizon == horizon,
                        ForecastSnapshot.outcome_class.is_not(None),
                    )
                    .order_by(ForecastSnapshot.forecast_open_time.desc())
                    .limit(MAX_ROLLING_SAMPLES)
                )
            )
            .scalars()
            .all()
        )
        snapshots.reverse()
        if not snapshots:
            result[horizon] = {"status": "collecting", "matured_samples": 0}
            continue
        model_version = snapshots[-1].model_version
        # Never mix probabilities emitted by different model artifact versions.
        snapshots = [item for item in snapshots if item.model_version == model_version]
        state = await session.scalar(
            select(OnlineCalibrationState).where(
                OnlineCalibrationState.horizon == horizon,
                OnlineCalibrationState.model_version == model_version,
            )
        )
        regime_counts = {}
        for item in snapshots:
            regime_counts[item.regime] = regime_counts.get(item.regime, 0) + 1
        drift = _rolling_drift(snapshots)
        if len(snapshots) < 100:
            if state is None:
                state = OnlineCalibrationState(
                    horizon=horizon,
                    model_version=model_version,
                    status="collecting",
                    temperature=1.0,
                )
                session.add(state)
            state.status = "collecting"
            state.sample_count = len(snapshots)
            result[horizon] = {"status": "collecting", "matured_samples": len(snapshots), "regime_counts": regime_counts, "drift": drift}
            continue
        probabilities = np.asarray(
            [json.loads(item.probabilities_json) for item in snapshots], dtype=float
        )
        labels = np.asarray([item.outcome_class for item in snapshots], dtype=int)
        evaluation = evaluate_temperature(probabilities, labels)
        if state is None:
            state = OnlineCalibrationState(
                horizon=horizon,
                model_version=model_version,
                status="rejected",
                temperature=1.0,
            )
            session.add(state)
        state.status = "active" if evaluation.accepted else "rejected"
        state.temperature = evaluation.temperature if evaluation.accepted else 1.0
        state.sample_count = evaluation.sample_count
        state.train_count = evaluation.train_count
        state.validation_count = evaluation.validation_count
        state.raw_log_loss = evaluation.raw_log_loss
        state.calibrated_log_loss = evaluation.calibrated_log_loss
        state.raw_brier = evaluation.raw_brier
        state.calibrated_brier = evaluation.calibrated_brier
        state.reason = evaluation.reason
        state.updated_at = datetime.now(timezone.utc)
        result[horizon] = {
            "status": state.status,
            "matured_samples": state.sample_count,
            "temperature": float(state.temperature),
            "train_samples": state.train_count,
            "validation_samples": state.validation_count,
            "raw_log_loss": state.raw_log_loss,
            "calibrated_log_loss": state.calibrated_log_loss,
            "raw_brier": state.raw_brier,
            "calibrated_brier": state.calibrated_brier,
            "reason": state.reason,
            "regime_counts": regime_counts,
            "drift": drift,
        }
    await session.commit()
    return result


async def get_calibration_state(session, horizon: str, model_version: str):
    return await session.scalar(
        select(OnlineCalibrationState).where(
            OnlineCalibrationState.horizon == horizon,
            OnlineCalibrationState.model_version == model_version,
        )
    )


def _rolling_drift(snapshots: list[ForecastSnapshot]) -> dict:
    """Compare recent outcomes with the immediately preceding chronological block."""
    if len(snapshots) < 60:
        return {"status": "insufficient_data", "recent_samples": 0, "baseline_samples": 0}
    probabilities = np.asarray([json.loads(item.probabilities_json) for item in snapshots], dtype=float)
    labels = np.asarray([item.outcome_class for item in snapshots], dtype=int)

    def scores(probs, targets):
        clipped = np.clip(probs, 1e-12, 1.0)
        log_loss = float(-np.log(clipped[np.arange(len(targets)), targets]).mean())
        one_hot = np.eye(3)[targets]
        brier = float(np.square(probs - one_hot).sum(axis=1).mean())
        return log_loss, brier

    baseline_p, recent_p = probabilities[-100:-50], probabilities[-50:]
    baseline_y, recent_y = labels[-100:-50], labels[-50:]
    if len(baseline_y) < 30 or len(recent_y) < 30:
        return {"status": "insufficient_data", "recent_samples": len(recent_y), "baseline_samples": len(baseline_y)}
    baseline_loss, baseline_brier = scores(baseline_p, baseline_y)
    recent_loss, recent_brier = scores(recent_p, recent_y)
    loss_degraded = recent_loss > baseline_loss * 1.20
    brier_degraded = recent_brier > baseline_brier * 1.20
    status = "drift_detected" if loss_degraded and brier_degraded else "stable"
    return {
        "status": status,
        "recent_samples": len(recent_y),
        "baseline_samples": len(baseline_y),
        "baseline_log_loss": baseline_loss,
        "recent_log_loss": recent_loss,
        "baseline_brier": baseline_brier,
        "recent_brier": recent_brier,
    }
