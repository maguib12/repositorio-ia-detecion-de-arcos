# Contrato de inferencia RT-DETRv2-S — verificado en upstream

## Alcance
Inspección realizada sobre el commit `0750513d095c7bf31c80f7f06cf705a0d463c7b7` del fork Supervisely. Se verificaron la configuración RT-DETRv2-S, las transformaciones, el postprocesador, el exportador ONNX y el ejemplo ONNX Runtime.

## Entrada
- Tensor: `images`, forma `[N,3,640,640]` (NCHW), RGB, float32.
- La imagen se convierte a RGB mediante PIL `convert('RGB')`.
- Los píxeles se escalan dividiendo por 255; rango [0,1]. No se observó normalización adicional por media/desviación estándar en la ruta de inferencia revisada.
- Resize: `Resize((640,640))`, estiramiento directo a 640×640 sin conservar relación de aspecto.
- No sustituir por letterbox sin entrenar/exportar y validar una configuración coherente.

## Segunda entrada ONNX
- Nombre: `orig_target_sizes`, forma `[N,2]`, tipo int64 en el ejemplo.
- Orden: `[width,height]` en píxeles de la imagen original.
- Se utiliza para escalar las cajas normalizadas a coordenadas de la imagen original.

## Salidas
El exportador declara, en este orden:
1. `labels`: índices de clase.
2. `boxes`: cajas `xyxy` en píxeles de la imagen original.
3. `scores`: puntuaciones de confianza.

La configuración usa focal loss y el postprocesador selecciona los 300 mejores pares consulta/clase (`num_top_queries=300`). La aplicación debe filtrar por umbral y mapear `labels` a `configs/classes.json`.

## Configuración para clases de arquería
La configuración COCO upstream declara `num_classes: 80` y `remap_mscoco_category: true`. Ese remapeo usa el mapa fijo de categorías COCO. **No debe reutilizarse para las clases de arquería.** La configuración derivada deberá:
- fijar `num_classes: 14` solo si la taxonomía aprobada mantiene exactamente 14 clases;
- usar `remap_mscoco_category: false`;
- verificar que cada categoría de anotación se convierte a índice contiguo desde cero según el orden de `configs/classes.json`;
- comprobar categorías ausentes, desconocidas o fuera de rango en train/val.

La configuración de entrenamiento aplica distorsión fotométrica, zoom-out, crop IoU, flip horizontal, resize 640 y conversión a float32 escalado [0,1]. Validación usa resize 640 y la misma conversión. El collate de entrenamiento habilita multiescala 480–800. Antes de usar estas augmentations en arquería hay que revisar si flip y transformaciones geométricas preservan la orientación y significado de las anotaciones.

## Pendientes
- Se inspeccionó código; no se ejecutó el modelo ni se descargó el checkpoint.
- No se generó ONNX ni se ejecutó ONNX Checker.
- No se midió equivalencia PyTorch/ONNX ni se probó ONNX Runtime Web WASM/WebGPU.
- Debe validarse la deformación por resize cuadrado y el rendimiento en cuerda, cables, D-loop, clicker y componentes pequeños con sesiones independientes.

Los SHA de blobs, rutas y commit quedan registrados en `configs/export-contract.json` bajo `upstream_reference`.
