from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Candle(Base):
    __tablename__ = "candles"
    __table_args__ = (
        UniqueConstraint(
            "exchange", "market_type", "symbol", "timeframe", "open_time", name="uq_candle_identity"
        ),
        Index("ix_candles_symbol_tf_time", "symbol", "timeframe", "open_time"),
        Index("ix_candles_exchange_market_time", "exchange", "market_type", "open_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange: Mapped[str] = mapped_column(String(32), nullable=False)
    market_type: Mapped[str] = mapped_column(String(16), default="spot", nullable=False)
    symbol: Mapped[str] = mapped_column(String(48), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    open_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    close_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    volume: Mapped[Decimal] = mapped_column(Numeric(28, 10), nullable=False)
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class IngestionStatus(Base):
    __tablename__ = "ingestion_status"
    __table_args__ = (
        UniqueConstraint(
            "exchange", "market_type", "symbol", "timeframe", name="uq_ingestion_status_identity"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange: Mapped[str] = mapped_column(String(32), nullable=False)
    market_type: Mapped[str] = mapped_column(String(16), nullable=False)
    symbol: Mapped[str] = mapped_column(String(48), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_candle_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    consecutive_errors: Mapped[int] = mapped_column(default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )


class ForecastSnapshot(Base):
    __tablename__ = "forecast_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "exchange",
            "market_type",
            "symbol",
            "horizon",
            "model_version",
            "forecast_open_time",
            name="uq_forecast_snapshot_identity",
        ),
        Index("ix_forecast_maturity", "horizon", "outcome_class", "forecast_open_time"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange: Mapped[str] = mapped_column(String(32), nullable=False)
    market_type: Mapped[str] = mapped_column(String(16), nullable=False)
    symbol: Mapped[str] = mapped_column(String(48), nullable=False)
    horizon: Mapped[str] = mapped_column(String(8), nullable=False)
    horizon_bars: Mapped[int] = mapped_column(nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    forecast_open_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reference_close: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    neutral_band: Mapped[float] = mapped_column(nullable=False)
    probabilities_json: Mapped[str] = mapped_column(Text, nullable=False)
    regime: Mapped[str] = mapped_column(String(24), nullable=False, default="unknown")
    outcome_class: Mapped[int | None] = mapped_column()
    outcome_return: Mapped[float | None] = mapped_column()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OnlineCalibrationState(Base):
    __tablename__ = "online_calibration_states"
    __table_args__ = (
        UniqueConstraint("horizon", "model_version", name="uq_online_calibration_version"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    horizon: Mapped[str] = mapped_column(String(8), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="collecting")
    temperature: Mapped[float] = mapped_column(nullable=False, default=1.0)
    sample_count: Mapped[int] = mapped_column(nullable=False, default=0)
    train_count: Mapped[int] = mapped_column(nullable=False, default=0)
    validation_count: Mapped[int] = mapped_column(nullable=False, default=0)
    raw_log_loss: Mapped[float | None] = mapped_column()
    calibrated_log_loss: Mapped[float | None] = mapped_column()
    raw_brier: Mapped[float | None] = mapped_column()
    calibrated_brier: Mapped[float | None] = mapped_column()
    reason: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
