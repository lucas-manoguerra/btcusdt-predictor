import type { CandlestickData, HistogramData, Time } from "lightweight-charts";
import type { Candle } from "./api";

export function normalizeCandles(candles: Candle[]): Candle[] {
  const sorted = candles
    .filter((candle) => {
      const time = Date.parse(candle.open_time);
      const values = [candle.open, candle.high, candle.low, candle.close, candle.volume];
      return Number.isFinite(time) &&
        values.every(Number.isFinite) &&
        candle.high >= Math.max(candle.open, candle.close) &&
        candle.low <= Math.min(candle.open, candle.close) &&
        candle.high >= candle.low &&
        candle.volume >= 0;
    })
    .sort((a, b) => Date.parse(a.open_time) - Date.parse(b.open_time));

  const seen = new Set<number>();
  return sorted.filter((candle) => {
    const time = Math.floor(Date.parse(candle.open_time) / 1000);
    if (seen.has(time)) return false;
    seen.add(time);
    return true;
  });
}

export function toChartData(candles: Candle[]) {
  const normalized = normalizeCandles(candles);
  return {
    candles: normalized.map((candle): CandlestickData<Time> => ({
      time: Math.floor(Date.parse(candle.open_time) / 1000) as Time,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close,
    })),
    volume: normalized.map((candle): HistogramData<Time> => ({
      time: Math.floor(Date.parse(candle.open_time) / 1000) as Time,
      value: candle.volume,
      color: candle.close >= candle.open ? "rgba(38, 190, 150, 0.55)" : "rgba(230, 95, 105, 0.55)",
    })),
  };
}
