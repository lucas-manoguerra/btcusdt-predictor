import { describe, expect, it } from "vitest";
import { toChartData } from "./chart-data";
import type { Candle } from "./api";

const candle = (open_time: string, open: number, high: number, low: number, close: number, volume: number): Candle =>
  ({ open_time, open, high, low, close, volume });

describe("toChartData", () => {
  it("rejects invalid OHLC relationships and retains valid candles", () => {
    const result = toChartData([
      candle("2026-01-01T00:00:00Z", 10, 9, 8, 11, 100),
      candle("2026-01-01T00:05:00Z", 10, 12, 9, 11, 100),
    ]);
    expect(result.candles).toHaveLength(1);
    expect(result.candles[0].time).toBe(Math.floor(Date.parse("2026-01-01T00:05:00Z") / 1000));
  });
});
