# BTCUSDT Predictor

Sistema de predicción de dirección de BTCUSDT con arquitectura híbrida: modelos cuantitativos + simulación multiagente inspirada en MiroFish.

## Alcance inicial
- Horizontes: 5m, 15m, 1h, 4h y 24h.
- Objetivo: clasificación de dirección del precio (alcista / neutral / bajista).
- Exchanges: Binance, BingX, Bitunix, Bybit, OKX y LBank.
- Despliegue reproducible con Docker Compose.

## Arquitectura
1. **Ingestion**: captura OHLCV pública de exchanges; conserva exchange, símbolo, timeframe y timestamps.
2. **Storage**: PostgreSQL (TimescaleDB) para series temporales y Redis para caché/colas.
3. **Features**: indicadores y microestructura derivados exclusivamente de datos disponibles al instante de predicción.
4. **Models**: baselines cuantitativos y evaluación walk-forward.
5. **Simulation**: subsistema multiagente desacoplado; MiroFish no sustituye al modelo cuantitativo.
6. **Ensemble/API**: combina señales calibradas y expone predicciones con trazabilidad.

## Desarrollo local
Requiere Python 3.11+ y Docker Desktop.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

API: http://localhost:8000  
OpenAPI: http://localhost:8000/docs  
Health: http://localhost:8000/health

## Principios de calidad
- Sin leakage temporal: splits cronológicos y walk-forward.
- No publicar probabilidades hasta tener validación fuera de muestra.
- Incluir fees, spread y slippage en cualquier backtest.
- Guardar timestamps de origen y de recepción.
- Las claves API no son necesarias para los endpoints públicos de mercado.

## Estado
Fundación del proyecto. La API y el esquema de datos se implementan primero; todavía no hay modelos entrenados ni señales operativas.
