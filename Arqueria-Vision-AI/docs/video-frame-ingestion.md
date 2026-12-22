# Importación controlada de videos y extracción de fotogramas

## Dependencia

Instalar OpenCV en el entorno local de preparación de datos:

```bash
pip install opencv-python-headless
```

OpenCV no se instala en CI porque las pruebas unitarias cubren los helpers puros y el importador carga OpenCV de forma diferida.

## Ejemplo

```bash
python scripts/extract_video_frames.py \
  --video /ruta/privada/sesion_001.mp4 \
  --dataset-root /ruta/privada/dataset \
  --session-id session_001 \
  --archer-id archer_001 \
  --sample-fps 1.0 \
  --max-frames 500
```

Los IDs de sesión y arquero deben ser seudónimos. No se deben usar nombres reales ni subir videos o fotogramas privados a GitHub.

## Comportamiento

- Calcula SHA-256 del video original y deriva un `source_video_id` estable de ese hash.
- Extrae un fotograma cada N frames según FPS y frecuencia solicitada.
- Guarda JPEG con calidad 95 en `images/candidates/`.
- Calcula SHA-256 de cada JPEG y evita volver a guardar contenido idéntico ya registrado en el manifiesto.
- Crea IDs deterministas a partir del hash del video y el índice de frame.
- Añade filas al manifiesto sin sobrescribir imágenes existentes.
- Registra timestamp estimado a partir del índice y FPS.
- Todas las filas nacen en `quarantine` y `pending`, sin archivo COCO ni image ID. No son elegibles para entrenamiento.

## Flujo posterior

1. Revisar visualmente candidatos y descartar fotogramas borrosos, duplicados o irrelevantes.
2. Anotar los componentes con herramienta COCO.
3. Vincular `annotation_file` y `annotation_image_id`.
4. Aprobar manualmente las anotaciones.
5. Asignar el video/sesión completo a train, val o test.
6. Ejecutar `validate_dataset_readiness.py`.

La frecuencia de muestreo es configurable; 1 FPS es solo un punto de partida, no una recomendación universal. Para biomecánica o componentes pequeños puede ser necesario extraer a mayor frecuencia. El deduplicado exacto por SHA-256 no detecta fotogramas visualmente parecidos que difieran en compresión o unos pocos píxeles; esa auditoría perceptual queda para una fase separada.
