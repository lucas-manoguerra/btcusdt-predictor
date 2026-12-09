import asyncio
import logging
from datetime import datetime, timezone
from sqlalchemy import select
from app.core.config import settings
from app.db.models import Candle
from app.db.session import SessionLocal
from app.ingestion.exchanges import create_exchange

logging.basicConfig(level=settings.log_level)
logger = logging.getLogger("collector")


async def collect_exchange(exchange_id: str):
    exchange = create_exchange(exchange_id)
    try:
        await exchange.load_markets()
        for timeframe in settings.timeframe_list:
            try:
                data = await exchange.fetch_ohlcv(settings.symbol, timeframe=timeframe, limit=3)
                async with SessionLocal() as session:
                    for item in data:
                        opened = datetime.fromtimestamp(item[0] / 1000, tz=timezone.utc)
                        closed = datetime.fromtimestamp((item[0] + exchange.parse_timeframe(timeframe) * 1000 - 1) / 1000, tz=timezone.utc)
                        exists = await session.scalar(select(Candle.id).where(
                            Candle.exchange == exchange_id,
                            Candle.market_type == "spot",
                            Candle.symbol == settings.symbol,
                            Candle.timeframe == timeframe,
                            Candle.open_time == opened,
                        ))
                        if exists:
                            continue
                        session.add(Candle(
                            exchange=exchange_id, market_type="spot", symbol=settings.symbol,
                            timeframe=timeframe, open_time=opened, close_time=closed,
                            open=item[1], high=item[2], low=item[3], close=item[4], volume=item[5],
                            source_timestamp=closed, collected_at=datetime.now(timezone.utc),
                        ))
                    await session.commit()
            except Exception:
                logger.exception("%s failed for %s", exchange_id, timeframe)
    finally:
        await exchange.close()


async def main():
    while True:
        results = await asyncio.gather(
            *(collect_exchange(exchange_id) for exchange_id in settings.exchange_ids),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, Exception):
                logger.error("Exchange collection failed: %s", result)
        await asyncio.sleep(settings.collector_interval_seconds)


if __name__ == "__main__":
    asyncio.run(main())
