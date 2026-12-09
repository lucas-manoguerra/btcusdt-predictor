from __future__ import annotations

import argparse
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.ingestion.exchanges import create_exchange, resolve_symbol
from app.ingestion.worker import normalize_candle, save_result

logger = logging.getLogger("historical-backfill")


async def backfill(
    exchange_id: str,
    market_type: str,
    configured_symbol: str,
    timeframe: str,
    lookback_days: int,
    batch_limit: int,
) -> int:
    exchange = create_exchange(exchange_id, market_type)
    total_saved = 0
    try:
        await exchange.load_markets()
        symbol = resolve_symbol(exchange, configured_symbol, market_type)
        timeframe_ms = int(exchange.parse_timeframe(timeframe) * 1000)
        since_ms = int(
            (datetime.now(timezone.utc) - timedelta(days=lookback_days)).timestamp()
            * 1000
        )
        now_ms = exchange.milliseconds()

        logger.info(
            "Starting %s %s %s %s backfill for %d days (batch=%d)",
            exchange_id, market_type, symbol, timeframe, lookback_days, batch_limit,
        )

        while since_ms < now_ms:
            raw = await exchange.fetch_ohlcv(
                symbol, timeframe=timeframe, since=since_ms, limit=batch_limit
            )
            if not raw:
                logger.info("No more candles returned at %s", since_ms)
                break

            rows = [
                normalized
                for item in raw
                if (
                    normalized := normalize_candle(
                        exchange_id, market_type, symbol, timeframe,
                        item, timeframe_ms, now_ms,
                    )
                ) is not None
            ]
            if rows:
                await save_result(
                    exchange_id, market_type, symbol, timeframe, rows
                )
                total_saved += len(rows)

            last_open_ms = int(raw[-1][0])
            next_since_ms = last_open_ms + timeframe_ms
            if next_since_ms <= since_ms:
                raise RuntimeError("Historical pagination cursor did not advance")
            since_ms = next_since_ms

            logger.info(
                "Backfill progress: %d candles saved; cursor=%s",
                total_saved,
                datetime.fromtimestamp(since_ms / 1000, tz=timezone.utc).isoformat(),
            )
            if len(raw) < batch_limit:
                break

        logger.info("Backfill complete: %d candles persisted", total_saved)
        return total_saved
    finally:
        await exchange.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="One-off forward-paginated OHLCV historical backfill."
    )
    parser.add_argument("--exchange", default="binance")
    parser.add_argument("--market-type", default="spot", choices=("spot", "swap"))
    parser.add_argument("--symbol", default=settings.symbol)
    parser.add_argument("--timeframe", default="5m")
    parser.add_argument("--lookback-days", type=int, default=180)
    parser.add_argument("--batch-limit", type=int, default=1000)
    args = parser.parse_args()

    if args.lookback_days < 1:
        parser.error("--lookback-days must be positive")
    if not 1 <= args.batch_limit <= 1000:
        parser.error("--batch-limit must be between 1 and 1000")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(
        backfill(
            args.exchange,
            args.market_type,
            args.symbol,
            args.timeframe,
            args.lookback_days,
            args.batch_limit,
        )
    )


if __name__ == "__main__":
    main()
