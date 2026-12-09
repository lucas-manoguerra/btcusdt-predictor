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
  calibration_status: "not_calibrated";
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
