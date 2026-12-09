# Roadmap

## Phase 1 — Market data foundation
- [x] Repository and service skeleton
- [x] CCXT public OHLCV collector
- [x] Live symbol checks for Binance, BingX, Bybit, OKX and LBank (spot/swap)
- [x] Bitunix public futures kline adapter and live endpoint check
- [x] Closed-candle validation and duplicate-safe upserts
- [x] Incremental pagination for CCXT sources
- [x] Backward historical pagination for Bitunix futures
- [x] Per-source ingestion status and retry/backoff
- [ ] Bitunix spot adapter with verified volume data
- [ ] Docker integration test and database migration strategy
- [ ] Order book and trades ingestion

## Phase 2 — Quantitative baseline
- [x] Causal OHLCV feature engineering (returns, EMA, RSI, ATR, realized volatility, relative volume, candle structure)
- [x] Direction labels for 5m, 15m, 1h, 4h and 24h from a 5m base series
- [x] Volatility-aware neutral band and unavailable-future masking
- [ ] Multi-exchange normalization, spread and cross-exchange dispersion
- [ ] Feature/label dataset builder from persisted candles
- [ ] LightGBM baseline and walk-forward evaluation
- [ ] Probability calibration and class-imbalance analysis

## Phase 3 — Context and agent simulation
- [ ] News/social ingestion with source attribution and terms-of-service compliance
- [ ] MiroFish adapter isolated behind a provider interface
- [ ] Bull/base/bear agent roles and evidence-grounded scenario outputs

## Phase 4 — Ensemble and operations
- [ ] Probability calibration and model/agent ensemble
- [ ] Prediction audit trail and API
- [ ] Dashboard, monitoring and paper trading
