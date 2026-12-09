import asyncio
import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.db.models import Candle, IngestionStatus
from app.db.session import SessionLocal
from app.ingestion.bitunix import TIMEFRAME_MS, BitunixSwapClient
from app.ingestion.exchanges import create_exchange, resolve_symbol

logging.basicConfig(level=settings.log_level)
logger = logging.getLogger("collector")


def utc_from_ms(value: int) -> datetime:
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc)


def normalize_candle(
    exchange_id: str,
    market_type: str,
    symbol: str,
    timeframe: str,
    raw: list[Any],
    timeframe_ms: int,
    now_ms: int,
    allow_incomplete: bool = False,
) -> dict | None:
    if len(raw) < 6 or any(value is None for value in raw[:6]):
        return None
    timestamp, open_, high, low, close, volume = raw[:6]
    try:
        values = [float(open_), float(high), float(low), float(close), float(volume)]
        open_ms = int(timestamp)
    except (TypeError, ValueError, OverflowError):
        return None
    if not all(math.isfinite(value) for value in values):
        return None

    close_ms = open_ms + timeframe_ms - 1
    if (close_ms >= now_ms and not allow_incomplete) or min(values[:4]) <= 0 or values[4] < 0:
        return None
    if values[1] < max(values[0], values[2], values[3]):
        return None
    if values[2] > min(values[0], values[1], values[3]):
        return None

    return {
        "exchange": exchange_id,
        "market_type": market_type,
        "symbol": symbol,
        "timeframe": timeframe,
        "open_time": utc_from_ms(open_ms),
        "close_time": utc_from_ms(close_ms),
        "open": values[0],
        "high": values[1],
        "low": values[2],
        "close": values[3],
        "volume": values[4],
        "source_timestamp": utc_from_ms(min(close_ms, now_ms)),
        "collected_at": datetime.now(timezone.utc),
    }


async def fetch_with_retry(exchange, symbol: str, timeframe: str, since_ms: int):
    last_error = None
    for attempt in range(settings.collector_max_retries + 1):
        try:
            return await exchange.fetch_ohlcv(
                symbol,
                timeframe=timeframe,
                since=since_ms,
                limit=settings.collector_batch_limit,
            )
        except Exception as exc:
            last_error = exc
            if attempt >= settings.collector_max_retries:
                break
            delay = settings.collector_retry_base_seconds * (2 ** attempt)
            logger.warning(
                "%s %s %s failed (%s); retrying in %.1fs",
                exchange.id, symbol, timeframe, exc, delay,
            )
            await asyncio.sleep(delay)
    raise last_error


async def get_cursor(
    exchange_id: str, market_type: str, symbol: str, timeframe: str, direction: str = "max"
):
    aggregate = func.min if direction == "min" else func.max
    async with SessionLocal() as session:
        return await session.scalar(
            select(aggregate(Candle.open_time)).where(
                Candle.exchange == exchange_id,
                Candle.market_type == market_type,
                Candle.symbol == symbol,
                Candle.timeframe == timeframe,
            )
        )


async def save_result(
    exchange_id: str,
    market_type: str,
    symbol: str,
    timeframe: str,
    rows: list[dict],
    error: str | None = None,
):
    now = datetime.now(timezone.utc)
    async with SessionLocal() as session:
        if rows:
            statement = insert(Candle).values(rows)
            statement = statement.on_conflict_do_update(
                constraint="uq_candle_identity",
                set_={
                    "close_time": statement.excluded.close_time,
                    "open": statement.excluded.open,
                    "high": statement.excluded.high,
                    "low": statement.excluded.low,
                    "close": statement.excluded.close,
                    "volume": statement.excluded.volume,
                    "source_timestamp": statement.excluded.source_timestamp,
                    "collected_at": statement.excluded.collected_at,
                },
            )
            await session.execute(statement)

        status_values = {
            "exchange": exchange_id,
            "market_type": market_type,
            "symbol": symbol,
            "timeframe": timeframe,
            "last_success_at": now if error is None else None,
            "last_candle_at": max((row["open_time"] for row in rows), default=None),
            "last_error": error[:4000] if error else None,
            "consecutive_errors": 1 if error else 0,
            "updated_at": now,
        }
        status_insert = insert(IngestionStatus).values(**status_values)
        status_insert = status_insert.on_conflict_do_update(
            constraint="uq_ingestion_status_identity",
            set_={
                "last_success_at": case(
                    (
                        status_insert.excluded.last_success_at.is_not(None),
                        status_insert.excluded.last_success_at,
                    ),
                    else_=IngestionStatus.last_success_at,
                ),
                "last_candle_at": case(
                    (
                        status_insert.excluded.last_candle_at.is_not(None),
                        status_insert.excluded.last_candle_at,
                    ),
                    else_=IngestionStatus.last_candle_at,
                ),
                "last_error": status_insert.excluded.last_error,
                "consecutive_errors": IngestionStatus.consecutive_errors + 1 if error else 0,
                "updated_at": now,
            },
        )
        await session.execute(status_insert)
        await session.commit()


async def bitunix_fetch_retry(client, symbol, timeframe, end_time_ms=None):
    last_error = None
    for attempt in range(settings.collector_max_retries + 1):
        try:
            if end_time_ms is None:
                return await client.fetch_latest(
                    symbol, timeframe, settings.collector_batch_limit
                )
            return await client.fetch_before(
                symbol, timeframe, end_time_ms, settings.collector_batch_limit
            )
        except Exception as exc:
            last_error = exc
            if attempt >= settings.collector_max_retries:
                break
            await asyncio.sleep(settings.collector_retry_base_seconds * (2 ** attempt))
    raise last_error


async def collect_bitunix_timeframe(client, timeframe, semaphore):
    symbol = "BTC/USDT:USDT"
    async with semaphore:
        try:
            timeframe_ms = TIMEFRAME_MS[timeframe]
            latest = await bitunix_fetch_retry(client, symbol, timeframe)
            now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
            latest_rows = [
                normalized
                for item in latest
                if (
                    normalized := normalize_candle(
                        "bitunix", "swap", symbol, timeframe, item,
                        timeframe_ms, now_ms, allow_incomplete=True,
                    )
                ) is not None
            ]
            if latest_rows:
                await save_result("bitunix", "swap", symbol, timeframe, latest_rows)
            else:
                await save_result("bitunix", "swap", symbol, timeframe, [])

            # Bitunix futures history is paged backward with exclusive endTime.
            earliest = await get_cursor("bitunix", "swap", symbol, timeframe, "min")
            cutoff = datetime.now(timezone.utc) - timedelta(
                days=settings.collector_initial_lookback_days
            )
            for _ in range(settings.collector_max_pages_per_cycle):
                if earliest is None or earliest <= cutoff:
                    break
                page = await bitunix_fetch_retry(
                    client, symbol, timeframe, int(earliest.timestamp() * 1000)
                )
                now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                rows = [
                    normalized
                    for item in page
                    if (
                        normalized := normalize_candle(
                            "bitunix", "swap", symbol, timeframe, item,
                            timeframe_ms, now_ms,
                        )
                    ) is not None
                ]
                if not rows:
                    break
                await save_result("bitunix", "swap", symbol, timeframe, rows)
                next_earliest = min(row["open_time"] for row in rows)
                if next_earliest >= earliest:
                    break
                earliest = next_earliest

            logger.info("bitunix swap %s: latest refresh and backward history page complete", timeframe)
        except Exception as exc:
            logger.exception("bitunix swap %s collection failed", timeframe)
            try:
                await save_result("bitunix", "swap", symbol, timeframe, [], str(exc))
            except Exception:
                logger.exception("Could not persist Bitunix ingestion error state")


async def collect_bitunix():
    client = BitunixSwapClient()
    try:
        semaphore = asyncio.Semaphore(settings.collector_concurrency)
        tasks = [
            collect_bitunix_timeframe(client, timeframe, semaphore)
            for timeframe in settings.timeframe_list
            if timeframe in TIMEFRAME_MS
        ]
        await asyncio.gather(*tasks, return_exceptions=True)

        if "spot" in settings.market_type_list:
            for timeframe in settings.timeframe_list:
                await save_result(
                    "bitunix", "spot", settings.symbol, timeframe, [],
                    "Spot kline public response does not document base volume; volume-complete adapter pending.",
                )
    finally:
        await client.close()


async def collect_timeframe(exchange, exchange_id, market_type, symbol, timeframe, semaphore):
    async with semaphore:
        try:
            timeframe_ms = int(exchange.parse_timeframe(timeframe) * 1000)
            cursor = await get_cursor(exchange_id, market_type, symbol, timeframe)
            if cursor is None:
                since_ms = int(
                    (datetime.now(timezone.utc) - timedelta(
                        days=settings.collector_initial_lookback_days
                    )).timestamp() * 1000
                )
            else:
                since_ms = max(
                    int(cursor.timestamp() * 1000) - timeframe_ms,
                    int(datetime.now(timezone.utc).timestamp() * 1000) - timeframe_ms,
                )

            total_saved = 0
            for _ in range(settings.collector_max_pages_per_cycle):
                raw = await fetch_with_retry(exchange, symbol, timeframe, since_ms)
                if not raw:
                    break
                now_ms = exchange.milliseconds()
                rows = [
                    normalized
                    for item in raw
                    if (
                        normalized := normalize_candle(
                            exchange_id, market_type, symbol, timeframe,
                            item, timeframe_ms, now_ms, allow_incomplete=True,
                        )
                    ) is not None
                ]
                if not rows:
                    break

                await save_result(exchange_id, market_type, symbol, timeframe, rows)
                total_saved += len(rows)
                next_since = int(max(row["open_time"] for row in rows).timestamp() * 1000) + timeframe_ms
                if next_since <= since_ms:
                    logger.warning("%s %s %s cursor did not advance", exchange_id, market_type, timeframe)
                    break
                since_ms = next_since
                if len(raw) < settings.collector_batch_limit:
                    break

            if total_saved == 0:
                await save_result(exchange_id, market_type, symbol, timeframe, [])
            logger.info(
                "%s %s %s: %d candles persisted this cycle",
                exchange_id, market_type, timeframe, total_saved,
            )
        except Exception as exc:
            logger.exception("%s %s %s collection failed", exchange_id, market_type, timeframe)
            try:
                await save_result(exchange_id, market_type, symbol, timeframe, [], str(exc))
            except Exception:
                logger.exception("Could not persist ingestion error state")


async def collect_exchange(exchange_id: str):
    if exchange_id == "bitunix":
        await collect_bitunix()
        return

    semaphore = asyncio.Semaphore(settings.collector_concurrency)
    for market_type in settings.market_type_list:
        exchange = None
        try:
            exchange = create_exchange(exchange_id, market_type)
            await exchange.load_markets()
            symbol = resolve_symbol(exchange, settings.symbol, market_type)
            tasks = [
                collect_timeframe(
                    exchange, exchange_id, market_type, symbol, timeframe, semaphore
                )
                for timeframe in settings.timeframe_list
            ]
            await asyncio.gather(*tasks, return_exceptions=True)
        except Exception as exc:
            logger.exception(
                "%s %s market initialization failed: %s",
                exchange_id, market_type, exc,
            )
        finally:
            if exchange is not None:
                await exchange.close()


async def main():
    while True:
        await asyncio.gather(
            *(collect_exchange(exchange_id) for exchange_id in settings.exchange_ids),
            return_exceptions=True,
        )
        await asyncio.sleep(settings.collector_interval_seconds)


if __name__ == "__main__":
    asyncio.run(main())
