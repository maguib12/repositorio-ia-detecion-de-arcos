# Exportación ONNX

Usar el exportador de la misma implementación RT-DETRv2, configuración y checkpoint de entrenamiento.

La documentación upstream incluye `tools/export_onnx.py` y verificación con `--check`:
https://github.com/lyuwenyu/RT-DETR/tree/main/rtdetrv2_pytorch

No asumir nombres de entradas/salidas ni postprocesamiento: inspeccionar el ONNX exportado y fijar el contrato real en `configs/export-contract.json`.

Validaciones obligatorias:
1. `onnx.checker.check_model`.
2. Ejecutar PyTorch y ONNX con las mismas imágenes y preprocesamiento.
3. Comparar clases, cajas y puntuaciones.
4. Medir diferencias numéricas y acuerdo de detecciones.
5. Probar ONNX Runtime Web en WASM y, cuando esté disponible, WebGPU.
6. Registrar versión, tamaño, hash SHA-256, configuración y métricas.
