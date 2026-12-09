from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import Candle
from app.db.session import get_session

router = APIRouter(prefix="/v1")


@router.get("/market/candles")
async def candles(
    symbol: str = "BTC/USDT",
    timeframe: str = "5m",
    exchange: str | None = None,
    limit: int = 100,
    session: AsyncSession = Depends(get_session),
):
    limit = max(1, min(limit, 1000))
    query = select(Candle).where(Candle.symbol == symbol, Candle.timeframe == timeframe)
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
            "open": float(row.open),
            "high": float(row.high),
            "low": float(row.low),
            "close": float(row.close),
            "volume": float(row.volume),
        }
        for row in reversed(rows)
    ]
