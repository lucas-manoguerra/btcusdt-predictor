# Sensibilidad de etiquetas: evaluación train/validation

Fecha: 2026-12-09. Fuente: Binance Spot BTC/USDT, velas de 5 minutos, histórico de 180 días.

## Protocolo

Se evaluaron 36 configuraciones causales: horizontes 1h, 4h y 24h; neutral floors de 2.5, 5 y 7.5 puntos básicos; multiplicadores de volatilidad trailing de 0.25, 0.5, 0.75 y 1.0.

Para cada configuración se recalculan las etiquetas usando únicamente retornos históricos disponibles en el timestamp de predicción. Se utiliza la partición cronológica 70/15/15 existente con purga por horizonte. Los modelos se ajustan en train y se evalúan exclusivamente en validation. El segmento test se reserva y no se consulta ni se utiliza para seleccionar parámetros.

Modelos CPU evaluados:
- Logistic Regression con StandardScaler y pesos balanceados.
- LightGBM multiclass con pesos balanceados y early stopping en validation.
- Baseline de clase mayoritaria aprendida exclusivamente en train.

Métricas: accuracy, balanced accuracy, macro-F1 y log-loss. La distribución de clases se reporta por separado.

Reproducir:

```powershell
uv run python -m app.models.label_validation_sweep --dataset data/processed/binance_spot_BTCUSDT_5m.parquet
```

El JSON detallado se guarda en `models/evaluations/label-validation-sweep.json` (artefacto local excluido de Git).

## Mejores configuraciones observadas en validation

Se muestra la configuración con mayor balanced accuracy entre los dos modelos para cada horizonte. Estos valores son diagnósticos de una única ventana de validation, no una selección final de producción.

| Horizonte | Floor | Vol. mult. | Distribución bearish / neutral / bullish | Modelo | Accuracy | Balanced acc. | Macro-F1 | Log-loss |
|---|---:|---:|---|---|---:|---:|---:|---:|
| 1h | 0.00050 | 0.75 | 19.7 / 62.8 / 17.4% | Logistic Regression | 44.1% | 41.6% | 0.387 | 1.056 |
| 4h | 0.00025 | 0.75 | 21.7 / 61.5 / 16.9% | LightGBM | 40.4% | 41.3% | 0.375 | 1.056 |
| 24h | 0.00025 | 0.75 | 28.9 / 55.1 / 16.0% | Logistic Regression | 42.3% | 40.9% | 0.379 | 1.054 |

La baseline mayoritaria consigue accuracy de 55.1% a 62.8%, pero balanced accuracy de 33.3% en los tres horizontes. Los modelos reducen accuracy al dejar de predecir casi exclusivamente neutral, pero elevan balanced accuracy aproximadamente a 40.9–41.6%. Es una mejora modesta en la métrica por clase, no evidencia de rentabilidad ni de ventaja operativa.

## Hallazgos

1. El multiplicador 1.0 produce entre 66% y 75% de clase neutral en estos horizontes. Esto ayuda a explicar por qué la accuracy aislada resulta engañosa.
2. El multiplicador 0.75 ofrece el mejor balanced accuracy observado para los tres horizontes en esta búsqueda, aunque el modelo ganador cambia entre horizontes.
3. El floor tiene poco efecto cuando el término de volatilidad trailing domina el máximo. Varias combinaciones generan exactamente la misma distribución de etiquetas y métricas; no debe interpretarse como evidencia de que el floor carezca de utilidad en otros regímenes.
4. Logistic Regression supera a LightGBM en 1h y 24h en balanced accuracy; LightGBM queda ligeramente por delante en 4h. No hay un único modelo ganador para todos los horizontes.
5. Los mejores balanced accuracy siguen lejos de un nivel que justifique activar señales. Los modelos aún necesitan evaluación walk-forward adicional y un holdout temporal nuevo.

## Decisión

- No cambiar los parámetros por defecto de etiquetas ni los modelos de producción a partir de esta única búsqueda.
- Mantener el endpoint de predicción como experimental y sin señales operativas.
- Conservar `volatility_multiplier=0.75` como candidato de investigación para una validación walk-forward independiente.
- Próximo paso: comparar la estabilidad temporal de 0.5, 0.75 y 1.0 con ventanas expansivas, train/validation separados por purga, y sin tocar el holdout final hasta congelar el protocolo.
- Antes de paper trading, evaluar fees, spread, slippage, turnover y resultados por régimen de volatilidad.
