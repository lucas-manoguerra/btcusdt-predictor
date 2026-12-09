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
    market_types: str = "spot,swap"
    collector_interval_seconds: int = 20
    collector_batch_limit: int = 200
    collector_max_retries: int = 3
    collector_retry_base_seconds: float = 1.0
    collector_concurrency: int = 3
    collector_initial_lookback_days: int = 30
    collector_max_pages_per_cycle: int = 2

    @property
    def exchange_ids(self) -> list[str]:
        return [item.strip().lower() for item in self.exchanges.split(",") if item.strip()]

    @property
    def timeframe_list(self) -> list[str]:
        return [item.strip() for item in self.timeframes.split(",") if item.strip()]

    @property
    def market_type_list(self) -> list[str]:
        return [item.strip().lower() for item in self.market_types.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
