# Revisión de upstream RT-DETRv2 — Supervisely

## Resultado

Se revisó el fork compartido por el usuario y la implementación PyTorch incluida. El fork es público, deriva de `supervisely-ecosystem/RT-DETR` y declara Apache-2.0. El origen de referencia indicado por el fork es `lyuwenyu/RT-DETR`.

## Fijación reproducible

- Repositorio: https://github.com/supervisely-ecosystem/RT-DETRv2
- Tipo: fork (no es el repositorio fuente original).
- Commit revisado: `0750513d095c7bf31c80f7f06cf705a0d463c7b7`.
- Fecha del commit: 2026-09-03.
- Licencia del código del repositorio: Apache-2.0. Esta revisión no atribuye automáticamente esa licencia a todos los checkpoints ni a los datos con los que fueron entrenados.

## Implementación PyTorch observada

Ruta: `rtdetrv2_pytorch/`.

El README PyTorch documenta compatibilidades de pares Torch/Torchvision: 2.4/0.19, 2.2/0.17, 2.1/0.16 y 2.0/0.15. El archivo de requisitos contiene `torch>=2.0.1`, `torchvision>=0.15.2`, `pycocotools`, `PyYAML` y `tensorboard`. No se debe instalar el rango abierto sin fijar versiones concretas para el entorno de entrenamiento.

## Candidato inicial de pesos

Se registra RT-DETRv2-S como candidato técnico para una primera línea base por ser la variante pequeña del Model Zoo:

- Configuración: `rtdetrv2_pytorch/configs/rtdetrv2/rtdetrv2_r18vd_120e_coco.yml`.
- Blob SHA de configuración revisada: `0a4557bcf4bb1b982ebc4f0140529214b2a6ac69`.
- Checkpoint publicado en README: https://github.com/lyuwenyu/storage/releases/download/v0.2/rtdetrv2_r18vd_120e_coco_rerun_48.1.pth
- Resolución documentada: 640.
- AP COCO val publicado: 48.1.

**No aprobado todavía para producción ni para entrenar en datos de arquería.** El AP COCO no permite inferir precisión en cuerda, cables, D-loop, clicker, palas u otros componentes del arco. La licencia/procedencia del checkpoint debe revisarse separadamente.

## Exportador ONNX inspeccionado

Archivo: `rtdetrv2_pytorch/tools/export_onnx.py` (blob SHA `13a683e0d9eae5d2781e9aa54bec742319974296`). El exportador construye un wrapper que ejecuta `cfg.model.deploy()` y `cfg.postprocessor.deploy()`. Usa como entradas `images` y `orig_target_sizes`, y nombra las salidas `labels`, `boxes`, `scores`. El ejemplo crea un tensor de entrada de forma `[1, 3, 640, 640]`, un tamaño original `[1,2]`, y exporta con opset 16. La postdecodificación está incorporada en el grafo exportado.

Esto difiere del contrato genérico anterior, que describía `class_ids`, `boxes_xyxy`, `confidence_scores` como semántica esperada y solo una entrada de imagen. No se cambia aún el contrato de producción: falta verificar el orden de coordenadas, unidades, normalización y transformaciones exactas antes de hacerlo.

## Pendientes obligatorios antes de cerrar contrato

1. Inspeccionar las transformaciones del dataset y el código de inferencia/deployment al mismo commit para determinar RGB/BGR, normalización, resize/padding y convenciones de cajas.
2. Verificar procedencia y términos del checkpoint descargable.
3. Elegir tamaño/variante a partir del hardware objetivo y validación independiente de arquería, no solo de AP COCO.
4. Entrenar/fine-tunear con particiones disjuntas por video/sesión.
5. Comparar PyTorch y ONNX con imágenes fijas, y probar ONNX Runtime Web en WASM y WebGPU.

## Manifiesto de revisión

El detalle estructurado y los identificadores de origen quedan en `configs/upstream-rtdetrv2.json`. Esta documentación no copia pesos ni incorpora el upstream como submódulo; registra referencias reproducibles y evita contaminar el repositorio principal con artefactos grandes.
