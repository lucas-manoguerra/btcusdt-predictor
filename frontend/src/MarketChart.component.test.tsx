import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MarketChart } from "./MarketChart";
import type { Candle } from "./api";

const mocks = vi.hoisted(() => ({
  createChart: vi.fn(),
  fitContent: vi.fn(),
  remove: vi.fn(),
  addPane: vi.fn(),
  addSeries: vi.fn(),
  series: [] as Array<{
    setData: ReturnType<typeof vi.fn>;
    update: ReturnType<typeof vi.fn>;
    applyOptions: ReturnType<typeof vi.fn>;
    createPriceLine: ReturnType<typeof vi.fn>;
    priceScale: () => { applyOptions: ReturnType<typeof vi.fn> };
  }>,
}));

vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {},
  HistogramSeries: {},
  LineSeries: {},
  ColorType: { Solid: "solid" },
  createChart: mocks.createChart,
}));

const candle = (open_time: string, close = 105): Candle => ({
  open_time,
  open: 100,
  high: Math.max(110, close),
  low: 90,
  close,
  volume: 42,
});

const makeSeries = () => ({
  setData: vi.fn(),
  update: vi.fn(),
  applyOptions: vi.fn(),
  createPriceLine: vi.fn(),
  priceScale: () => ({ applyOptions: vi.fn() }),
});

beforeEach(() => {
  mocks.series = Array.from({ length: 11 }, makeSeries);
  mocks.addSeries.mockImplementation(() => mocks.series.shift());
  mocks.addPane.mockReturnValue({ setHeight: vi.fn() });
  mocks.createChart.mockReturnValue({
    addPane: mocks.addPane,
    addSeries: mocks.addSeries,
    panes: () => [{ setHeight: vi.fn() }],
    timeScale: () => ({ fitContent: mocks.fitContent }),
    remove: mocks.remove,
  });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("MarketChart component", () => {
  it("creates one multi-pane chart and populates OHLCV and indicator series", () => {
    render(<MarketChart data={[candle("2026-12-09T12:00:00Z")]}/>);
    expect(screen.getByTestId("market-chart")).toBeInTheDocument();
    expect(mocks.createChart).toHaveBeenCalledOnce();
    expect(mocks.createChart).toHaveBeenCalledWith(
      expect.any(HTMLDivElement),
      expect.objectContaining({ autoSize: true, layout: expect.objectContaining({ attributionLogo: true }) }),
    );
    expect(mocks.addPane).toHaveBeenCalledTimes(2);
    expect(mocks.addSeries).toHaveBeenCalledTimes(11);
    expect(mocks.addSeries).toHaveBeenNthCalledWith(8, expect.anything(), expect.anything(), 1);
    expect(mocks.addSeries).toHaveBeenNthCalledWith(9, expect.anything(), expect.anything(), 2);
    expect(mocks.fitContent).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: /TradingView Lightweight Charts/i }))
      .toHaveAttribute("href", "https://www.tradingview.com/");
  });

  it("updates the last candle incrementally when timestamps are unchanged", () => {
    const first = candle("2026-12-09T12:00:00Z", 105);
    const view = render(<MarketChart data={[first]}/>);
    const candleSeries = mocks.addSeries.mock.results[0].value;
    expect(candleSeries.setData).toHaveBeenCalledOnce();

    view.rerender(<MarketChart data={[{ ...first, close: 106, high: 110 }]}/>);
    expect(candleSeries.update).toHaveBeenCalledWith(expect.objectContaining({ close: 106 }));
    expect(candleSeries.setData).toHaveBeenCalledOnce();
  });

  it("shows an empty state and removes the chart on unmount", () => {
    const view = render(<MarketChart data={[]}/>);
    expect(screen.getByText("Esperando datos OHLCV...")).toBeInTheDocument();
    view.unmount();
    expect(mocks.remove).toHaveBeenCalledOnce();
  });
});