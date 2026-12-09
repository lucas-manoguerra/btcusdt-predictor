import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.api.jobs import router as jobs_router
from app.api.predictions import router as predictions_router
from app.api.routes import router
from app.core.config import settings
from app.db.models import Base
from app.db.session import engine
from app.prediction.scheduler import online_learning_loop


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text("ALTER TABLE forecast_snapshots ADD COLUMN IF NOT EXISTS regime VARCHAR(24) NOT NULL DEFAULT 'unknown'"))
    scheduler = asyncio.create_task(online_learning_loop(), name="online-learning")
    try:
        yield
    finally:
        scheduler.cancel()
        try:
            await scheduler
        except asyncio.CancelledError:
            pass
        await engine.dispose()


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(jobs_router)
app.include_router(predictions_router)


@app.get("/health")
async def health():
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status": "ok", "service": "api"}
