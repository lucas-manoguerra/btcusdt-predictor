import type { CandlestickData, HistogramData, Time } from "lightweight-charts";
import type { Candle } from "./api";

export function toChartData(candles: Candle[]) {
  const sorted = [...candles].sort((a, b) => new Date(a.open_time).getTime() - new Date(b.open_time).getTime());
  const seen = new Set<number>();
  const unique = sorted.filter((candle) => {
    const time = Math.floor(new Date(candle.open_time).getTime() / 1000);
    if (!Number.isFinite(time) || seen.has(time)) return false;
    seen.add(time);
    return [candle.open, candle.high, candle.low, candle.close, candle.volume].every(Number.isFinite);
  });
  return {
    candles: unique.map((candle): CandlestickData<Time> => ({
      time: Math.floor(new Date(candle.open_time).getTime() / 1000) as Time,
      open: candle.open, high: candle.high, low: candle.low, close: candle.close,
    })),
    volume: unique.map((candle): HistogramData<Time> => ({
      time: Math.floor(new Date(candle.open_time).getTime() / 1000) as Time,
      value: candle.volume,
      color: candle.close >= candle.open ? "rgba(38, 190, 150, 0.55)" : "rgba(230, 95, 105, 0.55)",
    })),
  };
}
