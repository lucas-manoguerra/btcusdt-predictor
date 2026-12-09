export type Source = {
  exchange: string; market_type: string; symbol: string; timeframe: string;
  last_candle_at: string | null; last_error: string | null; consecutive_errors: number;
};
export type Candle = {
  open_time: string; close_time?: string; open: number; high: number; low: number; close: number; volume: number;
};
export type Job = { id: string; task: string; status: string; started_at: string; exit_code?: number | null };
export type Asset = { name: string; size_bytes: number; modified_at: string; type: string };
export type Inventory = { datasets: Asset[]; models: Asset[]; evaluations: Asset[]; logs: Asset[] };
export type PredictionHorizon = "5m" | "15m" | "1h" | "4h" | "24h";
export type PredictionClass = "bearish" | "neutral" | "bullish";
export type PredictionResult = {
  horizon: PredictionHorizon;
  probabilities: Record<PredictionClass, number>;
  top_class: PredictionClass;
  top_probability: number;
  model: string;
  model_created_at: string;
  test_metrics: { accuracy: number | null; balanced_accuracy: number | null; macro_f1: number | null; multiclass_brier: number | null; majority_accuracy: number | null };
  calibration_status: "active" | "collecting_or_rejected";
  calibration_temperature: number;
  raw_probabilities: Record<PredictionClass, number>;
  decision_status: "abstain_unvalidated";
};
export type PredictionResponse = {
  status: "experimental";
  exchange: string; market_type: string; symbol: string; timeframe: string;
  as_of: string; generated_at: string; candle_count: number;
  predictions: PredictionResult[];
  disclaimer: string;
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `HTTP ${response.status}`);
  }
  return response.json() as Promise<T>;
}
export const formatDate = (value: string | null | undefined): string =>
  value ? new Date(value).toLocaleString("es-AR") : "Sin datos";
export const formatBytes = (bytes: number): string =>
  bytes >= 1024 ** 3 ? `${(bytes / 1024 ** 3).toFixed(2)} GB` : `${(bytes / 1024 ** 2).toFixed(2)} MB`;


export type CalibrationHorizon = {
  status: "collecting" | "active" | "rejected";
  matured_samples: number;
  temperature?: number;
  train_samples?: number;
  validation_samples?: number;
  raw_log_loss?: number;
  calibrated_log_loss?: number;
  raw_brier?: number;
  calibrated_brier?: number;
  reason?: string;
  regime_counts?: Record<string, number>;
  drift?: { status: string; recent_samples: number; baseline_samples: number; baseline_log_loss?: number; recent_log_loss?: number; baseline_brier?: number; recent_brier?: number };
};
export type CalibrationResponse = {
  status: string;
  method: string;
  minimum_samples: number;
  rolling_window: number;
  validation_policy: string;
  regime_method: string;
  drift_policy: string;
  horizons: Record<PredictionHorizon, CalibrationHorizon>;
  disclaimer: string;
};

export type OnlineScore = {
  samples: number; accuracy: number; log_loss: number; brier: number; ece: number;
  mean_confidence: number; class_distribution: Record<string, number>;
  reliability: { class_name: string; bin: number; count: number; mean_probability: number; observed_frequency: number }[];
};
export type OnlineEvaluationHorizon = {
  model_version: string | null; status: string; samples?: number; minimum_samples?: number;
  total_samples?: number; train_samples?: number; validation_samples?: number;
  split_policy?: string; model?: OnlineScore;
  prequential?: { status: string; method?: string; scored_samples?: number; available_samples?: number; minimum_history?: number; model?: OnlineScore; baselines?: Record<string, OnlineScore>; regimes?: Record<string, { status: string; samples: number } | { model: OnlineScore; expanding_prior: OnlineScore }> };
  baselines?: Record<string, OnlineScore>;
  regimes?: Record<string, OnlineScore | { status: string; samples: number; minimum_samples: number }>;
};
export type OnlineEvaluationResponse = {
  status: string; window: number; minimum_samples: number; method: string;
  metrics: string[]; horizons: Record<PredictionHorizon, OnlineEvaluationHorizon>;
  disclaimer: string;
};
