import asyncio
import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Candle, IngestionStatus
from app.db.session import SessionLocal, get_session
from app.prediction.online_service import refresh_calibration_states

router = APIRouter(prefix="/v1")


@router.get("/market/candles")
async def candles(
    symbol: str = "BTC/USDT",
    timeframe: str = "5m",
    exchange: str | None = None,
    market_type: str = "spot",
    limit: int = Query(default=100, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    query = select(Candle).where(
        Candle.symbol == symbol,
        Candle.timeframe == timeframe,
        Candle.market_type == market_type,
    )
    if exchange:
        query = query.where(Candle.exchange == exchange.lower())
    query = query.order_by(Candle.open_time.desc()).limit(limit)
    rows = (await session.execute(query)).scalars().all()
    return [
        {
            "exchange": row.exchange,
            "market_type": row.market_type,
            "symbol": row.symbol,
            "timeframe": row.timeframe,
            "open_time": row.open_time,
            "close_time": row.close_time,
            "open": float(row.open),
            "high": float(row.high),
            "low": float(row.low),
            "close": float(row.close),
            "volume": float(row.volume),
            "source_timestamp": row.source_timestamp,
            "collected_at": row.collected_at,
        }
        for row in reversed(rows)
    ]


@router.get("/system/ingestion")
async def ingestion_status(session: AsyncSession = Depends(get_session)):
    query = select(IngestionStatus).order_by(
        IngestionStatus.exchange, IngestionStatus.market_type, IngestionStatus.timeframe
    )
    rows = (await session.execute(query)).scalars().all()
    return [
        {
            "exchange": row.exchange,
            "market_type": row.market_type,
            "symbol": row.symbol,
            "timeframe": row.timeframe,
            "last_success_at": row.last_success_at,
            "last_candle_at": row.last_candle_at,
            "last_error": row.last_error,
            "consecutive_errors": row.consecutive_errors,
            "updated_at": row.updated_at,
        }
        for row in rows
    ]


@router.get("/market/stream")
async def market_stream(
    symbol: str = "BTC/USDT",
    timeframe: str = "5m",
    exchange: str = "binance",
    market_type: str = "spot",
):
    """Stream the latest persisted candle, including intrabar OHLCV updates."""

    async def events():
        previous = None
        idle_cycles = 0
        while True:
            async with SessionLocal() as session:
                row = await session.scalar(
                    select(Candle)
                    .where(
                        Candle.exchange == exchange,
                        Candle.market_type == market_type,
                        Candle.symbol == symbol,
                        Candle.timeframe == timeframe,
                    )
                    .order_by(Candle.open_time.desc())
                    .limit(1)
                )
            if row is not None:
                payload = {
                    "exchange": row.exchange,
                    "market_type": row.market_type,
                    "symbol": row.symbol,
                    "timeframe": row.timeframe,
                    "open_time": row.open_time.isoformat(),
                    "close_time": row.close_time.isoformat(),
                    "open": float(row.open),
                    "high": float(row.high),
                    "low": float(row.low),
                    "close": float(row.close),
                    "volume": float(row.volume),
                    "source_timestamp": row.source_timestamp.isoformat(),
                    "collected_at": row.collected_at.isoformat(),
                }
                fingerprint = json.dumps(payload, sort_keys=True)
                if fingerprint != previous:
                    yield f"event: candle\ndata: {json.dumps(payload)}\n\n"
                    previous = fingerprint
                    idle_cycles = 0
                else:
                    idle_cycles += 1
            else:
                idle_cycles += 1
            if idle_cycles >= 10:
                yield ": keep-alive\n\n"
                idle_cycles = 0
            await asyncio.sleep(2)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/calibration")
async def online_calibration_status(session: AsyncSession = Depends(get_session)):
    """Resolve mature forecast outcomes and refresh rolling calibration diagnostics."""
    states = await refresh_calibration_states(session)
    return {
        "status": "experimental",
        "method": "temperature_scaling",
        "minimum_samples": 100,
        "rolling_window": 1000,
        "validation_policy": "chronological_70_30",
        "regime_method": "trailing_48_log_returns_directional_efficiency_and_realized_volatility",
        "drift_policy": "last_50_vs_previous_50; minimum_30_each; both_log_loss_and_brier_degrade_over_20_percent",
        "horizons": states,
        "disclaimer": (
            "Calibration is applied only when temporal holdout log-loss and Brier "
            "both improve. This is probability calibration, not model retraining."
        ),
    }
