import { describe, expect, it } from "vitest";
import { calculateIndicators } from "./indicators";
import type { Candle } from "./api";

const candles = (count: number, closeAt: (index: number) => number): Candle[] =>
  Array.from({ length: count }, (_, index) => {
    const close = closeAt(index);
    return { open_time: new Date(Date.UTC(2026, 0, 1, 0, index * 5)).toISOString(),
      open: close - 1, high: close + 2, low: close - 2, close, volume: 10 };
  });

describe("calculateIndicators", () => {
  it("returns aligned EMA and Bollinger series after their warmup periods", () => {
    const result = calculateIndicators(candles(60, (i) => 100 + i));
    expect(result.ema20).toHaveLength(41);
    expect(result.ema50).toHaveLength(11);
    expect(result.bollingerUpper).toHaveLength(41);
    expect(result.ema20.at(-1)?.time).toBe(result.ema50.at(-1)?.time);
    expect(result.bollingerUpper[0].value).toBeGreaterThan(result.bollingerMiddle[0].value);
    expect(result.bollingerLower[0].value).toBeLessThan(result.bollingerMiddle[0].value);
  });
  it("handles insufficient history and a flat market", () => {
    const short = calculateIndicators(candles(10, () => 100));
    expect(short.ema20).toHaveLength(0);
    expect(short.rsi14).toBeNull();
    expect(short.atr14).toBeNull();
    const flat = calculateIndicators(candles(30, () => 100));
    expect(flat.rsi14).toBe(50);
    expect(flat.atr14).toBe(4);
  });
  it("calculates RSI boundaries for a continuously rising market", () => {
    expect(calculateIndicators(candles(30, (i) => 100 + i)).rsi14).toBe(100);
  });
  it("deduplicates timestamps before building indicator series", () => {
    const input = candles(60, (i) => 100 + i);
    const duplicate = { ...input[0], close: 999, high: 1001 };
    expect(calculateIndicators([...input, duplicate])).toEqual(calculateIndicators(input));
  });  it("aligns MACD, signal and histogram timestamps after their warm-up", () => {
    const result = calculateIndicators(candles(80, (i) => 100 + Math.sin(i / 3) * 4 + i * 0.2));
    expect(result.macd.length).toBeGreaterThan(result.macdSignal.length);
    expect(result.macdSignal).toHaveLength(result.macdHistogram.length);
    expect(result.macdSignal[0].time).toBe(result.macdHistogram[0].time);
    expect(result.macd[0].time).toBeLessThan(result.macdSignal[0].time);
    expect(result.macd.at(-1)?.value).toEqual(expect.any(Number));
  });
});