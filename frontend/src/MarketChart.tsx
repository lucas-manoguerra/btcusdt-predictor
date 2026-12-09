import { useEffect, useRef } from "react";
import { CandlestickSeries, ColorType, HistogramSeries, LineSeries, createChart, type IChartApi, type IRange, type Time, type ISeriesApi, type UTCTimestamp } from "lightweight-charts";
import type { Candle } from "./api";
import { toChartData } from "./chart-data";
import { calculateIndicators } from "./indicators";

type Props = { data: Candle[]; height?: number; overlays?: { ema20: boolean; ema50: boolean; bollinger: boolean } };
type Line = ISeriesApi<"Line">;
const chartOptions = (width: number, height: number) => ({
  width, height,
  layout: { background: { type: ColorType.Solid as const, color: "#101925" }, textColor: "#8fa1b8", fontFamily: "DM Sans, sans-serif" },
  grid: { vertLines: { color: "#1e2a3a" }, horzLines: { color: "#1e2a3a" } },
  rightPriceScale: { borderColor: "#2a394d" },
  timeScale: { borderColor: "#2a394d", timeVisible: true, secondsVisible: false },
  crosshair: { vertLine: { color: "#6f879f", labelBackgroundColor: "#26374c" }, horzLine: { color: "#6f879f", labelBackgroundColor: "#26374c" } },
});
export function MarketChart({ data, height = 440, overlays = { ema20: false, ema50: false, bollinger: false } }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const rsiHost = useRef<HTMLDivElement>(null);
  const macdHost = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const rsiChartRef = useRef<IChartApi | null>(null);
  const macdChartRef = useRef<IChartApi | null>(null);
  const candlesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const linesRef = useRef<{ ema20: Line; ema50: Line; upper: Line; middle: Line; lower: Line } | null>(null);
  const rsiRef = useRef<Line | null>(null);
  const macdRef = useRef<{ line: Line; signal: Line; histogram: ISeriesApi<"Histogram"> } | null>(null);
  const hasFitContent = useRef(false);
  const crosshairValues = useRef<{ price: Map<number, number>; rsi: Map<number, number>; macd: Map<number, number> }>({
    price: new Map(), rsi: new Map(), macd: new Map(),
  });

  useEffect(() => {
    if (!host.current || !rsiHost.current || !macdHost.current) return;
    const chart = createChart(host.current, { ...chartOptions(host.current.clientWidth, height), rightPriceScale: { borderColor: "#2a394d", scaleMargins: { top: 0.08, bottom: 0.2 } } });
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#28be96", downColor: "#e65f69", borderUpColor: "#28be96",
      borderDownColor: "#e65f69", wickUpColor: "#28be96", wickDownColor: "#e65f69",
    });
    const volumeSeries = chart.addSeries(HistogramSeries, { priceFormat: { type: "volume" }, priceScaleId: "", lastValueVisible: false, priceLineVisible: false });
    volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    const ema20 = chart.addSeries(LineSeries, { color: "#f2c66d", lineWidth: 2, title: "EMA 20", visible: false, lastValueVisible: false });
    const ema50 = chart.addSeries(LineSeries, { color: "#69a9f5", lineWidth: 2, title: "EMA 50", visible: false, lastValueVisible: false });
    const upper = chart.addSeries(LineSeries, { color: "#a58be8", lineWidth: 1, title: "BB upper", visible: false, lastValueVisible: false, priceLineVisible: false });
    const middle = chart.addSeries(LineSeries, { color: "#a58be8", lineWidth: 1, lineStyle: 2, title: "BB middle", visible: false, lastValueVisible: false, priceLineVisible: false });
    const lower = chart.addSeries(LineSeries, { color: "#a58be8", lineWidth: 1, title: "BB lower", visible: false, lastValueVisible: false, priceLineVisible: false });
    const rsiChart = createChart(rsiHost.current, { ...chartOptions(rsiHost.current.clientWidth, 145), rightPriceScale: { borderColor: "#2a394d", scaleMargins: { top: 0.12, bottom: 0.12 } }, timeScale: { borderColor: "#2a394d", visible: false } });
    const rsiSeries = rsiChart.addSeries(LineSeries, { color: "#b89af5", lineWidth: 2, title: "RSI 14", lastValueVisible: true, priceLineVisible: false });
    rsiSeries.createPriceLine({ price: 70, color: "#e65f69", lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "70" });
    rsiSeries.createPriceLine({ price: 30, color: "#28be96", lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "30" });
    const macdChart = createChart(macdHost.current, { ...chartOptions(macdHost.current.clientWidth, 155), timeScale: { borderColor: "#2a394d", timeVisible: true, secondsVisible: false } });
    const macdLine = macdChart.addSeries(LineSeries, { color: "#69a9f5", lineWidth: 2, title: "MACD", lastValueVisible: true, priceLineVisible: false });
    const signalLine = macdChart.addSeries(LineSeries, { color: "#f2c66d", lineWidth: 2, title: "Signal", lastValueVisible: true, priceLineVisible: false });
    const macdHistogram = macdChart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false, base: 0 });
    const charts = [chart, rsiChart, macdChart];
    let syncing = false;
    const rangeHandlers = charts.map((source) => (range: IRange<Time> | null) => {
      if (syncing || !range) return;
      syncing = true;
      charts.filter((target) => target !== source).forEach((target) => target.timeScale().setVisibleRange(range));
      syncing = false;
    });
    charts.forEach((source, index) => source.timeScale().subscribeVisibleTimeRangeChange(rangeHandlers[index]));
    const crosshairSeries = [candleSeries, rsiSeries, macdLine];
    const crosshairHandlers = charts.map((source, sourceIndex) => {
      const handler: Parameters<IChartApi["subscribeCrosshairMove"]>[0] = (param) => {
        if (syncing) return;
        syncing = true;
        const time = typeof param.time === "number" ? param.time : null;
        charts.forEach((target, targetIndex) => {
          if (targetIndex === sourceIndex) return;
          if (time === null) {
            target.clearCrosshairPosition();
            return;
          }
          const key = targetIndex === 0 ? "price" : targetIndex === 1 ? "rsi" : "macd";
          const value = crosshairValues.current[key].get(time);
          if (value === undefined) target.clearCrosshairPosition();
          else target.setCrosshairPosition(value, param.time!, crosshairSeries[targetIndex]);
        });
        syncing = false;
      };
      source.subscribeCrosshairMove(handler);
      return handler;
    });
    chartRef.current = chart; rsiChartRef.current = rsiChart; macdChartRef.current = macdChart;
    candlesRef.current = candleSeries; volumeRef.current = volumeSeries;
    linesRef.current = { ema20, ema50, upper, middle, lower };
    rsiRef.current = rsiSeries;
    macdRef.current = { line: macdLine, signal: signalLine, histogram: macdHistogram };
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width) charts.forEach((item) => item.applyOptions({ width }));
    });
    observer.observe(host.current);
    return () => {
      observer.disconnect();
      charts.forEach((item, index) => {
        item.timeScale().unsubscribeVisibleTimeRangeChange(rangeHandlers[index]);
        item.unsubscribeCrosshairMove(crosshairHandlers[index]);
        item.remove();
      });
      chartRef.current = null; rsiChartRef.current = null; macdChartRef.current = null;
      candlesRef.current = null; volumeRef.current = null; linesRef.current = null; rsiRef.current = null; macdRef.current = null;
    };
  }, [height]);

  useEffect(() => {
    if (!chartRef.current || !candlesRef.current || !volumeRef.current || !linesRef.current || !rsiRef.current || !macdRef.current) return;
    const result = toChartData(data);
    candlesRef.current.setData(result.candles);
    volumeRef.current.setData(result.volume);
    const calculated = calculateIndicators(data);
    const points = (values: { time: number; value: number }[]) => values.map((p) => ({ time: p.time as UTCTimestamp, value: p.value }));
    linesRef.current.ema20.setData(points(calculated.ema20));
    linesRef.current.ema50.setData(points(calculated.ema50));
    linesRef.current.upper.setData(points(calculated.bollingerUpper));
    linesRef.current.middle.setData(points(calculated.bollingerMiddle));
    linesRef.current.lower.setData(points(calculated.bollingerLower));
    rsiRef.current.setData(points(calculated.rsi14Series));
    macdRef.current.line.setData(points(calculated.macd));
    macdRef.current.signal.setData(points(calculated.macdSignal));
    macdRef.current.histogram.setData(calculated.macdHistogram.map((p) => ({ time: p.time as UTCTimestamp, value: p.value, color: p.value >= 0 ? "#28be9680" : "#e65f6980" })));
    crosshairValues.current = {
      price: new Map(result.candles.map((p) => [p.time as number, p.close])),
      rsi: new Map(calculated.rsi14Series.map((p) => [p.time, p.value])),
      macd: new Map(calculated.macd.map((p) => [p.time, p.value])),
    };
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
    <div className="subchart-heading"><span>RSI · 14</span><small>Momentum · bandas 30 / 70</small></div>
    <div ref={rsiHost} style={{ width: "100%", height: 145 }} />
    <div className="subchart-heading"><span>MACD · 12 / 26 / 9</span><small>MACD · señal · histograma</small></div>
    <div ref={macdHost} style={{ width: "100%", height: 155 }} />
    <div className="chart-attribution">Charting by <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView Lightweight Charts™</a></div>
  </div>;
}
