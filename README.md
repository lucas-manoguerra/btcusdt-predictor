# BTCUSDT Predictor

Sistema de predicciÃ³n de direcciÃ³n de BTCUSDT con arquitectura hÃ­brida: modelos cuantitativos + simulaciÃ³n multiagente inspirada en MiroFish.

## Alcance
- Horizontes objetivo: 5m, 15m, 1h, 4h y 24h.
- Objetivo: clasificaciÃ³n alcista / neutral / bajista.
- Exchanges configurados: Binance, BingX, Bitunix, Bybit, OKX y LBank.
- Mercados: spot y swap cuando el exchange y el sÃ­mbolo estÃ©n disponibles.
- Despliegue: Docker Compose.

## Arquitectura
1. **Ingestion**: CCXT mÃ¡s adaptador REST propio de Bitunix, velas cerradas, reintentos y estado por fuente.
2. **Storage**: PostgreSQL/TimescaleDB para series temporales y Redis para cachÃ©/colas.
3. **Features**: indicadores tÃ©cnicos y variables de microestructura.
4. **Models**: modelos cuantitativos y evaluaciÃ³n walk-forward.
5. **Simulation**: subsistema multiagente desacoplado; MiroFish no sustituye al modelo cuantitativo.
6. **Ensemble/API**: combinaciÃ³n calibrada y trazabilidad de seÃ±ales.

## Requisitos
- Python 3.12 (compatible con 3.11).
- uv.
- Docker Desktop para ejecutar los servicios.

## Desarrollo local
```powershell
Copy-Item .env.example .env
uv sync --extra dev
uv run uvicorn app.main:app --reload
```

## Inicio rapido (Windows + Kiri / Docker)
Desde la raíz del repositorio, un solo comando levanta y construye todos los servicios:

```powershell
.\scripts\start.ps1
```

El script comprueba Docker Compose, crea `.env` desde `.env.example` si todavía no existe, ejecuta `docker compose up -d --build` y espera a que la API y el dashboard respondan. Al finalizar muestra los servicios y sus URLs.

Opciones: `-NoBuild` reutiliza las imágenes existentes; `-NoWait` no espera los health checks. Para apagar todo: `docker compose down` (los datos persistentes de PostgreSQL/Redis se conservan). Para ver logs: `docker compose logs -f`.

También se puede ejecutar directamente `docker compose up --build -d` si se prefiere no usar el script.

API: http://localhost:8000  
OpenAPI: http://localhost:8000/docs  
Health: http://localhost:8000/health

## Endpoints
- `GET /v1/predictions`: probabilidades experimentales de los cinco horizontes con LightGBM (Binance Spot BTC/USDT, input 5m), métricas de test y estado de calibración/abstención.
- `GET /health`: estado de la API y conectividad con PostgreSQL.
- GET /v1/market/candles: consulta velas OHLCV por símbolo, timeframe, exchange y mercado.
- GET /v1/market/stream: Server-Sent Events para actualizaciones intravela OHLCV.
- GET /v1/calibration: resultados maduros, estado del calibrador rolling y métricas temporales.
- `GET /v1/system/ingestion`: Ãºltimo estado, errores y timestamp de ingesta por fuente.

Ejemplo:
```
GET /v1/market/candles?symbol=BTC%2FUSDT&timeframe=5m&market_type=spot&limit=100
```

## ConfiguraciÃ³n de ingesta
Variables principales en `.env`:
- `EXCHANGES`: IDs CCXT separados por coma.
- `SYMBOL`: sÃ­mbolo unificado, por defecto BTC/USDT.
- `MARKET_TYPES`: spot,swap.
- `TIMEFRAMES`: 5m,15m,1h,4h.
- `COLLECTOR_INTERVAL_SECONDS`: pausa entre ciclos.
- `COLLECTOR_BATCH_LIMIT`: mÃ¡ximo de velas por consulta.
- `COLLECTOR_MAX_RETRIES`: reintentos por consulta.
- `COLLECTOR_INITIAL_LOOKBACK_DAYS`: profundidad histÃ³rica inicial.
- `COLLECTOR_MAX_PAGES_PER_CYCLE`: pÃ¡ginas procesadas por timeframe en cada ciclo.

### Backfill historico puntual

El colector continuo mantiene las velas recientes; para ampliar el historico de un mercado
que ya tiene datos se ofrece un backfill paginado e idempotente. Ejemplo para cargar 180 dias
de Binance spot BTC/USDT en velas de 5 minutos desde Windows (con PostgreSQL levantado):

```powershell
$env:DATABASE_URL="postgresql+asyncpg://predictor:predictor@localhost:5432/predictor"
uv run python -m app.ingestion.backfill --exchange binance --market-type spot --timeframe 5m --lookback-days 180 --batch-limit 1000
```

El limite maximo por pagina es 1000 velas. El proceso avanza desde la fecha inicial hasta
el presente y usa upsert, por lo que puede repetirse sin duplicar registros. Para construir
el Parquet actualizado, ejecutar despues app.datasets.build. La profundidad disponible
depende del exchange y del mercado; no todas las combinaciones soportan el mismo historico.

### Bitunix
El adaptador de futuros usa la API pÃºblica oficial de Bitunix, no requiere claves para consultar velas y pagina el histÃ³rico hacia atrÃ¡s mediante `endTime`. La documentaciÃ³n de futuros expone `baseVol`, que se utiliza como volumen base. El adaptador spot queda pendiente de una fuente de volumen verificable; el colector registra esa limitaciÃ³n en `/v1/system/ingestion` en lugar de inventar volumen.

- [DocumentaciÃ³n oficial de Bitunix Futures Kline](https://www.bitunix.com/api-docs/futures/market/get_kline)
- [DocumentaciÃ³n oficial de Bitunix Spot Kline](https://www.bitunix.com/api-docs/spots/en_us/public/)

La disponibilidad de sÃ­mbolos, mercados y mÃ©todos depende de cada exchange y de la versiÃ³n de CCXT. Ejecuta `uv run python -m scripts.check_exchange_markets` para comprobar conectividad y disponibilidad.

## Calidad de datos y modelado
- El colector actualiza por upsert la vela en formación para visualizar OHLCV intravela; el backfill histórico sigue usando velas cerradas. El endpoint predictivo filtra explícitamente velas cerradas para evitar fuga de información.
- Clave Ãºnica por exchange, mercado, sÃ­mbolo, timeframe y apertura.
- Los conflictos se resuelven con upsert.
- Se conservan hora de cierre de fuente y hora de recepciÃ³n.
- Los errores de cada fuente quedan visibles en el endpoint de estado.
- El histÃ³rico inicial se completa progresivamente en pÃ¡ginas; no se asume que una sola llamada entrega 30 dÃ­as.
- No entrenar con velas abiertas ni hacer splits aleatorios en series temporales.
- Validar con walk-forward y medir fees, spread y slippage antes de paper trading.

## Estado del proyecto
La ingesta de Binance spot BTC/USDT 5m dispone de 180 dias de historico continuo (mas de 51.800 velas verificadas, sin huecos en la grilla). Se han entrenado baselines LightGBM y ejecutado evaluaciones walk-forward para los cinco horizontes. Los resultados siguen siendo exploratorios: la balanced accuracy mejora modestamente frente al baseline mayoritario, pero la accuracy global es inferior y todavia no hay predicciones operativas ni estrategia validada. Otras combinaciones de exchange/mercado requieren verificacion individual.

## Features y etiquetas (base 5m)
El mÃ³dulo `app/features/engineering.py` calcula variables causales sobre velas cerradas: retornos logarÃ­tmicos, gaps de EMA, RSI, ATR relativo, volatilidad realizada, volumen relativo y estructura de vela. Los perÃ­odos de calentamiento quedan como NaN; no se rellenan con informaciÃ³n futura.

El mÃ³dulo `app/prediction/labels.py` genera objetivos `-1/0/1` para 5m, 15m, 1h, 4h y 24h (1, 3, 12, 48 y 288 velas de 5m). La banda neutral combina un mÃ­nimo de 5 puntos bÃ¡sicos con volatilidad histÃ³rica trailing. Las filas sin precio futuro disponible quedan sin etiqueta.

Pruebas:
```powershell
uv run ruff check app tests scripts
uv run pytest -q
```
## Dataset y entrenamiento LightGBM

Las dependencias Python se administran con **uv**. En desarrollo local no usar `pip install`; el lockfile `uv.lock` fija las versiones resueltas.

Sincronizar entorno:
```powershell
uv sync --extra dev
```

Construir dataset Parquet desde las velas 5m almacenadas:
```powershell
uv run python -m app.datasets.build --exchange binance --market-type spot
```

Entrenar el baseline para un horizonte:
```powershell
uv run python -m app.models.train_baseline --dataset data/processed/binance_spot_BTCUSDT_5m.parquet --horizon 1h
```

Los horizontes disponibles son `5m`, `15m`, `1h`, `4h` y `24h`. Cada modelo se guarda en `models/artifacts/` con sus mÃ©tricas y columnas de entrada. Los datasets se guardan en `data/processed/`; ambos directorios estÃ¡n excluidos de Git.

El constructor reindexa las velas en una grilla estricta de 5 minutos. Los intervalos faltantes permanecen como NaN y se excluyen las muestras cuyo lookback de 50 velas o ventana futura tenga huecos. No se rellenan precios sintÃ©ticos.

La particiÃ³n es cronolÃ³gica 70/15/15 con purga del nÃºmero de velas del horizonte entre segmentos. El conjunto de prueba no participa en early stopping. Se reportan accuracy, balanced accuracy, macro-F1, log-loss multiclase y Brier multiclase. Esto es un baseline experimental, no una seÃ±al de trading validada.

Explorar etiquetas y evaluar con ventanas cronologicas:
```powershell
uv run python -m app.models.label_sensitivity --dataset data/processed/binance_spot_BTCUSDT_5m.parquet
uv run python -m app.models.evaluate_walk_forward --dataset data/processed/binance_spot_BTCUSDT_5m.parquet --horizon 1h
```

La evaluacion walk-forward usa cuatro ventanas de prueba, entrenamiento expansivo y purga por horizonte. Los artefactos y resultados locales se guardan en models/artifacts/ y models/evaluations/, excluidos de Git.

Docker tambiÃ©n instala las dependencias con uv a partir de `uv.lock`.


## ComparaciÃ³n de clasificadores (CPU)

ComparaciÃ³n reproducible de Logistic Regression, HistGradientBoosting y LightGBM contra un baseline de clase mayoritaria, usando las mismas cuatro ventanas walk-forward, splits cronolÃ³gicos expansivos y purga temporal por horizonte. La importancia de variables se estima por permutaciÃ³n en cada bloque fuera de muestra y se promedia entre ventanas.

Ejecutar para un horizonte:
```powershell
uv run python -m app.models.compare_models --dataset data/processed/binance_spot_BTCUSDT_5m.parquet --horizon 5m --importance-repeats 2
```

Repetir con `15m`, `1h`, `4h` o `24h`. Los informes JSON quedan en `models/evaluations/` (ignorado por Git). La importancia negativa o cercana a cero indica que permutar esa variable no empeorÃ³ el balanced accuracy en estas ventanas; no demuestra que la variable sea inÃºtil en otros perÃ­odos. No eliminar variables ni elegir hiperparÃ¡metros basÃ¡ndose en estas mismas ventanas: reservar un holdout posterior para la decisiÃ³n final.


## Diagnostico de etiquetas, pesos y calibracion

Para cada horizonte se pueden comparar tres estrategias de pesos de clase (sin pesos,
inversa de frecuencia con raiz cuadrada e inversa completa) en las mismas ventanas
walk-forward. La temperatura de calibracion se ajusta exclusivamente con validacion y se
aplica congelada al bloque de prueba; no cambia la clase argmax, pero puede mejorar o
empeorar log-loss y Brier.

```powershell
uv run python -m app.models.analyze_label_balance --dataset data/processed/binance_spot_BTCUSDT_5m.parquet --horizon 1h
```

Los resultados guardan distribucion y fechas de train/validation/test, prediccion por clase,
metricas y temperatura en `models/evaluations/`. No se cambia la etiqueta ni los pesos
por defecto hasta validar la estabilidad en datos posteriores.


## Interfaz grafica TypeScript

El panel React + TypeScript vive en frontend/. Incluye estado de API, exchanges, grafico
de velas, inventario de datasets/modelos/evaluaciones y actividad de procesos. La API ofrece
tareas controladas (construir dataset, entrenar, walk-forward, diagnostico de clases y backfill)
en /v1/system/jobs. No acepta comandos arbitrarios y limita a un job simultaneo. Los logs
persisten en models/job_logs/.

Con Docker/Kiri ejecutar: docker compose up --build -d

Panel: http://localhost:3000. API/OpenAPI: http://localhost:8000/docs. Los puertos de UI/API
quedan ligados a localhost. data/ y models/ se montan en la API para compartir datasets y
artefactos con el proyecto.

## Prediccion selectiva y abstencion

app.models.selective_prediction calcula umbrales de confianza por clase para lograr 80% de
cobertura en las predicciones de validacion. Los umbrales se congelan antes de evaluar test.
Si la confianza no alcanza el umbral de su clase, el sistema se abstiene (sin senal suficiente).
Se informan cobertura, abstencion, accuracy y balanced accuracy entre predicciones cubiertas.
La cobertura objetivo no garantiza una mejora; se debe medir en ventanas futuras no usadas
para seleccionar modelos ni umbrales.

## Frontend stack (actualizacion)

El frontend utiliza React 19, TypeScript 7, Vite 8, TanStack Query 5 para cache,
sincronizacion y refresco de datos del servidor, y Lightweight Charts 5 para velas OHLC
y volumen. Los intervalos 5m, 15m, 1h, 4h y 1d y el filtro de exchange se controlan
desde el panel de mercado.

No agregamos TanStack Router ni TanStack Table todavia: la navegacion actual es pequeÃ±a
y las tablas son simples. Evitamos dependencias sin un caso de uso real; Query ya aporta
la parte de TanStack que resuelve el problema actual. Podemos incorporar Router cuando
las secciones tengan rutas profundas y Table cuando necesitemos sorting, filtros, columnas
configurables o paginacion del lado del servidor.

### Desarrollo frontend

Desde frontend/:
- npm ci
- npm run dev
- npm test
- npm run test:coverage
- npm run build

Vitest + Testing Library cubren cliente HTTP, formateo, normalizacion OHLCV, ciclo de vida
del chart e interacciones principales del panel. La cobertura de utilidades de datos tiene
umbral por archivo (80% lineas/funciones/ramas y 80% statements). CI ejecuta tests,
coverage y build en cada cambio del frontend.

### Market Workbench

La vista Mercado incorpora overlays EMA(20), EMA(50) y Bandas de Bollinger, además de paneles RSI(14) y MACD(12/26/9) sincronizados por rango temporal con el gráfico principal. El ATR(14) y el RSI actual se muestran como métricas. Los indicadores se calculan en el cliente a partir de las velas OHLCV del exchange/timeframe seleccionado, con warm-up explícito. No generan recomendaciones ni señales de entrada/salida. Pruebas unitarias de los cálculos en `frontend/src/indicators.test.ts`.


## Inferencia experimental (workspace Predicciones)

La API carga los cinco artefactos LightGBM versionados localmente y calcula las features causales
sobre las ultimas velas 5m cerradas de Binance Spot BTC/USDT. Los modelos y metadatos se cachean
en memoria del proceso. El endpoint devuelve la distribucion bajista/neutral/alcista, la clase
argmax, la fecha de entrenamiento y metricas historicas de test.

Importante: las probabilidades aun no estan calibradas; la probabilidad maxima no debe leerse
como confianza estadistica. El panel muestra accuracy del modelo frente al baseline mayoritario,
balanced accuracy, macro-F1 y Brier. El sistema permanece en abstencion: no aplica umbrales
selectivos hasta que se validen en un holdout cronologico posterior y no emite senales de trading.


## Calibracion y prediccion selectiva

Ejecutar por horizonte:

```powershell
uv run python -m app.models.calibrate_selective --dataset data/processed/binance_spot_BTCUSDT_5m.parquet --horizon 1h
```

El experimento separa cronologicamente 60% train, 10% early stopping, 15% calibracion/umbrales y 15% test final, con purgado temporal por horizonte. Compara probabilidades raw, temperature scaling e isotonic one-vs-rest, ECE top-label, Brier, log-loss y abstencion para coberturas nominales del 50%, 70% y 90%. Los resultados JSON se guardan en `models/evaluations/`.

**Resultado del experimento 2026-12-09:** temperature scaling reduce claramente el error de calibracion en 4h y 24h, pero no mejora de forma consistente los cinco horizontes. Isotonic colapsa las predicciones hacia neutral y se descarta. Los umbrales selectivos tampoco superan de forma fiable al baseline mayoritario. Por tanto, ningun calibrador ni umbral se promueve a produccion; la API sigue experimental y en abstencion. Informe: `docs/calibration-selective-evaluation.md`.
## Sensibilidad de etiquetas y diagnóstico train/validation

La búsqueda de umbrales causales compara Logistic Regression y LightGBM en train/validation
cronológicos, con purga temporal y baseline mayoritaria. No consulta el segmento test.

```powershell
uv run python -m app.models.label_validation_sweep --dataset data/processed/binance_spot_BTCUSDT_5m.parquet
```

El protocolo, métricas y limitaciones se documentan en [docs/label-validation-sweep.md](docs/label-validation-sweep.md).
Los resultados JSON se guardan en models/evaluations/ (directorio excluido de Git).

### Stream de mercado y calibración online

El motor online captura snapshots inmutables cada 30 segundos (una observación por vela cerrada y horizonte), resuelve outcomes cuando existe la vela futura exacta y está cerrada, y evalúa temperature scaling por horizonte y versión del modelo. Requiere 100 outcomes maduros y solo activa el calibrador si mejora simultáneamente log-loss (al menos 0.5%) y Brier en el 30% cronológico de validación. No reentrena LightGBM y mantiene las probabilidades raw si no supera el control. Dashboard: Online calibration. Detalles en docs/online-calibration.md.


### Regímenes de mercado y concept drift

Cada snapshot conserva el régimen calculado en el instante de inferencia usando únicamente
los últimos 48 retornos logarítmicos cerrados: volatilidad alta, tendencia o rango. Los
snapshots históricos anteriores a esta función quedan etiquetados como unknown; no se
reconstruyen retrospectivamente con información futura. La API de calibración expone el
recuento por régimen y compara los últimos 50 resultados maduros con los 50 anteriores.
Solo informa drift cuando log-loss y Brier empeoran ambos más de 20%, con al menos 30
observaciones por bloque. Es una alerta diagnóstica, no una orden de reentrenamiento ni
una señal operativa. La calibración continúa siendo global por horizonte y versión.


### Evaluación online por horizonte y régimen

El endpoint GET /v1/evaluation/online evalúa hasta 1000 snapshots maduros de la versión
más reciente del modelo, en orden temporal y con split 70/30 sin shuffle. Reporta accuracy,
log-loss, Brier multiclass, ECE classwise one-vs-rest y bins de confiabilidad. Compara contra
un baseline uniforme y otro de prior de clases estimado exclusivamente en el 70% de entrenamiento.
Desglosa métricas por régimen solo cuando el holdout del segmento alcanza 30 observaciones.
Esta evaluación es descriptiva: no selecciona modelos, no modifica calibración ni activa señales.


### Incertidumbre estadística de las comparaciones

La comparación de clasificadores calcula intervalos de confianza del 95% mediante bootstrap pareado de bloques móviles sobre predicciones fuera de muestra. El remuestreo conserva bloques temporales contiguos dentro de cada fold y utiliza por defecto una longitud igual al mayor entre 12 velas y el horizonte evaluado. También informa intervalos de la diferencia de cada modelo contra el baseline mayoritario. Estos intervalos describen incertidumbre de muestreo bajo esa longitud de bloque; no corrigen la selección repetida de modelos ni sustituyen un holdout final intacto. Se pueden ajustar mediante los argumentos --bootstrap-repetitions (mínimo 100) y --bootstrap-block-length.
