import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
vi.mock("./MarketChart", () => ({ MarketChart: ({ data }: { data: unknown[] }) => <div data-testid="mock-market-chart">{data.length} candles</div> }));
const candle = { open_time: "2026-12-09T12:00:00Z", open: 90000, high: 91000, low: 89500, close: 90500, volume: 12 };
const source = { exchange: "binance", market_type: "spot", symbol: "BTC/USDT", timeframe: "5m", last_candle_at: "2026-12-09T12:00:00Z", last_error: null, consecutive_errors: 0 };
const inventory = { datasets: [], models: [], evaluations: [], logs: [] };
function mockApi() {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (init?.method === "POST") return new Response(JSON.stringify({ id: "job-1", task: "build_dataset", status: "queued", started_at: new Date().toISOString() }));
    if (url.endsWith("/health")) return new Response(JSON.stringify({ status: "ok" }));
    if (url.includes("/ingestion")) return new Response(JSON.stringify([source]));
    if (url.includes("/candles")) return new Response(JSON.stringify([candle]));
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
