import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity, ArrowDownRight, ArrowUpRight, BrainCircuit, Cable, ChartCandlestick,
  ChevronRight, CircleAlert, Clock3, Database, Gauge, LayoutDashboard, Play,
  RefreshCw, Server, Settings2, ShieldCheck, SquareTerminal, TrendingUp, Boxes,
} from "lucide-react";
import { api, formatBytes, formatDate, type Asset, type Candle, type CalibrationResponse, type Inventory, type Job, type PredictionResponse, type Source, type OnlineEvaluationResponse } from "./api";
import { MarketChart } from "./MarketChart";
import { ErrorBoundary } from "./ErrorBoundary";
import { calculateIndicators } from "./indicators";

const navigation = [
  ["overview", "Resumen", LayoutDashboard], ["sources", "Fuentes", Cable],
  ["market", "Mercado", ChartCandlestick], ["datasets", "Datasets", Database],
  ["models", "Modelos IA", BrainCircuit], ["training", "Entrenamiento", Boxes],
  ["evaluation", "Evaluación", ShieldCheck], ["online-evaluation", "Evaluación online", Activity], ["calibration", "Online calibration", Gauge], ["predictions", "Predicciones", TrendingUp],
  ["system", "Sistema y logs", SquareTerminal], ["settings", "Configuración", Settings2],
] as const;
const timeframes = ["5m", "15m", "1h", "4h", "1d"];

export default function App() {
  const [page, setPage] = useState("overview");
  const [timeframe, setTimeframe] = useState("5m");
  const [exchange, setExchange] = useState("binance");
  const [overlays, setOverlays] = useState({ ema20: true, ema50: true, bollinger: false });
  const [streamStatus, setStreamStatus] = useState<"connecting" | "live" | "offline">("connecting");
  const queryClient = useQueryClient();
  const health = useQuery({ queryKey: ["health"], queryFn: () => api<{ status: string }>("/health"), refetchInterval: 15_000 });
  const sources = useQuery({ queryKey: ["sources"], queryFn: () => api<Source[]>("/v1/system/ingestion"), refetchInterval: 15_000 });
  const candles = useQuery({
    queryKey: ["candles", timeframe, exchange],
    queryFn: () => api<Candle[]>("/v1/market/candles?timeframe=" + timeframe + "&market_type=spot&limit=500" + (exchange ? "&exchange=" + encodeURIComponent(exchange) : "")),
    refetchInterval: 15_000, staleTime: 10_000,
  });
  useEffect(() => {
    if (page !== "overview" && page !== "market") return;
    setStreamStatus("connecting");
    const params = new URLSearchParams({
      timeframe, exchange, market_type: "spot", symbol: "BTC/USDT",
    });
    const source = new EventSource("/api/v1/market/stream?" + params.toString());
    source.addEventListener("candle", (event) => {
      const candle = JSON.parse((event as MessageEvent<string>).data) as Candle;
      queryClient.setQueryData<Candle[]>(["candles", timeframe, exchange], (current = []) => {
        const last = current.at(-1);
        if (!last || candle.open_time > last.open_time) return [...current, candle].slice(-500);
        if (candle.open_time === last.open_time) return [...current.slice(0, -1), candle];
        return current;
      });
      setStreamStatus("live");
    });
    source.onerror = () => setStreamStatus("offline");
    source.onopen = () => setStreamStatus("connecting");
    return () => source.close();
  }, [page, timeframe, exchange, queryClient]);
  const jobs = useQuery({ queryKey: ["jobs"], queryFn: () => api<Job[]>("/v1/system/jobs"), refetchInterval: 5_000 });
  const inventory = useQuery({ queryKey: ["inventory"], queryFn: () => api<Inventory>("/v1/system/inventory"), refetchInterval: 30_000 });
  const predictions = useQuery({ queryKey: ["predictions"], queryFn: () => api<PredictionResponse>("/v1/predictions"), enabled: page === "predictions", refetchInterval: 30_000, retry: false });
  const calibration = useQuery({ queryKey: ["calibration"], queryFn: () => api<CalibrationResponse>("/v1/calibration"), enabled: page === "calibration", refetchInterval: 30_000, retry: false });
  const onlineEvaluation = useQuery({ queryKey: ["online-evaluation"], queryFn: () => api<OnlineEvaluationResponse>("/v1/evaluation/online"), enabled: page === "online-evaluation", refetchInterval: 30_000, retry: false });
  const runJob = useMutation({
    mutationFn: (payload: Record<string, string>) => api<Job>("/v1/system/jobs", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    }),
    onSuccess: async () => Promise.all([
      queryClient.invalidateQueries({ queryKey: ["jobs"] }),
      queryClient.invalidateQueries({ queryKey: ["inventory"] }),
    ]),
  });
  const sourceRows = sources.data ?? [];
  const healthySources = sourceRows.filter((source) => !source.last_error && source.consecutive_errors === 0).length;
  const activeJobs = (jobs.data ?? []).filter((job) => job.status === "running").length;
  const title = navigation.find(([id]) => id === page)?.[1] ?? "Resumen";
  const latestPrice = candles.data?.at(-1)?.close;
  const indicators = useMemo(() => calculateIndicators(candles.data ?? []), [candles.data]);
  const priceChange = useMemo(() => {
    const rows = candles.data ?? [];
    if (rows.length < 2) return null;
    return ((rows.at(-1)!.close / rows[0].close) - 1) * 100;
  }, [candles.data]);
  const isBusy = runJob.isPending;
  const execute = (task: string, extra: Record<string, string> = {}) => runJob.mutate({ task, ...extra });

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Activity size={21}/></div><div><strong>QUANT<span>LAB</span></strong><small>BTCUSDT PREDICTOR</small></div></div>
      <div className="environment"><span className={health.isSuccess ? "status-dot" : "status-dot offline"}/><div><b>Local environment</b><small>{health.isSuccess ? "API conectada" : "Verificando API..."}</small></div><span className="env-tag">CPU</span></div>
      <div className="nav-label">WORKSPACE</div>
      <nav>{navigation.map(([id, label, Icon]) => <button key={id} className={page === id ? "nav-item active" : "nav-item"} onClick={() => setPage(id)}><Icon size={17}/><span>{label}</span><ChevronRight size={14}/></button>)}</nav>
      <div className="sidebar-bottom"><div className="sidebar-bottom-icon"><Server size={16}/></div><div><b>Predict Engine</b><small>Experimental · v0.2</small></div><span className="status-dot"/></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><div className="breadcrumbs">Workspace <ChevronRight size={13}/> <b>{title}</b></div><div className="top-actions"><span className={"live-indicator " + (streamStatus === "live" ? "stream-live" : streamStatus === "offline" ? "stream-offline" : "")}><i/> {streamStatus === "live" ? "LIVE STREAM" : streamStatus === "offline" ? "RECONNECTING" : "CONNECTING"}</span><button className="icon-button" aria-label="Actualizar datos" onClick={() => void queryClient.invalidateQueries()}><RefreshCw size={16}/></button><div className="avatar">Q</div></div></header>
      <div className="page-content">
        <div className="page-heading"><div><div className="eyebrow">QUANTITATIVE RESEARCH ENVIRONMENT</div><h1>{title}</h1><p>Centro de operaciones y experimentación del predictor.</p></div><div className="date-chip"><Clock3 size={14}/>{new Date().toLocaleDateString("es-AR", { day: "2-digit", month: "short", year: "numeric" })}</div></div>
        {health.isError && <div className="error-banner"><CircleAlert size={17}/><span>No se pudo conectar con la API. {String(health.error)}</span></div>}
        {runJob.isError && <div className="error-banner"><CircleAlert size={17}/><span>{String(runJob.error)}</span></div>}
        {page === "overview" && <>
          <div className="metric-grid">
            <Metric label="BTC / USDT" value={latestPrice ? latestPrice.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "—"} detail={priceChange === null ? "Esperando mercado" : (priceChange >= 0 ? "+" : "") + priceChange.toFixed(2) + "% · período visible"} positive={priceChange === null ? undefined : priceChange >= 0} icon={<TrendingUp size={17}/>}/>
            <Metric label="FUENTES ACTIVAS" value={sourceRows.length ? healthySources + "/" + sourceRows.length : "—"} detail="Exchanges / mercados" icon={<Cable size={17}/>}/>
            <Metric label="VELAS CARGADAS" value={String(candles.data?.length ?? 0)} detail={"BTC/USDT · " + timeframe} icon={<ChartCandlestick size={17}/>}/>
            <Metric label="PROCESOS ACTIVOS" value={String(activeJobs)} detail="Jobs en ejecución" icon={<Gauge size={17}/>}/>
          </div>
          <div className="dashboard-grid">
            <section className="surface chart-surface"><div className="surface-heading"><div><h2>Market overview</h2><p>BTC/USDT · Binance Spot · OHLCV</p></div><div className="toolbar"><Timeframe value={timeframe} onChange={setTimeframe}/><span className="chart-legend"><i/> BTCUSDT</span></div></div><ErrorBoundary fallbackTitle="El gráfico de mercado encontró un error"><MarketChart data={candles.data ?? []} height={340}/></ErrorBoundary></section>
            <section className="surface quick-panel"><div className="surface-heading"><div><h2>Quick actions</h2><p>Pipeline operations</p></div><span className="surface-icon"><Play size={15}/></span></div>
              <QuickAction title="Build dataset" detail="Features y etiquetas" disabled={isBusy} onClick={() => execute("build_dataset")}/>
              <QuickAction title="Train model" detail="LightGBM · 1h · CPU" disabled={isBusy} onClick={() => execute("train", { horizon: "1h" })}/>
              <QuickAction title="Walk-forward" detail="Evaluación temporal" disabled={isBusy} onClick={() => execute("walk_forward", { horizon: "1h" })}/>
              <QuickAction title="Class diagnostics" detail="Balance y calibración" disabled={isBusy} onClick={() => execute("label_balance", { horizon: "1h" })}/>
              {isBusy && <div className="inline-status">Enviando tarea al motor...</div>}
            </section>
          </div>
          <div className="section-heading"><div><h2>Data sources</h2><p>Estado de conectividad e ingesta</p></div><button onClick={() => setPage("sources")}>Ver todas <ChevronRight size={14}/></button></div>
          <SourceTable data={sourceRows.slice(0, 6)}/>
          <div className="section-heading"><div><h2>Recent activity</h2><p>Últimos procesos ejecutados</p></div><button onClick={() => setPage("system")}>Ver actividad <ChevronRight size={14}/></button></div>
          <JobTable data={jobs.data ?? []}/>
        </>}
        {page === "market" && <section className="surface market-page"><div className="surface-heading"><div><h2>Market workbench</h2><p>BTC/USDT · velas OHLCV e indicadores técnicos calculados localmente</p></div><div className="toolbar"><select aria-label="Exchange" value={exchange} onChange={(event) => setExchange(event.target.value)}>{[...new Set(sourceRows.map((source) => source.exchange))].map((item) => <option key={item} value={item}>{item}</option>)}</select><Timeframe value={timeframe} onChange={setTimeframe}/></div></div><div className="indicator-toolbar" aria-label="Indicadores"><span>OVERLAYS</span><button aria-pressed={overlays.ema20} className={overlays.ema20 ? "indicator-active" : ""} onClick={() => setOverlays((v) => ({ ...v, ema20: !v.ema20 }))}>EMA 20</button><button aria-pressed={overlays.ema50} className={overlays.ema50 ? "indicator-active" : ""} onClick={() => setOverlays((v) => ({ ...v, ema50: !v.ema50 }))}>EMA 50</button><button aria-pressed={overlays.bollinger} className={overlays.bollinger ? "indicator-active" : ""} onClick={() => setOverlays((v) => ({ ...v, bollinger: !v.bollinger }))}>Bollinger Bands</button></div><ErrorBoundary fallbackTitle="El gráfico de mercado encontró un error"><MarketChart data={candles.data ?? []} height={520} overlays={overlays}/></ErrorBoundary><div className="indicator-grid"><IndicatorValue label="RSI (14)" value={indicators.rsi14 === null ? "N/D" : indicators.rsi14.toFixed(2)} detail="Momentum · 0–100"/><IndicatorValue label="ATR (14)" value={indicators.atr14 === null ? "N/D" : indicators.atr14.toFixed(2)} detail="Rango verdadero medio"/><IndicatorValue label="EMA (20)" value={indicators.ema20.at(-1)?.value.toFixed(2) ?? "N/D"} detail="Media exponencial"/><IndicatorValue label="EMA (50)" value={indicators.ema50.at(-1)?.value.toFixed(2) ?? "N/D"} detail="Media exponencial"/></div><div className="chart-footnote">Indicadores derivados de las velas visibles; requieren historial suficiente. Actualización cada 15 segundos. No son señales de trading.</div></section>}
        {page === "sources" && <><div className="metric-grid compact"><Metric label="SOURCES" value={String(sourceRows.length)} detail="Configuraciones registradas" icon={<Cable size={17}/>}/><Metric label="HEALTHY" value={String(healthySources)} detail="Sin errores recientes" icon={<Activity size={17}/>}/><Metric label="ERRORS" value={String(sourceRows.filter((item) => item.last_error).length)} detail="Requieren atención" icon={<CircleAlert size={17}/>}/><Metric label="POLLING" value="15s" detail="Frecuencia de refresco" icon={<RefreshCw size={17}/>}/></div><SourceTable data={sourceRows}/></>}
        {page === "datasets" && <AssetSection title="Processed datasets" description="Parquet y metadatos disponibles" data={inventory.data?.datasets ?? []}/>}
        {page === "models" && <AssetSection title="Model artifacts" description="Modelos y serializaciones locales" data={inventory.data?.models ?? []}/>}
        {page === "evaluation" && <AssetSection title="Evaluation reports" description="Resultados y diagnósticos experimentales" data={inventory.data?.evaluations ?? []}/>}
        {page === "system" && <><div className="metric-grid compact"><Metric label="ACTIVE JOBS" value={String(activeJobs)} detail="Procesos en ejecución" icon={<Gauge size={17}/>}/><Metric label="TOTAL JOBS" value={String(jobs.data?.length ?? 0)} detail="Historial disponible" icon={<SquareTerminal size={17}/>}/><Metric label="API STATUS" value={health.isSuccess ? "Online" : "Offline"} detail="FastAPI local" icon={<Server size={17}/>}/><Metric label="REFRESH" value="5s" detail="Estado de procesos" icon={<RefreshCw size={17}/>}/></div><JobTable data={jobs.data ?? []}/><AssetSection title="Application logs" description="Logs persistidos de los jobs" data={inventory.data?.logs ?? []}/></>}
        {page === "training" && <section className="surface operation-panel"><BrainCircuit size={30}/><h2>Training workspace</h2><p>Ejecuta experimentos desde el panel. Cada tarea queda registrada y sus resultados se guardan en el inventario.</p><div className="operation-actions"><button disabled={isBusy} onClick={() => execute("build_dataset")}>Build dataset</button><button disabled={isBusy} onClick={() => execute("train", { horizon: "1h" })}>Train 1h</button><button disabled={isBusy} onClick={() => execute("train", { horizon: "24h" })}>Train 24h</button></div></section>}
        {page === "online-evaluation" && <OnlineEvaluationPanel data={onlineEvaluation.data} loading={onlineEvaluation.isLoading} error={onlineEvaluation.error ? String(onlineEvaluation.error) : null} onRefresh={() => void onlineEvaluation.refetch()}/>}
        {page === "calibration" && <CalibrationPanel data={calibration.data} loading={calibration.isLoading} error={calibration.error ? String(calibration.error) : null} onRefresh={() => void calibration.refetch()}/>}
        {page === "predictions" && <PredictionPanel data={predictions.data} loading={predictions.isLoading} error={predictions.error ? String(predictions.error) : null} onRefresh={() => void predictions.refetch()}/>}
        {page === "settings" && <section className="surface empty-state"><Settings2 size={30}/><h2>System configuration</h2><p>La configuración de exchanges, mercados y parámetros se conectará al backend con validación y persistencia.</p></section>}
        <footer>QUANTLAB · EXPERIMENTAL RESEARCH SOFTWARE · NO ES UNA SEÑAL DE INVERSIÓN</footer>
      </div>
    </main>
  </div>;
}
function OnlineEvaluationPanel({ data, loading, error, onRefresh }: { data?: OnlineEvaluationResponse; loading: boolean; error: string | null; onRefresh: () => void }) {
  const pct = (value?: number) => value === undefined ? "N/D" : (value * 100).toFixed(1) + "%";
  const score = (value?: number) => value === undefined ? "N/D" : value.toFixed(4);
  return <div className="prediction-workspace">
    <div className="prediction-alert"><ShieldCheck size={17}/><div><strong>Evaluación cronológica independiente</strong><p>Últimos resultados maduros, separación temporal 70/30 y baselines estimados únicamente con el segmento de entrenamiento.</p></div></div>
    <div className="prediction-toolbar"><div><span className="eyebrow">MODEL QUALITY LAB</span><p>ECE classwise, Brier multiclass, Log-loss y confiabilidad por clase.</p></div><button onClick={onRefresh} disabled={loading}><RefreshCw size={14}/> Actualizar evaluación</button></div>
    {loading && <div className="surface empty-state"><Activity size={25}/><h2>Calculando métricas</h2></div>}
    {error && <div className="error-banner"><CircleAlert size={17}/><span>{error}</span></div>}
    {data && <><div className="metric-grid compact"><Metric label="VENTANA" value={String(data.window)} detail="Máximo de snapshots" icon={<Database size={17}/>}/><Metric label="MÍNIMO" value={String(data.minimum_samples)} detail="Para evaluación temporal" icon={<ShieldCheck size={17}/>}/><Metric label="SPLIT" value="70 / 30" detail="Cronológico, sin shuffle" icon={<Clock3 size={17}/>}/><Metric label="MÉTRICAS" value="4" detail="Accuracy · Brier · Log-loss · ECE" icon={<Gauge size={17}/>}/></div>
    <div className="prediction-grid">{Object.entries(data.horizons).map(([horizon, item]) => <section className="surface prediction-card" key={horizon}>
      <div className="prediction-card-head"><div><span>HORIZONTE</span><h2>{horizon}</h2></div><span className={"pill " + (item.status === "evaluated" ? "success" : "neutral")}>{item.status === "evaluated" ? "Evaluado" : "Recolectando"}</span></div>
      {item.model ? <>
        <div className="prediction-summary"><span>Holdout cronológico</span><strong>{item.validation_samples}</strong><small>{item.train_samples} train / {item.validation_samples} test · {item.total_samples} total</small></div>
        <div className="prediction-metrics"><div><span>Accuracy</span><b>{pct(item.model.accuracy)}</b></div><div><span>Log-loss</span><b>{score(item.model.log_loss)}</b></div><div><span>Brier</span><b>{score(item.model.brier)}</b></div><div><span>ECE</span><b>{score(item.model.ece)}</b></div><div><span>Confianza media</span><b>{pct(item.model.mean_confidence)}</b></div></div>
        <h3 className="eyebrow">BASELINES · MISMO HOLDOUT</h3>
        <div className="prediction-metrics">{Object.entries(item.baselines ?? {}).map(([name, baseline]) => <div key={name}><span>{name === "uniform" ? "Uniforme" : "Prior de train"} · Log-loss</span><b>{score(baseline.log_loss)}</b></div>)}</div>
        <h3 className="eyebrow">PREQUENTIAL · BASELINE SIN LOOK-AHEAD</h3>
        {item.prequential?.status === "evaluated" && item.prequential.model ? <>
          <div className="prediction-summary"><span>Pronósticos puntuados</span><strong>{item.prequential.scored_samples}</strong><small>{item.prequential.available_samples} maduros · mínimo {item.prequential.minimum_history} resultados ya resueltos en cada origen</small></div>
          <div className="prediction-metrics">
            <div><span>Modelo · Log-loss</span><b>{score(item.prequential.model.log_loss)}</b></div>
            <div><span>Prior causal · Log-loss</span><b>{score(item.prequential.baselines?.maturity_aware_expanding_prior?.log_loss)}</b></div>
            <div><span>Modelo · Brier</span><b>{score(item.prequential.model.brier)}</b></div>
            <div><span>Prior causal · Brier</span><b>{score(item.prequential.baselines?.maturity_aware_expanding_prior?.brier)}</b></div>
          </div>
        </> : <div className="abstention-note">Evaluación prequential pendiente: {item.prequential?.available_samples ?? item.samples ?? 0} resultados disponibles. Se requieren al menos {item.prequential?.minimum_history ?? 30} resultados anteriores ya maduros en el origen de cada pronóstico.</div>}
        <h3 className="eyebrow">RELIABILITY · PROBABILIDAD VS FRECUENCIA OBSERVADA</h3>
        <div className="reliability-list">{item.model.reliability.map((bin) => <div className="reliability-row" key={bin.class_name + bin.bin}><span>{bin.class_name} · {Math.round(bin.mean_probability * 100)}%</span><div className="probability-track"><i style={{ width: pct(bin.observed_frequency) }}/></div><b>{pct(bin.observed_frequency)}</b><small>n={bin.count}</small></div>)}</div>
        <h3 className="eyebrow">MÉTRICAS POR RÉGIMEN · HOLDOUT</h3>
        <div className="prediction-metrics">{Object.entries(item.regimes ?? {}).map(([regime, metrics]) => <div key={regime}><span>{regime}</span><b>{"status" in metrics ? "N/D · " + metrics.samples : "ECE " + score(metrics.ece) + " · n=" + metrics.samples}</b></div>)}</div>
      </> : <div className="abstention-note">Muestras maduras: {item.samples ?? 0}. Se necesitan al menos {item.minimum_samples ?? 30} para calcular evaluación.</div>}
    </section>)}</div><p className="prediction-footnote">{data.disclaimer} ECE classwise se calcula one-vs-rest en diez bins; los bins son descriptivos y no representan intervalos de confianza.</p></>}
  </div>;
}

function CalibrationPanel({ data, loading, error, onRefresh }: { data?: CalibrationResponse; loading: boolean; error: string | null; onRefresh: () => void }) {
  const label = (status: string) => status === "active" ? "Activa" : status === "rejected" ? "Rechazada" : "Recolectando";
  return <div className="prediction-workspace">
    <div className="prediction-alert"><ShieldCheck size={17}/><div><strong>Calibraci��n online independiente</strong><p>Temperature scaling sobre pron��sticos hist��ricos maduros. No reentrena LightGBM; solo ajusta probabilidades si mejora en un bloque temporal posterior.</p></div></div>
    <div className="prediction-toolbar"><div><span className="eyebrow">OUTCOME TRACKING</span><p>Se requieren 100 resultados maduros por horizonte.</p></div><button onClick={onRefresh} disabled={loading}><RefreshCw size={14}/> Resolver / actualizar</button></div>
    {loading && <div className="surface empty-state"><Activity size={25}/><h2>Evaluando resultados maduros</h2></div>}
    {error && <div className="error-banner"><CircleAlert size={17}/><span>{error}</span></div>}
    {data && <><div className="metric-grid compact"><Metric label="M��TODO" value="Temperature" detail="Escalado de logits" icon={<Gauge size={17}/>}/><Metric label="M��NIMO" value={String(data.minimum_samples)} detail="Outcomes por horizonte" icon={<Database size={17}/>}/><Metric label="VENTANA" value={String(data.rolling_window)} detail="M��ximo de observaciones" icon={<Clock3 size={17}/>}/><Metric label="VALIDACI��N" value="70 / 30" detail="Split cronol��gico" icon={<ShieldCheck size={17}/>}/></div>
    <div className="prediction-grid">{Object.entries(data.horizons).map(([horizon, item]) => <section className="surface prediction-card" key={horizon}>
      <div className="prediction-card-head"><div><span>HORIZONTE</span><h2>{horizon}</h2></div><span className={"pill " + (item.status === "active" ? "success" : item.status === "rejected" ? "danger" : "neutral")}>{label(item.status)}</span></div>
      <div className="prediction-summary"><span>Pron��sticos maduros</span><strong>{item.matured_samples}</strong><small>{item.train_samples ?? 0} train / {item.validation_samples ?? 0} validation</small></div>
      <div className="prediction-metrics"><div><span>Temperatura</span><b>{item.temperature?.toFixed(3) ?? "1.000"}</b></div><div><span>Log-loss raw</span><b>{item.raw_log_loss?.toFixed(4) ?? "N/D"}</b></div><div><span>Log-loss calibrado</span><b>{item.calibrated_log_loss?.toFixed(4) ?? "N/D"}</b></div><div><span>Brier raw</span><b>{item.raw_brier?.toFixed(4) ?? "N/D"}</b></div><div><span>Brier calibrado</span><b>{item.calibrated_brier?.toFixed(4) ?? "N/D"}</b></div></div>
      <div className="prediction-metrics"><div><span>Régimen dominante</span><b>{Object.entries(item.regime_counts ?? {}).sort((a, b) => b[1] - a[1])[0]?.[0] ?? "N/D"}</b></div><div><span>Regímenes observados</span><b>{Object.keys(item.regime_counts ?? {}).length}</b></div><div><span>Drift</span><b className={item.drift?.status === "drift_detected" ? "negative" : ""}>{item.drift?.status === "drift_detected" ? "Detectado" : item.drift?.status === "stable" ? "Estable" : "Sin datos"}</b></div><div><span>Log-loss reciente</span><b>{item.drift?.recent_log_loss?.toFixed(4) ?? "N/D"}</b></div><div><span>Log-loss baseline</span><b>{item.drift?.baseline_log_loss?.toFixed(4) ?? "N/D"}</b></div></div>
      <div className="abstention-note">{item.reason ?? "Esperando suficiente historial de resultados."} · Régimen calculado causalmente en el origen del pronóstico.</div>
    </section>)}</div><p className="prediction-footnote">Drift se marca solo si log-loss y Brier recientes empeoran más de 20% frente al bloque previo (mínimo 30 por bloque). No implica reentrenamiento automático. {data.disclaimer}</p></>}
  </div>;
}

function PredictionPanel({ data, loading, error, onRefresh }: { data?: PredictionResponse; loading: boolean; error: string | null; onRefresh: () => void }) {
  const labels = { bearish: "Bajista", neutral: "Neutral", bullish: "Alcista" } as const;
  const percent = (value: number | null | undefined) => value == null ? "N/D" : (value * 100).toFixed(1) + "%";
  return <div className="prediction-workspace">
    <div className="prediction-alert"><CircleAlert size={17}/><div><strong>Predicción experimental · no es una señal validada</strong><p>Las probabilidades usan calibración online solo cuando supera la validación temporal; de lo contrario se mantienen las salidas originales de LightGBM. No se emite una decisión de compra/venta ni se aplica un umbral de abstención sin validar.</p></div></div>
    <div className="prediction-toolbar"><div><span className="eyebrow">BINANCE SPOT · BTC/USDT · INPUT 5M</span><p>{data ? "Última vela cerrada: " + formatDate(data.as_of) + " · " + data.candle_count + " velas" : "Esperando inferencia del modelo"}</p></div><button onClick={onRefresh} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
    {loading && <div className="surface empty-state"><Activity size={25}/><h2>Calculando probabilidades</h2><p>Cargando modelos y construyendo features sobre velas cerradas.</p></div>}
    {error && <div className="error-banner"><CircleAlert size={17}/><span>No hay predicción disponible: {error}. Verifica que los artefactos LightGBM estén montados y que haya al menos 60 velas cerradas.</span></div>}
    {data && <><div className="prediction-grid">{data.predictions.map((item) => <section className="surface prediction-card" key={item.horizon}>
      <div className="prediction-card-head"><div><span>HORIZONTE</span><h2>{item.horizon}</h2></div><span className="pill neutral">Experimental</span></div>
      <div className="probability-list">{(["bearish", "neutral", "bullish"] as const).map((key) => <div className="probability-row" key={key}><div><span>{labels[key]}</span><b>{percent(item.probabilities[key])}</b></div><div className="probability-track"><i className={"probability-fill " + key} style={{ width: percent(item.probabilities[key]) }}/></div></div>)}</div>
      <div className="prediction-summary"><span>Clase más probable</span><strong>{labels[item.top_class]}</strong><small>Probabilidad máxima del modelo: {percent(item.top_probability)} · no equivale a confianza calibrada</small></div>
      <div className="prediction-metrics"><div><span>Accuracy modelo (test)</span><b>{percent(item.test_metrics.accuracy)}</b></div><div><span>Accuracy baseline (test)</span><b>{percent(item.test_metrics.majority_accuracy)}</b></div><div><span>Balanced accuracy</span><b>{percent(item.test_metrics.balanced_accuracy)}</b></div><div><span>Macro F1</span><b>{percent(item.test_metrics.macro_f1)}</b></div><div><span>Brier score</span><b>{item.test_metrics.multiclass_brier?.toFixed(3) ?? "N/D"}</b></div><div><span>Calibración</span><b className={item.calibration_status === "active" ? "positive" : "warning-text"}>{item.calibration_status === "active" ? "Activa" : "En evaluación"}</b></div></div>
      <div className="abstention-note">{(item.test_metrics.accuracy ?? 0) < (item.test_metrics.majority_accuracy ?? 0) ? "Accuracy inferior al baseline mayoritario en test. " : ""}Decisión: abstención activa. Umbral selectivo aún no validado.</div>
    </section>)}</div><p className="prediction-footnote">Modelo: LightGBM multiclass · Entrenado: {formatDate(data.predictions[0]?.model_created_at)} · Brier score de test disponible en artefactos; no se interpreta como calibración validada. {data.disclaimer}</p></>}
  </div>;
}
function IndicatorValue({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <div className="indicator-value"><span>{label}</span><strong>{value}</strong><small>{detail}</small></div>;
}
function Metric({ label, value, detail, icon, positive }: { label: string; value: string; detail: string; icon: React.ReactNode; positive?: boolean }) {
  return <div className="metric-card"><div className="metric-top"><span>{label}</span><i>{icon}</i></div><strong>{value}</strong><small className={positive === undefined ? "" : positive ? "positive" : "negative"}>{positive === undefined ? null : positive ? <ArrowUpRight size={13}/> : <ArrowDownRight size={13}/>} {detail}</small></div>;
}
function Timeframe({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return <div className="timeframe-control" aria-label="Timeframe">{timeframes.map((item) => <button key={item} className={item === value ? "selected" : ""} onClick={() => onChange(item)}>{item}</button>)}</div>;
}
function QuickAction({ title, detail, onClick, disabled }: { title: string; detail: string; onClick: () => void; disabled: boolean }) {
  return <button className="quick-action" disabled={disabled} onClick={onClick}><span><b>{title}</b><small>{detail}</small></span><Play size={15}/></button>;
}
function SourceTable({ data }: { data: Source[] }) {
  return <div className="surface table-wrap"><table><thead><tr><th>EXCHANGE</th><th>MARKET</th><th>SYMBOL</th><th>TIMEFRAME</th><th>LAST CANDLE</th><th>STATUS</th></tr></thead><tbody>{data.map((item, index) => <tr key={item.exchange + "-" + item.market_type + "-" + item.timeframe + "-" + index}><td className="strong-cell">{item.exchange}</td><td>{item.market_type}</td><td>{item.symbol}</td><td>{item.timeframe}</td><td>{formatDate(item.last_candle_at)}</td><td><span className={item.last_error ? "pill danger" : "pill success"}>{item.last_error ? "Error" : "Healthy"}</span></td></tr>)}{!data.length && <tr><td colSpan={6} className="empty-cell">No hay fuentes registradas.</td></tr>}</tbody></table></div>;
}
function JobTable({ data }: { data: Job[] }) {
  return <div className="surface table-wrap"><table><thead><tr><th>TASK</th><th>STATUS</th><th>STARTED</th><th>EXIT CODE</th></tr></thead><tbody>{data.map((job) => <tr key={job.id}><td className="strong-cell">{job.task}</td><td><span className={job.status === "completed" ? "pill success" : job.status === "failed" ? "pill danger" : "pill neutral"}>{job.status}</span></td><td>{formatDate(job.started_at)}</td><td>{job.exit_code ?? "—"}</td></tr>)}{!data.length && <tr><td colSpan={4} className="empty-cell">Todavía no hay procesos.</td></tr>}</tbody></table></div>;
}
function AssetSection({ title, description, data }: { title: string; description: string; data: Asset[] }) {
  return <section className="surface asset-section"><div className="surface-heading"><div><h2>{title}</h2><p>{description}</p></div><span className="asset-count">{data.length} files</span></div><div className="table-wrap"><table><thead><tr><th>FILE NAME</th><th>FORMAT</th><th>SIZE</th><th>LAST MODIFIED</th></tr></thead><tbody>{data.map((asset) => <tr key={asset.name}><td className="strong-cell">{asset.name}</td><td>{asset.type.toUpperCase()}</td><td>{formatBytes(asset.size_bytes)}</td><td>{formatDate(asset.modified_at)}</td></tr>)}{!data.length && <tr><td colSpan={4} className="empty-cell">No hay archivos disponibles.</td></tr>}</tbody></table></div></section>;
}
