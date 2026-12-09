from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "BTCUSDT Predictor"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://predictor:predictor@localhost:5432/predictor"
    redis_url: str = "redis://localhost:6379/0"
    exchanges: str = "binance,bybit,okx,bingx,lbank,bitunix"
    symbol: str = "BTC/USDT"
    timeframes: str = "5m,15m,1h,4h"
    collector_interval_seconds: int = 20

    @property
    def exchange_ids(self) -> list[str]:
        return [item.strip().lower() for item in self.exchanges.split(",") if item.strip()]

    @property
    def timeframe_list(self) -> list[str]:
        return [item.strip() for item in self.timeframes.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
