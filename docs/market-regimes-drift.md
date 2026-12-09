# Regímenes de mercado y concept drift

## Etiquetado causal
Cada snapshot guarda el régimen conocido en el origen del pronóstico. Se usan exclusivamente
48 retornos logarítmicos de velas cerradas: volatilidad alta tiene precedencia; luego se mide
la eficiencia direccional (movimiento neto absoluto / recorrido absoluto) para separar tendencia
de rango. Si no hay ventana completa, la etiqueta es unknown.

Los snapshots anteriores a la migración reciben unknown. No se rellenan retrospectivamente.

## Monitoreo
Por horizonte y versión se expone la distribución de regímenes. El detector compara los últimos
50 outcomes maduros con los 50 inmediatamente anteriores. Requiere al menos 30 por bloque y
declara drift únicamente cuando log-loss y Brier recientes exceden ambos el baseline en más
de 20%. La alerta no cambia pesos, calibración ni decisiones automáticamente.

## Limitaciones
Los umbrales son heurísticos y exploratorios, no están optimizados ni validados como detector
estadístico universal. No se entrena un calibrador por régimen: primero se necesita suficiente
muestra madura e independiente por segmento. Los resultados no constituyen señales de trading.
