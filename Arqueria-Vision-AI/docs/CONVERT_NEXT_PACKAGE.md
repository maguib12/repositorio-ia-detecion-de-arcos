# Conversión del paquete Next v2 a COCO (borrador)

## Comando

Desde `Arqueria-Vision-AI/`:

```bash
python scripts/convert_next_package_to_coco.py \
  --input /ruta/privada/next-export.json \
  --output /ruta/privada/recurvo-coco-draft.zip
```

El conversor lee `bow` y `classes` del paquete Next v2 validado. Recurvo y compuesto se convierten por separado; no se mezclan taxonomías. El paquete de entrada debe permanecer en `partition: "quarantine"`.

## Contenido generado

- `images/<perfil>_frame_XXXXXX.<ext>`: bytes de imagen extraídos y decodificados desde los data URLs.
- `annotations/instances_draft.json`: COCO Object Detection, con cajas en píxeles.
- `annotations/keypoints_auxiliary.json`: keypoints normalizados preservados como datos auxiliares; no se afirma que el detector de cajas los aprenda.
- `dataset-manifest.csv`: manifiesto con procedencia, perfil, vista, estado de revisión y split inicial `quarantine`.
- `classes.json`: categorías e IDs que se derivan de la taxonomía exacta del paquete.
- `conversion-report.json`: conteos, advertencias y estado `draft_not_training_ready`.

El manifiesto usa las columnas definidas en `DATA_INGESTION_CONTRACT.md`, incluidas `annotation_file` y `annotation_image_id`. Los perfiles se normalizan a `recurve` / `compound`; las vistas a `front`, `left_side`, `right_side` y `top`. Las cajas `x1,y1,x2,y2` se convierten a `[x,y,width,height]` en píxeles usando las dimensiones de imagen.

## Procedencia y privacidad

Los identificadores locales de arquero, secuencia, fotograma/anotación y objeto se convierten de forma determinista en seudónimos SHA-256 con prefijos `archer_`, `session_`, `frame_`, `annotation_` y `object_` antes de escribir el manifiesto, COCO y `keypoints_auxiliary.json`. El reporte no conserva el nombre original del archivo de entrada. Esto mantiene la trazabilidad interna y la agrupación reproducible entre exportaciones sin copiar directamente esos IDs locales. Es seudonimización, no anonimización: SHA-256 sin clave secreta puede ser vulnerable a ataques de diccionario si los IDs originales tienen poca entropía. Los datos siguen siendo sensibles y deben almacenarse en un entorno privado; para mayor resistencia, debe añadirse HMAC con una clave gestionada fuera del repositorio.

El exportador de Next puede adjuntar `sourceVideo` con ID estable y SHA-256 verificado del vídeo. El conversor conserva `source_video_id` y `source_sha256` cuando están presentes y deja los campos vacíos cuando no hay procedencia verificada. Calcula SHA-256 de cada imagen exportada. No copia vídeos originales, Blobs ni rutas locales al ZIP.

No inventar hashes ni rellenar procedencia usando nombres de archivo. Los datos sin procedencia verificable permanecen en cuarentena y no pueden entrar a particiones de entrenamiento.

## Validación y límites

La conversión produce deliberadamente un borrador, no un dataset certificado. Ejecutar validadores y auditorías del repositorio después de convertir. La asignación train/val/test se hace externamente, agrupando por vídeo y sesión; nunca por fotograma al azar.

La conversión de estructura no comprueba que las etiquetas sean visualmente correctas, no certifica suficiencia por clase, no resuelve automáticamente la taxonomía final del modelo y no entrena ni exporta ONNX. Antes de entrenamiento real se requiere un paquete autorizado, validación de imágenes/anotaciones, procedencia, ausencia de fuga y una taxonomía de modelo aprobada.
