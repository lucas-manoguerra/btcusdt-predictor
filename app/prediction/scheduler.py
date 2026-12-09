from __future__ import annotations

import asyncio
import logging

from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


async def online_learning_loop(interval_seconds: int = 30) -> None:
    # Import lazily to avoid coupling API router initialization to the scheduler.
    from app.api.predictions import get_predictions
    from app.prediction.online_service import refresh_calibration_states

    while True:
        try:
            async with SessionLocal() as session:
                await get_predictions(
                    exchange="binance",
                    market_type="spot",
                    symbol="BTC/USDT",
                    session=session,
                )
                await refresh_calibration_states(session)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Online forecast capture/calibration cycle failed")
        await asyncio.sleep(interval_seconds)
