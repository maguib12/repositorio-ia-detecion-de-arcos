# Gate de preparación del dataset

`scripts/validate_dataset_readiness.py` une los validadores existentes en una única puerta de seguridad antes de entrenar. No convierte videos ni genera anotaciones; comprueba que el dataset ya preparado es coherente.

## Qué verifica

- Manifiesto completo, rutas relativas seguras, IDs únicos, hashes SHA-256 bien formados y separación por video/sesión.
- Cada COCO pasa la validación básica de cajas, IDs y existencia de imágenes.
- El orden de categorías de cada split coincide exactamente con `configs/classes.json`.
- Cada fila de train/val/test está en estado `approved`; `pending`, `reviewed` o `rejected` bloquean entrenamiento.
- El `annotation_file` y `annotation_image_id` del manifiesto coinciden con el COCO del split.
- El `image_path` del manifiesto apunta al mismo archivo que `file_name` del COCO.
- Cada imagen COCO de train/val/test tiene exactamente una fila aprobada en el manifiesto.
- Las filas `quarantine` se excluyen del conjunto entrenable.

## Ejecución

Desde `Arqueria-Vision-AI`:

```bash
python scripts/validate_dataset_readiness.py \
  --classes configs/classes.json \
  --root /ruta/dataset \
  --manifest /ruta/dataset/dataset-manifest.csv \
  --image-root /ruta/dataset/images \
  --split-coco train=annotations/instances_train.json \
  --split-coco val=annotations/instances_val.json \
  --split-coco test=annotations/instances_test.json \
  --json-out reports/readiness.json
```

Las rutas COCO relativas a `--split-coco` se resuelven desde `--root`. `--image-root` es la carpeta común donde el COCO resuelve sus `file_name`. Si train/val/test están en carpetas de imágenes separadas, deben consolidarse en una raíz común o adaptar explícitamente la estructura antes de ejecutar este gate.

El proceso termina con código 0 únicamente si todo está listo; cualquier discrepancia produce código 1 y un informe JSON.

## Límite

El gate no puede determinar si una caja corresponde semánticamente al componente correcto, ni si el dataset representa suficientes arqueros, tipos de arco, ángulos, distancias u oclusiones. La aprobación de revisión debe corresponder a inspección humana real. Un estado `approved` no debe asignarse automáticamente.
