# Online forecast tracking and calibration

## Persistence and maturity

Each prediction request records an immutable snapshot per horizon, model artifact version and closed 5m forecast candle. A unique database constraint makes retries idempotent. Snapshots store raw class probabilities, reference close, horizon and the neutral band computed only from trailing returns at forecast time.

A snapshot becomes eligible only after its exact target 5m candle exists and has closed. Outcomes use the training label policy: floor 0.0005, trailing 48-return population volatility, multiplier 1.0, scaled by square root of horizon bars. Pending outcomes are never used for fitting. If the exact target candle is unavailable, the snapshot remains pending.

## Calibration policy

Temperature scaling is fitted separately per horizon and model artifact version. The latest 1,000 matured observations are ordered chronologically; the first 70% fit temperature and the final 30% are held out. At least 100 mature outcomes are required. Calibration is activated only if held-out multiclass log-loss improves by at least 0.5% and multiclass Brier also improves, with temperature bounded to [0.1, 10]. Otherwise raw model probabilities remain in use. This adjusts probabilities only; it never updates LightGBM weights.

The API starts a background cycle every 30 seconds to capture one forecast per new closed candle and resolve matured outcomes. GET /v1/calibration also resolves pending outcomes and refreshes diagnostics. The prediction endpoint persists snapshots and applies only an accepted calibration state. The UI exposes per-horizon sample counts, temperature, raw/calibrated log-loss and Brier.

## Limitations

This is a rolling temporal holdout gate, not a fully nested prequential benchmark; repeated refreshes can reuse historical observations. It is an operational guard, not evidence of trading profitability. Keep the final test holdout untouched and retain abstention. Base-model retraining remains out of scope.


## Prequential online evaluation

GET /v1/evaluation/online also reports a maturity-aware prequential score. For each forecast origin, the expanding class-prior baseline is built only from earlier forecasts whose outcomes had already resolved by that origin. Earlier snapshots that were still pending at the time are excluded, even if their outcomes are known today. A minimum of 30 such mature outcomes is required before scoring a forecast. The model and baseline are then scored on the same eligible forecasts, with aggregate and regime-level metrics. The existing chronological 70/30 panel remains a rolling diagnostic and must not be treated as a final untouched test set.
