import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
vi.mock("./MarketChart", () => ({ MarketChart: ({ data }: { data: unknown[] }) => <div data-testid="mock-market-chart">{data.length} candles</div> }));
const candle = { open_time: "2026-12-09T12:00:00Z", open: 90000, high: 91000, low: 89500, close: 90500, volume: 12 };
const source = { exchange: "binance", market_type: "spot", symbol: "BTC/USDT", timeframe: "5m", last_candle_at: "2026-12-09T12:00:00Z", last_error: null, consecutive_errors: 0 };
const inventory = { datasets: [], models: [], evaluations: [], logs: [] };
const predictionPayload = {
  status: "experimental", exchange: "binance", market_type: "spot", symbol: "BTC/USDT",
  timeframe: "5m", as_of: "2026-12-09T12:00:00Z", generated_at: "2026-12-09T12:01:00Z",
  candle_count: 100, disclaimer: "Experimental only",
  predictions: ["5m", "15m", "1h", "4h", "24h"].map((horizon) => ({
    horizon, probabilities: { bearish: 0.2, neutral: 0.6, bullish: 0.2 },
    top_class: "neutral", top_probability: 0.6, model: "LightGBM",
    model_created_at: "2026-12-09T10:00:00Z",
    test_metrics: { accuracy: 0.64, balanced_accuracy: 0.36, macro_f1: 0.35, multiclass_brier: 0.49, majority_accuracy: 0.73 },
    calibration_status: "not_calibrated", decision_status: "abstain_unvalidated",
  })),
};
function mockApi() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (init?.method === "POST") return new Response(JSON.stringify({ id: "job-1", task: "build_dataset", status: "queued", started_at: new Date().toISOString() }));
    if (url.endsWith("/health")) return new Response(JSON.stringify({ status: "ok" }));
    if (url.includes("/ingestion")) return new Response(JSON.stringify([source]));
    if (url.includes("/candles")) return new Response(JSON.stringify([candle]));
    if (url.includes("/predictions")) return new Response(JSON.stringify(predictionPayload));
    if (url.includes("/evaluation/online")) return new Response(JSON.stringify({
      status: "experimental", window: 1000, minimum_samples: 30, method: "chronological_70_30",
      metrics: ["accuracy", "log_loss", "brier", "ece"],
      horizons: Object.fromEntries(["5m", "15m", "1h", "4h", "24h"].map((horizon) => [horizon, {
        status: "evaluated", total_samples: 100, train_samples: 70, validation_samples: 30,
        model: { samples: 30, accuracy: 0.6, log_loss: 0.9, brier: 0.5, ece: 0.08, mean_confidence: 0.65, class_distribution: { bearish: 0.2, neutral: 0.6, bullish: 0.2 }, reliability: [{ class_name: "neutral", bin: 6, count: 18, mean_probability: 0.65, observed_frequency: 0.6 }] },
        baselines: { uniform: { log_loss: 1.1 }, training_class_prior: { log_loss: 0.95 } },
        regimes: { trending: { status: "insufficient_data", samples: 10, minimum_samples: 30 } },
      }])),
      disclaimer: "Experimental evaluation",
    }));
    if (url.includes("/calibration")) return new Response(JSON.stringify({
      status: "experimental", method: "temperature_scaling", minimum_samples: 100,
      rolling_window: 1000, validation_policy: "chronological_70_30",
      horizons: Object.fromEntries(["5m", "15m", "1h", "4h", "24h"].map((horizon) => [
        horizon, { status: "collecting", matured_samples: 12, reason: "collecting" },
      ])),
      disclaimer: "Calibration is experimental",
    }));
    if (url.includes("/system/jobs")) return new Response(JSON.stringify([]));
    if (url.includes("/inventory")) return new Response(JSON.stringify(inventory));
    return new Response("not found", { status: 404 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}
function renderApp() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  return render(<QueryClientProvider client={client}><App/></QueryClientProvider>);
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
describe("control center", () => {
  it("renders the overview with live API data", async () => {
    mockApi(); renderApp();
    expect(await screen.findByText("90,500.00")).toBeInTheDocument();
    expect(screen.getByText("BTC/USDT · 5m")).toBeInTheDocument();
    expect(screen.getByTestId("mock-market-chart")).toHaveTextContent("1 candles");
  });
  it("loads the advanced market view and changes timeframe", async () => {
    const fetchMock = mockApi(); renderApp();
    fireEvent.click(await screen.findByText("Mercado"));
    expect(await screen.findByText("Market workbench")).toBeInTheDocument();
    const ema20 = screen.getByRole("button", { name: "EMA 20" });
    expect(ema20).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(ema20);
    expect(ema20).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(screen.getByRole("button", { name: "15m" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("timeframe=15m"), undefined));
  });
  it("submits a dataset job from quick actions", async () => {
    const fetchMock = mockApi(); renderApp();
    fireEvent.click(await screen.findByText("Build dataset"));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/v1/system/jobs", expect.objectContaining({ method: "POST" })));
  });
});

describe("prediction workspace", () => {
  it("renders experimental class probabilities and abstention state", async () => {
    const fetchMock = mockApi();
    renderApp();
    fireEvent.click(await screen.findByText("Predicciones"));
    expect(await screen.findByText("Predicción experimental · no es una señal validada")).toBeInTheDocument();
    expect((await screen.findAllByText("Clase más probable")).length).toBe(5);
    expect(screen.getAllByText("60.0%").length).toBeGreaterThan(0);
    expect(screen.getAllByText("En evaluación").length).toBe(5);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/predictions", undefined);
  });
});


describe("online calibration workspace", () => {
  it("shows maturity and temporal validation for each horizon", async () => {
    const fetchMock = mockApi();
    renderApp();
    fireEvent.click(await screen.findByRole("button", { name: "Online calibration" }));
    expect(await screen.findByText("OUTCOME TRACKING")).toBeInTheDocument();
    expect((await screen.findAllByText("12")).length).toBe(5);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/calibration", undefined);
  });
});


describe("online evaluation workspace", () => {
  it("renders holdout metrics, baselines and reliability bins", async () => {
    const fetchMock = mockApi();
    renderApp();
    fireEvent.click(await screen.findByRole("button", { name: /evaluación online/i }));
    expect(await screen.findByText("MODEL QUALITY LAB")).toBeInTheDocument();
    expect((await screen.findAllByText("0.0800")).length).toBe(5);
    expect((await screen.findAllByText("Uniforme · Log-loss")).length).toBe(5);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/evaluation/online", undefined);
  });
});
