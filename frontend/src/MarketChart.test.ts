import { describe, expect, it } from "vitest";
import { toChartData } from "./chart-data";
import type { Candle } from "./api";
const candle = (open_time: string, open: number, high: number, low: number, close: number, volume: number): Candle =>
  ({ open_time, open, high, low, close, volume });
describe("toChartData", () => {
  it("sorts candles chronologically and creates OHLC and volume series", () => {
    const result = toChartData([
      candle("2026-01-01T00:05:00Z", 10, 13, 9, 12, 250),
      candle("2026-01-01T00:00:00Z", 8, 11, 7, 9, 180),
    ]);
    expect(result.candles.map((item) => item.close)).toEqual([9, 12]);
    expect(result.volume.map((item) => item.value)).toEqual([180, 250]);
    expect(result.volume[0].color).toContain("38, 190, 150");
  });
  it("removes duplicate timestamps and malformed values", () => {
    const result = toChartData([
      candle("2026-01-01T00:00:00Z", 10, 12, 9, 11, 100),
      candle("2026-01-01T00:00:00Z", 10, 12, 9, 11, 200),
      candle("invalid-date", 10, 12, 9, 11, 100),
      candle("2026-01-01T00:10:00Z", 10, Number.NaN, 9, 11, 100),
    ]);
    expect(result.candles).toHaveLength(1);
    expect(result.volume).toHaveLength(1);
  });
  it("marks down candles with the bearish volume color", () => {
    const result = toChartData([candle("2026-01-01T00:00:00Z", 12, 13, 8, 9, 100)]);
    expect(result.volume[0].color).toContain("230, 95, 105");
  });
  it("returns empty arrays for empty input", () => {
    expect(toChartData([])).toEqual({ candles: [], volume: [] });
  });
});
