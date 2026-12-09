from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from app.api import predictions


def _candles(count=100):
    start = datetime.now(timezone.utc) - timedelta(minutes=5 * count)
    rows = []
    for index in range(count):
        price = 90000 + index * 3 + np.sin(index / 3) * 15
        opened = start + timedelta(minutes=5 * index)
        rows.append(SimpleNamespace(
            open_time=opened, close_time=opened + timedelta(minutes=5),
            open=price - 2, high=price + 20, low=price - 20,
            close=price, volume=100 + index * 0.2,
        ))
    return rows


def test_load_model_requires_model_and_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(predictions, "ROOT", tmp_path)
    predictions._load_model.cache_clear()
    with pytest.raises(FileNotFoundError):
        predictions._load_model("1h")
    predictions._load_model.cache_clear()


def test_feature_matrix_uses_expected_causal_columns():
    rows = _candles(100)
    frame = pd.DataFrame([{
        "open_time": row.open_time, "open": row.open, "high": row.high,
        "low": row.low, "close": row.close, "volume": row.volume,
    } for row in rows])
    features = predictions.build_features(frame)
    assert features.iloc[-1].notna().all()
    assert {"log_return_48", "rsi_14", "atr_pct_14"}.issubset(features.columns)


def test_prediction_rejects_unsupported_market():
    import asyncio

    async def run():
        with pytest.raises(HTTPException) as exc:
            await predictions.get_predictions(exchange="bybit", market_type="swap", symbol="BTC/USDT", session=None)
        assert exc.value.status_code == 422

    asyncio.run(run())


def test_prediction_endpoint_returns_five_experimental_distributions(monkeypatch):
    import asyncio

    class FakeResult:
        def scalars(self):
            return self

        def all(self):
            return _candles()

    class FakeSession:
        async def execute(self, _query):
            return FakeResult()

    class FakeModel:
        def predict(self, _values):
            return np.array([[0.2, 0.6, 0.2]])

    feature_names = list(predictions.build_features(pd.DataFrame([{
        "open_time": row.open_time, "open": row.open, "high": row.high,
        "low": row.low, "close": row.close, "volume": row.volume,
    } for row in _candles()])).columns)
    monkeypatch.setattr(predictions, "_load_model", lambda _h: (
        FakeModel(), {"feature_columns": feature_names, "metrics": {"accuracy": 0.6}}
    ))

    result = asyncio.run(predictions.get_predictions(exchange="binance", market_type="spot", symbol="BTC/USDT", session=FakeSession()))
    assert result["status"] == "experimental"
    assert len(result["predictions"]) == 5
    assert result["predictions"][0]["probabilities"] == {
        "bearish": 0.2, "neutral": 0.6, "bullish": 0.2,
    }
    assert result["predictions"][0]["calibration_status"] == "collecting_or_rejected"
    assert result["predictions"][0]["decision_status"] == "abstain_unvalidated"
