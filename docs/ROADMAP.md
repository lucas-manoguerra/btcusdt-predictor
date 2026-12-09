# Roadmap

## Phase 1 — Market data foundation
- [x] Repository and service skeleton
- [x] Public OHLCV collector adapter through CCXT
- [x] PostgreSQL candle persistence and read API
- [ ] Exchange health/latency telemetry and retry/backoff
- [ ] Validate exchange market types and Bitunix CCXT support

## Phase 2 — Quantitative baseline
- [ ] Multi-exchange normalization and quality checks
- [ ] Features: returns, realized volatility, ATR, RSI, EMA, relative volume, spread and cross-exchange dispersion
- [ ] Labels for 5m, 15m, 1h, 4h and 24h with volatility-aware neutral bands
- [ ] LightGBM baseline and walk-forward evaluation

## Phase 3 — Context and agent simulation
- [ ] News/social ingestion with source attribution and terms-of-service compliance
- [ ] MiroFish adapter isolated behind a provider interface
- [ ] Bull/base/bear agent roles and evidence-grounded scenario outputs

## Phase 4 — Ensemble and operations
- [ ] Probability calibration and model/agent ensemble
- [ ] Prediction audit trail and API
- [ ] Dashboard, monitoring and paper trading
