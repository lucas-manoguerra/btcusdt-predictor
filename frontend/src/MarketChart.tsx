import { useEffect, useRef } from "react";
import {
  CandlestickSeries,
  ColorType,
  HistogramSeries,
  LineSeries,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import type { Candle } from "./api";
import { normalizeCandles, toChartData } from "./chart-data";
import { calculateIndicators } from "./indicators";

type Props = {
  data: Candle[];
  height?: number;
  overlays?: { ema20: boolean; ema50: boolean; bollinger: boolean };
};
type Line = ISeriesApi<"Line">;
type ChartSeries = {
  candles: ISeriesApi<"Candlestick">;
  volume: ISeriesApi<"Histogram">;
  ema20: Line;
  ema50: Line;
  upper: Line;
  middle: Line;
  lower: Line;
  rsi: Line;
  macd: Line;
  signal: Line;
  macdHistogram: ISeriesApi<"Histogram">;
};

const DEFAULT_OVERLAYS = { ema20: false, ema50: false, bollinger: false };
const chartOptions = {
  autoSize: true,
  layout: {
    background: { type: ColorType.Solid, color: "#101925" },
    textColor: "#8fa1b8",
    fontFamily: "DM Sans, sans-serif",
    attributionLogo: true,
    panes: { enableResize: true, separatorColor: "#243247", separatorHoverColor: "#31445e" },
  },
  grid: {
    vertLines: { color: "#1e2a3a" },
    horzLines: { color: "#1e2a3a" },
  },
  rightPriceScale: { borderColor: "#2a394d", scaleMargins: { top: 0.08, bottom: 0.2 } },
  timeScale: {
    borderColor: "#2a394d",
    timeVisible: true,
    secondsVisible: false,
    rightOffset: 6,
    barSpacing: 8,
  },
  crosshair: {
    vertLine: { color: "#6f879f", labelBackgroundColor: "#26374c" },
    horzLine: { color: "#6f879f", labelBackgroundColor: "#26374c" },
  },
};

function indicatorPoints(values: { time: number; value: number }[]) {
  return values.map((point) => ({
    time: point.time as UTCTimestamp,
    value: point.value,
  }));
}

export function MarketChart({
  data,
  height = 440,
  overlays = DEFAULT_OVERLAYS,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ChartSeries | null>(null);
  const previousCandles = useRef<Candle[]>([]);
  const hasFitContent = useRef(false);

  useEffect(() => {
    if (!host.current) return;

    const chart = createChart(host.current, chartOptions);
    const rsiPane = chart.addPane();
    const macdPane = chart.addPane();
    chart.panes()[0]?.setHeight(height);
    rsiPane.setHeight(145);
    macdPane.setHeight(155);

    const candles = chart.addSeries(CandlestickSeries, {
      upColor: "#28be96",
      downColor: "#e65f69",
      borderUpColor: "#28be96",
      borderDownColor: "#e65f69",
      wickUpColor: "#28be96",
      wickDownColor: "#e65f69",
      title: "BTC/USDT",
    }, 0);

    const volume = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "",
      lastValueVisible: false,
      priceLineVisible: false,
    }, 0);
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

    const ema20 = chart.addSeries(LineSeries, {
      color: "#f2c66d",
      lineWidth: 2,
      title: "EMA 20",
      visible: false,
      lastValueVisible: false,
    }, 0);
    const ema50 = chart.addSeries(LineSeries, {
      color: "#69a9f5",
      lineWidth: 2,
      title: "EMA 50",
      visible: false,
      lastValueVisible: false,
    }, 0);
    const upper = chart.addSeries(LineSeries, {
      color: "#a58be8",
      lineWidth: 1,
      title: "BB upper",
      visible: false,
      lastValueVisible: false,
      priceLineVisible: false,
    }, 0);
    const middle = chart.addSeries(LineSeries, {
      color: "#a58be8",
      lineWidth: 1,
      lineStyle: 2,
      title: "BB middle",
      visible: false,
      lastValueVisible: false,
      priceLineVisible: false,
    }, 0);
    const lower = chart.addSeries(LineSeries, {
      color: "#a58be8",
      lineWidth: 1,
      title: "BB lower",
      visible: false,
      lastValueVisible: false,
      priceLineVisible: false,
    }, 0);

    const rsi = chart.addSeries(LineSeries, {
      color: "#b89af5",
      lineWidth: 2,
      title: "RSI 14",
      lastValueVisible: true,
      priceLineVisible: false,
      autoscaleInfoProvider: () => ({
        priceRange: { minValue: 0, maxValue: 100 },
      }),
    }, 1);
    rsi.createPriceLine({
      price: 70,
      color: "#e65f69",
      lineWidth: 1,
      lineStyle: 2,
      axisLabelVisible: true,
      title: "70",
    });
    rsi.createPriceLine({
      price: 30,
      color: "#28be96",
      lineWidth: 1,
      lineStyle: 2,
      axisLabelVisible: true,
      title: "30",
    });

    const macd = chart.addSeries(LineSeries, {
      color: "#69a9f5",
      lineWidth: 2,
      title: "MACD",
      lastValueVisible: true,
      priceLineVisible: false,
    }, 2);
    const signal = chart.addSeries(LineSeries, {
      color: "#f2c66d",
      lineWidth: 2,
      title: "Signal",
      lastValueVisible: true,
      priceLineVisible: false,
    }, 2);
    const macdHistogram = chart.addSeries(HistogramSeries, {
      priceLineVisible: false,
      lastValueVisible: false,
      base: 0,
    }, 2);

    chartRef.current = chart;
    seriesRef.current = {
      candles, volume, ema20, ema50, upper, middle, lower,
      rsi, macd, signal, macdHistogram,
    };

    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      previousCandles.current = [];
      hasFitContent.current = false;
    };
  }, [height]);

  useEffect(() => {
    const chart = chartRef.current;
    const series = seriesRef.current;
    if (!chart || !series) return;

    const normalized = toChartData(data);
    const indicators = calculateIndicators(data);
    const currentCandles = normalizeCandles(data);
    const previous = previousCandles.current;
    const sameCandle = (left: Candle, right: Candle) =>
      left.open_time === right.open_time && left.open === right.open &&
      left.high === right.high && left.low === right.low &&
      left.close === right.close && left.volume === right.volume;
    const samePrefix = previous.length === currentCandles.length && previous.length > 0 &&
      previous.slice(0, -1).every((candle, index) => sameCandle(candle, currentCandles[index]));
    const appendOnly = previous.length > 0 && currentCandles.length === previous.length + 1 &&
      previous.every((candle, index) => sameCandle(candle, currentCandles[index]));
    const canUpdateTail = samePrefix || appendOnly;
    const tailChanged = !previous.length || !currentCandles.length ||
      !sameCandle(previous.at(-1)!, currentCandles.at(-1)!);
    const times = normalized.candles.map((point) => point.time as number);
    const candleTail = normalized.candles.at(-1);
    const volumeTail = normalized.volume.at(-1);
    const setAllData = !hasFitContent.current || (!canUpdateTail && (currentCandles.length > 0 || previous.length > 0));

    if (setAllData) {
      series.candles.setData(normalized.candles);
      series.volume.setData(normalized.volume);
      series.ema20.setData(indicatorPoints(indicators.ema20));
      series.ema50.setData(indicatorPoints(indicators.ema50));
      series.upper.setData(indicatorPoints(indicators.bollingerUpper));
      series.middle.setData(indicatorPoints(indicators.bollingerMiddle));
      series.lower.setData(indicatorPoints(indicators.bollingerLower));
      series.rsi.setData(indicatorPoints(indicators.rsi14Series));
      series.macd.setData(indicatorPoints(indicators.macd));
      series.signal.setData(indicatorPoints(indicators.macdSignal));
      series.macdHistogram.setData(indicators.macdHistogram.map((point) => ({
        time: point.time as UTCTimestamp,
        value: point.value,
        color: point.value >= 0 ? "#28be9680" : "#e65f6980",
      })));
    } else if (canUpdateTail && tailChanged) {
      if (candleTail) series.candles.update(candleTail);
      if (volumeTail) series.volume.update(volumeTail);
      const updateLine = (target: Line, points: { time: number; value: number }[]) => {
        const tail = points.at(-1);
        if (tail) target.update({ time: tail.time as UTCTimestamp, value: tail.value });
      };
      updateLine(series.ema20, indicators.ema20);
      updateLine(series.ema50, indicators.ema50);
      updateLine(series.upper, indicators.bollingerUpper);
      updateLine(series.middle, indicators.bollingerMiddle);
      updateLine(series.lower, indicators.bollingerLower);
      updateLine(series.rsi, indicators.rsi14Series);
      updateLine(series.macd, indicators.macd);
      updateLine(series.signal, indicators.macdSignal);
      const histogramTail = indicators.macdHistogram.at(-1);
      if (histogramTail) series.macdHistogram.update({
        time: histogramTail.time as UTCTimestamp,
        value: histogramTail.value,
        color: histogramTail.value >= 0 ? "#28be9680" : "#e65f6980",
      });
    }

    previousCandles.current = currentCandles;
    if (times.length && !hasFitContent.current) {
      chart.timeScale().fitContent();
      hasFitContent.current = true;
    } else if (!times.length) {
      hasFitContent.current = false;
    }
  }, [data]);

  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;
    series.ema20.applyOptions({ visible: overlays.ema20 });
    series.ema50.applyOptions({ visible: overlays.ema50 });
    for (const line of [series.upper, series.middle, series.lower]) {
      line.applyOptions({ visible: overlays.bollinger });
    }
  }, [overlays]);

  return (
    <div className="market-chart" data-testid="market-chart">
      {data.length === 0 && <div className="chart-empty">Esperando datos OHLCV...</div>}
      <div ref={host} style={{ width: "100%", height: height + 300 }} />
      <div className="chart-pane-label" style={{ top: height + 7 }}>RSI 14 <span>Momentum - bandas 30 / 70</span></div>
      <div className="chart-pane-label" style={{ top: height + 152 }}>MACD <span>12 / 26 / 9 - senal + histograma</span></div>
      <div className="chart-attribution">
        Charting by <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView Lightweight Charts</a>
      </div>
    </div>
  );
}
