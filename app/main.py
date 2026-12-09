from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.api.jobs import router as jobs_router
from app.api.predictions import router as predictions_router
from app.api.routes import router
from app.core.config import settings
from app.db.models import Base
from app.db.session import engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield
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
