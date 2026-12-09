from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Candle, IngestionStatus
from app.db.session import get_session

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
