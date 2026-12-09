import type { Candle } from "./api";

export type IndicatorPoint = { time: number; value: number };
export type MarketIndicators = {
  ema20: IndicatorPoint[];
  ema50: IndicatorPoint[];
  bollingerUpper: IndicatorPoint[];
  bollingerMiddle: IndicatorPoint[];
  bollingerLower: IndicatorPoint[];
  rsi14: number | null;
  rsi14Series: IndicatorPoint[];
  atr14: number | null;
  macd: IndicatorPoint[];
  macdSignal: IndicatorPoint[];
  macdHistogram: IndicatorPoint[];
};

function ema(values: number[], period: number): number[] {
  const result: number[] = [];
  const alpha = 2 / (period + 1);
  let previous: number | null = null;
  values.forEach((value, index) => {
    previous = previous === null ? value : value * alpha + previous * (1 - alpha);
    if (index >= period - 1) result.push(previous);
  });
  return result;
}

export function calculateIndicators(input: Candle[]): MarketIndicators {
  const rows = [...input].sort((a, b) => Date.parse(a.open_time) - Date.parse(b.open_time))
    .filter((c) => Number.isFinite(Date.parse(c.open_time)) &&
      [c.high, c.low, c.close].every(Number.isFinite));
  const times = rows.map((c) => Math.floor(Date.parse(c.open_time) / 1000));
  const closes = rows.map((c) => c.close);
  const toPoints = (values: number[], offset: number): IndicatorPoint[] =>
    values.map((value, index) => ({ time: times[index + offset], value }));

  const ema20Values = ema(closes, 20);
  const ema50Values = ema(closes, 50);
  const upper: number[] = [], middle: number[] = [], lower: number[] = [];
  for (let i = 19; i < closes.length; i++) {
    const window = closes.slice(i - 19, i + 1);
    const mean = window.reduce((sum, value) => sum + value, 0) / 20;
    const variance = window.reduce((sum, value) => sum + (value - mean) ** 2, 0) / 20;
    const deviation = Math.sqrt(variance);
    middle.push(mean); upper.push(mean + 2 * deviation); lower.push(mean - 2 * deviation);
  }

  const changes = closes.slice(1).map((value, index) => value - closes[index]);
  const rsiValues: number[] = [];
  if (changes.length >= 14) {
    let avgGain = changes.slice(0, 14).reduce((sum, change) => sum + Math.max(change, 0), 0) / 14;
    let avgLoss = changes.slice(0, 14).reduce((sum, change) => sum + Math.max(-change, 0), 0) / 14;
    const rsi = () => avgLoss === 0 ? (avgGain === 0 ? 50 : 100) : 100 - 100 / (1 + avgGain / avgLoss);
    rsiValues.push(rsi());
    for (const change of changes.slice(14)) {
      avgGain = (avgGain * 13 + Math.max(change, 0)) / 14;
      avgLoss = (avgLoss * 13 + Math.max(-change, 0)) / 14;
      rsiValues.push(rsi());
    }
  }

  const trueRanges = rows.slice(1).map((c, index) =>
    Math.max(c.high - c.low, Math.abs(c.high - rows[index].close), Math.abs(c.low - rows[index].close)));
  let atr14: number | null = null;
  if (trueRanges.length >= 14) {
    atr14 = trueRanges.slice(0, 14).reduce((sum, value) => sum + value, 0) / 14;
    for (const range of trueRanges.slice(14)) atr14 = (atr14 * 13 + range) / 14;
  }

  const ema12 = ema(closes, 12);
  const ema26 = ema(closes, 26);
  const macdValues = ema12.slice(14).map((value, index) => value - ema26[index]);
  const signalValues = ema(macdValues, 9);
  const macdOffset = closes.length - macdValues.length;
  const signalOffset = macdOffset + 8;
  const histogram = macdValues.slice(8).map((value, index) => value - signalValues[index]);

  return {
    ema20: toPoints(ema20Values, 19),
    ema50: toPoints(ema50Values, 49),
    bollingerUpper: toPoints(upper, 19),
    bollingerMiddle: toPoints(middle, 19),
    bollingerLower: toPoints(lower, 19),
    rsi14: rsiValues.at(-1) ?? null,
    rsi14Series: toPoints(rsiValues, 14),
    atr14,
    macd: toPoints(macdValues, macdOffset),
    macdSignal: toPoints(signalValues, signalOffset),
    macdHistogram: toPoints(histogram, signalOffset),
  };
}
