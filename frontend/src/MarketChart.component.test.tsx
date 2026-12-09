import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MarketChart } from "./MarketChart";
import type { Candle } from "./api";

const { createChartMock, setCandles, setVolume, fitContent, removeChart } = vi.hoisted(() => ({
  createChartMock: vi.fn(), setCandles: vi.fn(), setVolume: vi.fn(), fitContent: vi.fn(), removeChart: vi.fn(),
}));
vi.mock("lightweight-charts", () => ({
  CandlestickSeries: {}, HistogramSeries: {}, LineSeries: {}, ColorType: { Solid: "solid" },
  createChart: createChartMock,
}));
class ResizeObserverMock {
  observe = vi.fn();
  disconnect = vi.fn();
  constructor(_callback: ResizeObserverCallback) {}
}
const candle: Candle = { open_time: "2026-12-09T12:00:00Z", open: 100, high: 110, low: 90, close: 105, volume: 42 };
beforeEach(() => {
  vi.stubGlobal("ResizeObserver", ResizeObserverMock);
  createChartMock.mockReturnValue({
    addSeries: vi.fn().mockImplementationOnce(() => ({ setData: setCandles })).mockImplementationOnce(() => ({ setData: setVolume, priceScale: () => ({ applyOptions: vi.fn() }) })).mockImplementation(() => ({ setData: vi.fn(), applyOptions: vi.fn(), createPriceLine: vi.fn() })),
    timeScale: () => ({ fitContent, subscribeVisibleTimeRangeChange: vi.fn(), unsubscribeVisibleTimeRangeChange: vi.fn(), setVisibleRange: vi.fn() }), subscribeCrosshairMove: vi.fn(), unsubscribeCrosshairMove: vi.fn(), setCrosshairPosition: vi.fn(), clearCrosshairPosition: vi.fn(), applyOptions: vi.fn(), remove: removeChart,
  });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("MarketChart component", () => {
  it("creates OHLC and volume series and fits the first data range", () => {
    render(<MarketChart data={[candle]}/>);
    expect(screen.getByTestId("market-chart")).toBeInTheDocument();
    expect(createChartMock).toHaveBeenCalledTimes(3);
    expect(createChartMock.mock.results[0].value.subscribeCrosshairMove).toHaveBeenCalledTimes(3);
    expect(setCandles).toHaveBeenCalledWith([expect.objectContaining({ open: 100, high: 110, low: 90, close: 105 })]);
    expect(setVolume).toHaveBeenCalledWith([expect.objectContaining({ value: 42 })]);
    expect(fitContent).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: /TradingView Lightweight Charts/i })).toHaveAttribute("href", "https://www.tradingview.com/");
  });
  it("shows an empty state and removes the chart on unmount", () => {
    const view = render(<MarketChart data={[]}/>);
    expect(screen.getByText("Esperando datos OHLCV...")).toBeInTheDocument();
    view.unmount();
    expect(removeChart).toHaveBeenCalledTimes(3);
  });
});
