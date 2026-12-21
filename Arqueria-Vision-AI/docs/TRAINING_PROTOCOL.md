# Protocolo reproducible de entrenamiento

## Gate 0 — Datos
- Congelar versión del dataset y calcular hashes de JSON e imágenes.
- Confirmar correspondencia exacta entre categorías COCO y `configs/classes.json`.
- Separar por video/sesión; fotogramas del mismo origen nunca se reparten entre splits.
- Revisar cajas y casos difíciles manualmente.
- Si no hay imágenes etiquetadas reales, detenerse: no ejecutar entrenamiento ni reportar métricas.

## Gate 1 — Baseline
- Fijar commit upstream RT-DETRv2, configuración, pesos iniciales, versiones Python/PyTorch/CUDA y semilla.
- Registrar resolución, augmentations, batch size, epochs y scheduler.
- Entrenar usando train y seleccionar checkpoint usando val únicamente.

## Gate 2 — Evaluación
- Medir mAP50, mAP50-95, precision y recall global y por clase.
- Inspeccionar falsos positivos y negativos, especialmente en componentes pequeños y ocluidos.
- Mantener test intacto hasta cerrar el modelo.

## Gate 3 — Exportación
- Exportar con herramienta upstream compatible con el checkpoint.
- Validar ONNX y comparar PyTorch/ONNX con imágenes fijas.
- Probar ONNX Runtime Web WASM; medir WebGPU por separado.
- Publicar solo artefactos que superen criterios de aceptación documentados.

Registrar dataset/hash, manifiesto de splits, commit upstream, checkpoint inicial, configuración, seed, entorno, métricas y hash ONNX.
