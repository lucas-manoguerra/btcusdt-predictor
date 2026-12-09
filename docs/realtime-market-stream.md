# Realtime market stream

## Data flow

1. The collector polls configured exchanges on its existing interval (default: 20 seconds).
2. The latest in-progress OHLCV candle is upserted by its normal candle identity. Its close_time remains the scheduled interval close, while source_timestamp records the latest observation time.
3. Historical backfill remains closed-candle-only. The live poll re-fetches the latest interval so high, low, close and volume evolve without creating duplicate rows.
4. FastAPI exposes /v1/market/stream as Server-Sent Events. It emits only when the latest persisted candle changes and checks the database every two seconds.
5. The frontend consumes the stream and updates the final chart bar in the TanStack Query cache. Lightweight Charts then uses its incremental update() path.

## Prediction safety

The chart may display an in-progress candle. The prediction endpoint explicitly filters close_time <= now, so model features and inference continue to use closed candles only. A partial candle must never be used as a finalized training label or evaluation outcome.

## Latency

This is near-realtime polling, not an exchange-native tick WebSocket. End-to-end latency is bounded mainly by the collector interval and exchange API response time. SSE's two-second database check does not make upstream collection faster.

## Online calibration roadmap

The current model artifacts do not persist the exact target-label policy used during training. Automatic online calibration is therefore intentionally not enabled yet. Before fitting a rolling calibrator, persist immutable forecast snapshots and the exact label policy, mature each observation only after its forecast horizon closes, then evaluate a prequential rolling calibrator against an uncalibrated baseline. Require a minimum sample count, monitor multiclass Brier/log-loss and calibration error, and retain an explicit fallback to raw probabilities. Never refit on pending outcomes or tune against the final holdout.
