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
- [x] Parquet dataset builder with strict 5m grid and gap-aware sample eligibility
- [x] LightGBM multiclass baseline for all five horizons
- [x] Chronological 70/15/15 split with horizon-length purge between partitions
- [x] Test metrics: accuracy, balanced accuracy, macro-F1, multiclass log-loss and Brier
- [x] Real-data training run on Binance Spot BTC/USDT 5m historical data
- [ ] Multi-exchange normalization, spread and cross-exchange dispersion
- [x] Experimental probability calibration and class-imbalance analysis (not promoted to production)
- [x] Walk-forward folds and CPU benchmark comparisons (experimental; new holdout still required)

## Phase 3 — Context and agent simulation
- [ ] News/social ingestion with source attribution and terms-of-service compliance
- [ ] MiroFish adapter isolated behind a provider interface
- [ ] Bull/base/bear agent roles and evidence-grounded scenario outputs

## Phase 4 — Ensemble and operations
- [ ] Probability calibration and model/agent ensemble
- [ ] Prediction audit trail and API
- [ ] Dashboard, monitoring and paper trading
