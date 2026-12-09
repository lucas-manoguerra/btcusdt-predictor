import { useEffect, useRef } from "react";
import { CandlestickSeries, ColorType, HistogramSeries, createChart, type ISeriesApi } from "lightweight-charts";
import type { Candle } from "./api";
import { toChartData } from "./chart-data";

type Props = { data: Candle[]; height?: number };
export function MarketChart({ data, height = 440 }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<ReturnType<typeof createChart> | null>(null);
  const candlesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeRef = useRef<ISeriesApi<"Histogram"> | null>(null);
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
    chartRef.current = chart;
    candlesRef.current = candleSeries;
    volumeRef.current = volumeSeries;
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width;
      if (width) chart.applyOptions({ width });
    });
    observer.observe(host.current);
    return () => {
      observer.disconnect();
      chart.remove();
      chartRef.current = null;
      candlesRef.current = null;
      volumeRef.current = null;
    };
  }, [height]);

  useEffect(() => {
    if (!chartRef.current || !candlesRef.current || !volumeRef.current) return;
    const result = toChartData(data);
    candlesRef.current.setData(result.candles);
    volumeRef.current.setData(result.volume);
    if (result.candles.length && !hasFitContent.current) {
      chartRef.current.timeScale().fitContent();
      hasFitContent.current = true;
    } else if (!result.candles.length) {
      hasFitContent.current = false;
    }
  }, [data]);

  return <div className="market-chart" data-testid="market-chart">
    {data.length === 0 && <div className="chart-empty">Esperando datos OHLCV...</div>}
    <div ref={host} style={{ width: "100%", height }} />
    <div className="chart-attribution">Charting by <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView Lightweight Charts™</a></div>
  </div>;
}
