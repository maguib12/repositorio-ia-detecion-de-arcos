# RT-DETRv2: contrato inicial de entrenamiento para arquería

## Estado

Esta configuración es una **plantilla de baseline**, no una configuración aprobada para entrenar. La taxonomía de 14 clases en `configs/classes.json` sigue siendo provisional. Primero se deben importar y auditar las anotaciones reales, confirmar que los nombres y el orden de las categorías coinciden y verificar que cada split tiene ejemplos suficientes.

## Base upstream inspeccionada

Repositorio: https://github.com/supervisely-ecosystem/RT-DETRv2  
Commit fijado: `0750513d095c7bf31c80f7f06cf705a0d463c7b7`  
Config base: `rtdetrv2_r18vd_120e_coco.yml`

La configuración upstream usa RT-DETRv2-S con ResNet-18, encoder de canales [128, 256, 512], 3 capas del decoder y 120 épocas. El dataset COCO base declara 80 clases y `remap_mscoco_category: True`; eso no debe mantenerse para las clases de arquería.

## Mapeo de categorías: detalle crítico

En el fork fijado, `CocoDetection.category2label` construye el índice de clase enumerando `categories` en el orden en que aparecen en el JSON COCO. Con `remap_mscoco_category: False`, el código no aplica el mapeo COCO de MS; aun así, convierte IDs COCO a índices según el orden de `categories`.

Por tanto:
- Train y validation deben tener las categorías en el mismo orden exacto que `configs/classes.json`.
- Los IDs COCO pueden ser no consecutivos; el loader los convierte a índices 0..N-1 por orden.
- No basta con que los nombres estén presentes: un orden distinto cambia silenciosamente el significado de las etiquetas.
- Ejecutar `scripts/validate_training_categories.py` sobre cada JSON antes de entrenar.

Ejemplo:
```bash
python scripts/validate_training_categories.py \
  --classes configs/classes.json \
  --coco /ruta/instances_train.json /ruta/instances_val.json \
  --json-out reports/training-category-map.json
```

## Augmentations del baseline

La plantilla comienza deliberadamente con una ruta conservadora:
- Resize directo a 640 × 640.
- Conversión RGB/float32 y escala /255 según el pipeline upstream.
- Conversión de cajas a cxcywh normalizado.

Se omiten inicialmente:
- `RandomHorizontalFlip`: puede invertir orientación y geometría de componentes, y requiere validación específica.
- `RandomIoUCrop` y `RandomZoomOut`: pueden recortar o reducir piezas delgadas/pequeñas, por lo que se deben evaluar con imágenes anotadas.
- `RandomPhotometricDistort`: se deja fuera del primer baseline para no alterar inicialmente pistas de color.

Esto es una decisión de baseline, no una afirmación de que esas augmentations nunca deban usarse. Se compararán en experimentos controlados cuando exista un dataset real revisado.

## Límites pendientes antes de entrenar

1. Confirmar taxonomía real, número de clases y orden.
2. Confirmar cantidad y cobertura de instancias por clase, especialmente cuerda, cables, clicker, peep sight y D-loop.
3. Verificar separación train/val/test por video/sesión y ausencia de fotogramas casi duplicados.
4. Ajustar batch size y workers al hardware disponible. No fijarlos sin conocer GPU/RAM.
5. Fijar versiones de Python, PyTorch, torchvision, CUDA y dependencias del fork.
6. Revisar licencia y condiciones del checkpoint preentrenado antes de descargarlo.
7. Medir métricas por clase y revisar visualmente falsos positivos/negativos.

No se descarga ningún checkpoint ni se inicia entrenamiento con esta plantilla.
