import { useEffect, useRef } from "react";
import { CandlestickSeries, ColorType, HistogramSeries, LineSeries, createChart, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import type { Candle } from "./api";
import { toChartData } from "./chart-data";
import { calculateIndicators } from "./indicators";

type Props = { data: Candle[]; height?: number; overlays?: { ema20: boolean; ema50: boolean; bollinger: boolean } };
type Line = ISeriesApi<"Line">;
export function MarketChart({ data, height = 440, overlays = { ema20: false, ema50: false, bollinger: false } }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof createChart> | null>(null);
  const candlesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const linesRef = useRef<{ ema20: Line; ema50: Line; upper: Line; middle: Line; lower: Line } | null>(null);
  const hasFitContent = useRef(false);

  useEffect(() => {
    if (!host.current) return;
    const chart = createChart(host.current, {
      width: host.current.clientWidth, height,
      layout: { background: { type: ColorType.Solid, color: "#101925" }, textColor: "#8fa1b8", fontFamily: "DM Sans, sans-serif" },
      grid: { vertLines: { color: "#1e2a3a" }, horzLines: { color: "#1e2a3a" } },
      rightPriceScale: { borderColor: "#2a394d" },
      timeScale: { borderColor: "#2a394d", timeVisible: true, secondsVisible: false },
      crosshair: { vertLine: { color: "#6f879f", labelBackgroundColor: "#26374c" }, horzLine: { color: "#6f879f", labelBackgroundColor: "#26374c" } },
    });
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#28be96", downColor: "#e65f69", borderUpColor: "#28be96",
      borderDownColor: "#e65f69", wickUpColor: "#28be96", wickDownColor: "#e65f69",
    });
    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" }, priceScaleId: "",
      lastValueVisible: false, priceLineVisible: false,
    });
    volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    const ema20 = chart.addSeries(LineSeries, { color: "#f2c66d", lineWidth: 2, title: "EMA 20", visible: false, lastValueVisible: false });
    const ema50 = chart.addSeries(LineSeries, { color: "#69a9f5", lineWidth: 2, title: "EMA 50", visible: false, lastValueVisible: false });
    const upper = chart.addSeries(LineSeries, { color: "#a58be8", lineWidth: 1, title: "BB upper", visible: false, lastValueVisible: false, priceLineVisible: false });
    const middle = chart.addSeries(LineSeries, { color: "#a58be8", lineWidth: 1, lineStyle: 2, title: "BB middle", visible: false, lastValueVisible: false, priceLineVisible: false });
    const lower = chart.addSeries(LineSeries, { color: "#a58be8", lineWidth: 1, title: "BB lower", visible: false, lastValueVisible: false, priceLineVisible: false });
    chartRef.current = chart;
    candlesRef.current = candleSeries;
    volumeRef.current = volumeSeries;
    linesRef.current = { ema20, ema50, upper, middle, lower };
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width) chart.applyOptions({ width });
    });
    observer.observe(host.current);
    return () => {
      observer.disconnect();
      chart.remove();
      chartRef.current = null; candlesRef.current = null; volumeRef.current = null; linesRef.current = null;
    };
  }, [height]);

  useEffect(() => {
    if (!chartRef.current || !candlesRef.current || !volumeRef.current || !linesRef.current) return;
    const result = toChartData(data);
    candlesRef.current.setData(result.candles);
    volumeRef.current.setData(result.volume);
    const calculated = calculateIndicators(data);
    linesRef.current.ema20.setData(calculated.ema20.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    linesRef.current.ema50.setData(calculated.ema50.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    linesRef.current.upper.setData(calculated.bollingerUpper.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    linesRef.current.middle.setData(calculated.bollingerMiddle.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    linesRef.current.lower.setData(calculated.bollingerLower.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    if (result.candles.length && !hasFitContent.current) {
      chartRef.current.timeScale().fitContent();
      hasFitContent.current = true;
    } else if (!result.candles.length) hasFitContent.current = false;
  }, [data]);

  useEffect(() => {
    const lines = linesRef.current;
    if (!lines) return;
    lines.ema20.applyOptions({ visible: overlays.ema20 });
    lines.ema50.applyOptions({ visible: overlays.ema50 });
    for (const line of [lines.upper, lines.middle, lines.lower]) line.applyOptions({ visible: overlays.bollinger });
  }, [overlays]);

  return <div className="market-chart" data-testid="market-chart">
    {data.length === 0 && <div className="chart-empty">Esperando datos OHLCV...</div>}
    <div ref={host} style={{ width: "100%", height }} />
    <div className="chart-attribution">Charting by <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView Lightweight Charts™</a></div>
  </div>;
}
