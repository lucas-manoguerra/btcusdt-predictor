# Calibración y predicción selectiva — evaluación experimental

Fecha: 2026-12-09. Dataset Binance Spot BTC/USDT, velas 5m, 180 días.

## Protocolo

Partición cronológica por horizonte: 60% entrenamiento, 10% early stopping, 15% calibración/umbrales y 15% test final. Se purgan filas entre particiones según el horizonte de etiqueta. El test no ajusta temperatura, isotónica ni umbrales.

Temperature scaling ajusta un parámetro minimizando log-loss en calibración. Isotonic es one-vs-rest y sus salidas se renormalizan. ECE top-label usa 15 bins; es un diagnóstico, no demuestra calibración multicategoría.

## Test final: modelo raw vs temperature scaling

| Horizonte | Baseline acc. | Raw acc. | Temp. acc. | Raw log-loss | Temp. log-loss | Raw ECE | Temp. ECE |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5m | 74.3% | 62.7% | 62.7% | 0.882 | 0.887 | 0.034 | 0.023 |
| 15m | 74.0% | 63.8% | 63.8% | 0.868 | 0.876 | 0.032 | 0.031 |
| 1h | 73.1% | 65.9% | 65.9% | 0.912 | 0.899 | 0.062 | 0.058 |
| 4h | 68.3% | 63.7% | 63.7% | 1.079 | 0.941 | 0.125 | 0.072 |
| 24h | 65.6% | 58.7% | 58.7% | 1.549 | 1.012 | 0.186 | 0.094 |

## Isotonic: test final

| Horizonte | Accuracy | Balanced accuracy | Log-loss | ECE |
|---|---:|---:|---:|---:|
| 5m | 74.3% | 0.336 | 0.757 | 0.019 |
| 15m | 73.9% | 0.334 | 0.771 | 0.029 |
| 1h | 73.1% | 0.333 | 0.872 | 0.066 |
| 4h | 68.3% | 0.333 | 1.067 | 0.102 |
| 24h | 65.6% | 0.333 | 1.613 | 0.095 |

Isotonic colapsa el argmax casi completamente a neutral en todos los horizontes (balanced accuracy cercana a 1/3). No es apta para inferencia: algunas métricas probabilísticas parecen mejorar por el predominio de neutral, pero ocultan la pérdida de discriminación por clase.

## Abstención raw: umbral ajustado para 50% de cobertura nominal

| Horizonte | Umbral | Cobertura test | Abstención | Accuracy selectiva | Balanced acc. selectiva | Baseline acc. |
|---|---:|---:|---:|---:|---:|---:|
| 5m | 0.514 | 62.5% | 37.5% | 72.5% | 0.379 | 74.3% |
| 15m | 0.515 | 68.0% | 32.0% | 72.1% | 0.371 | 74.0% |
| 1h | 0.542 | 74.0% | 26.0% | 72.4% | 0.352 | 73.1% |
| 4h | 0.560 | 80.1% | 19.9% | 68.9% | 0.346 | 68.3% |
| 24h | 0.547 | 77.8% | 22.2% | 63.7% | 0.340 | 65.6% |

La cobertura real difiere de la nominal por drift temporal. La abstención mejora accuracy selectiva frente al modelo completo, pero no eleva de forma consistente balanced accuracy ni supera al baseline mayoritario.

## Decisión

- No desplegar isotonic.
- No activar temperature scaling en producción: su beneficio no es consistente entre horizontes.
- No habilitar señales selectivas: el rendimiento por clase sigue siendo débil.
- Mantener el endpoint en modo experimental y la abstención operativa.
- Investigar nuevas etiquetas/features y evaluar un holdout posterior sin reutilizar este test para model selection.
