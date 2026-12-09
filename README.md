# BTCUSDT Predictor

Sistema de predicción de dirección de BTCUSDT con arquitectura híbrida: modelos cuantitativos + simulación multiagente inspirada en MiroFish.

## Alcance
- Horizontes objetivo: 5m, 15m, 1h, 4h y 24h.
- Objetivo: clasificación alcista / neutral / bajista.
- Exchanges configurados: Binance, BingX, Bitunix, Bybit, OKX y LBank.
- Mercados: spot y swap cuando el exchange y el símbolo estén disponibles.
- Despliegue: Docker Compose.

## Arquitectura
1. **Ingestion**: CCXT más adaptador REST propio de Bitunix, velas cerradas, reintentos y estado por fuente.
2. **Storage**: PostgreSQL/TimescaleDB para series temporales y Redis para caché/colas.
3. **Features**: indicadores técnicos y variables de microestructura.
4. **Models**: modelos cuantitativos y evaluación walk-forward.
5. **Simulation**: subsistema multiagente desacoplado; MiroFish no sustituye al modelo cuantitativo.
6. **Ensemble/API**: combinación calibrada y trazabilidad de señales.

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

## Docker
```powershell
Copy-Item .env.example .env
docker compose up --build
```

API: http://localhost:8000  
OpenAPI: http://localhost:8000/docs  
Health: http://localhost:8000/health

## Endpoints
- `GET /health`: estado de la API y conectividad con PostgreSQL.
- `GET /v1/market/candles`: consulta velas por símbolo, timeframe, exchange y mercado.
- `GET /v1/system/ingestion`: último estado, errores y timestamp de ingesta por fuente.

Ejemplo:
```
GET /v1/market/candles?symbol=BTC%2FUSDT&timeframe=5m&market_type=spot&limit=100
```

## Configuración de ingesta
Variables principales en `.env`:
- `EXCHANGES`: IDs CCXT separados por coma.
- `SYMBOL`: símbolo unificado, por defecto BTC/USDT.
- `MARKET_TYPES`: spot,swap.
- `TIMEFRAMES`: 5m,15m,1h,4h.
- `COLLECTOR_INTERVAL_SECONDS`: pausa entre ciclos.
- `COLLECTOR_BATCH_LIMIT`: máximo de velas por consulta.
- `COLLECTOR_MAX_RETRIES`: reintentos por consulta.
- `COLLECTOR_INITIAL_LOOKBACK_DAYS`: profundidad histórica inicial.
- `COLLECTOR_MAX_PAGES_PER_CYCLE`: páginas procesadas por timeframe en cada ciclo.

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
El adaptador de futuros usa la API pública oficial de Bitunix, no requiere claves para consultar velas y pagina el histórico hacia atrás mediante `endTime`. La documentación de futuros expone `baseVol`, que se utiliza como volumen base. El adaptador spot queda pendiente de una fuente de volumen verificable; el colector registra esa limitación en `/v1/system/ingestion` en lugar de inventar volumen.

- [Documentación oficial de Bitunix Futures Kline](https://www.bitunix.com/api-docs/futures/market/get_kline)
- [Documentación oficial de Bitunix Spot Kline](https://www.bitunix.com/api-docs/spots/en_us/public/)

La disponibilidad de símbolos, mercados y métodos depende de cada exchange y de la versión de CCXT. Ejecuta `uv run python -m scripts.check_exchange_markets` para comprobar conectividad y disponibilidad.

## Calidad de datos y modelado
- Solo se almacenan velas cerradas.
- Clave única por exchange, mercado, símbolo, timeframe y apertura.
- Los conflictos se resuelven con upsert.
- Se conservan hora de cierre de fuente y hora de recepción.
- Los errores de cada fuente quedan visibles en el endpoint de estado.
- El histórico inicial se completa progresivamente en páginas; no se asume que una sola llamada entrega 30 días.
- No entrenar con velas abiertas ni hacer splits aleatorios en series temporales.
- Validar con walk-forward y medir fees, spread y slippage antes de paper trading.

## Estado del proyecto
La ingesta de Binance spot BTC/USDT 5m dispone de 180 dias de historico continuo (mas de 51.800 velas verificadas, sin huecos en la grilla). Se han entrenado baselines LightGBM y ejecutado evaluaciones walk-forward para los cinco horizontes. Los resultados siguen siendo exploratorios: la balanced accuracy mejora modestamente frente al baseline mayoritario, pero la accuracy global es inferior y todavia no hay predicciones operativas ni estrategia validada. Otras combinaciones de exchange/mercado requieren verificacion individual.

## Features y etiquetas (base 5m)
El módulo `app/features/engineering.py` calcula variables causales sobre velas cerradas: retornos logarítmicos, gaps de EMA, RSI, ATR relativo, volatilidad realizada, volumen relativo y estructura de vela. Los períodos de calentamiento quedan como NaN; no se rellenan con información futura.

El módulo `app/prediction/labels.py` genera objetivos `-1/0/1` para 5m, 15m, 1h, 4h y 24h (1, 3, 12, 48 y 288 velas de 5m). La banda neutral combina un mínimo de 5 puntos básicos con volatilidad histórica trailing. Las filas sin precio futuro disponible quedan sin etiqueta.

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

Los horizontes disponibles son `5m`, `15m`, `1h`, `4h` y `24h`. Cada modelo se guarda en `models/artifacts/` con sus métricas y columnas de entrada. Los datasets se guardan en `data/processed/`; ambos directorios están excluidos de Git.

El constructor reindexa las velas en una grilla estricta de 5 minutos. Los intervalos faltantes permanecen como NaN y se excluyen las muestras cuyo lookback de 50 velas o ventana futura tenga huecos. No se rellenan precios sintéticos.

La partición es cronológica 70/15/15 con purga del número de velas del horizonte entre segmentos. El conjunto de prueba no participa en early stopping. Se reportan accuracy, balanced accuracy, macro-F1, log-loss multiclase y Brier multiclase. Esto es un baseline experimental, no una señal de trading validada.

Explorar etiquetas y evaluar con ventanas cronologicas:
```powershell
uv run python -m app.models.label_sensitivity --dataset data/processed/binance_spot_BTCUSDT_5m.parquet
uv run python -m app.models.evaluate_walk_forward --dataset data/processed/binance_spot_BTCUSDT_5m.parquet --horizon 1h
```

La evaluacion walk-forward usa cuatro ventanas de prueba, entrenamiento expansivo y purga por horizonte. Los artefactos y resultados locales se guardan en models/artifacts/ y models/evaluations/, excluidos de Git.

Docker también instala las dependencias con uv a partir de `uv.lock`.


## Comparación de clasificadores (CPU)

Comparación reproducible de Logistic Regression, HistGradientBoosting y LightGBM contra un baseline de clase mayoritaria, usando las mismas cuatro ventanas walk-forward, splits cronológicos expansivos y purga temporal por horizonte. La importancia de variables se estima por permutación en cada bloque fuera de muestra y se promedia entre ventanas.

Ejecutar para un horizonte:
```powershell
uv run python -m app.models.compare_models --dataset data/processed/binance_spot_BTCUSDT_5m.parquet --horizon 5m --importance-repeats 2
```

Repetir con `15m`, `1h`, `4h` o `24h`. Los informes JSON quedan en `models/evaluations/` (ignorado por Git). La importancia negativa o cercana a cero indica que permutar esa variable no empeoró el balanced accuracy en estas ventanas; no demuestra que la variable sea inútil en otros períodos. No eliminar variables ni elegir hiperparámetros basándose en estas mismas ventanas: reservar un holdout posterior para la decisión final.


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
