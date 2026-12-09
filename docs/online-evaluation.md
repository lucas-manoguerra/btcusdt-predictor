# Evaluación online por horizonte y régimen

Endpoint: GET /v1/evaluation/online.

- Toma hasta 1000 resultados maduros del modelo más reciente por horizonte.
- Ordena por instante de pronóstico y separa 70% train / 30% holdout, sin mezclar observaciones.
- Reporta accuracy, log-loss, Brier multiclass, ECE classwise one-vs-rest y bins de confiabilidad.
- Compara el holdout con probabilidades uniformes y con el prior de clases calculado solo en train.
- Desglosa por régimen únicamente cuando el segmento del holdout tiene al menos 30 observaciones.

ECE es la media ponderada de diez bins por clase, con ponderación igual entre las tres clases.
Los bins son diagnósticos descriptivos, no intervalos de confianza. La evaluación no realiza
selección automática de modelos, ajuste de calibradores ni decisiones operativas.
