# Manifiesto maestro del dataset

El archivo `configs/dataset-manifest.example.csv` define una fila por fotograma candidato. No es una anotación COCO: la anotación se vincula mediante `annotation_file` y `annotation_image_id`.

## Identificadores

- `frame_id`: único por fotograma exportado.
- `source_video_id`: estable para todos los fotogramas del mismo video.
- `session_id`: estable para la sesión de captura.
- `archer_id`: seudónimo, nunca nombre real.
- `source_sha256`: hash SHA-256 del archivo de video original para detectar cambios de origen.

## Particiones

Los valores permitidos son `train`, `val`, `test` y `quarantine`. Un video y una sesión no pueden estar repartidos entre train/val/test. Quarantine no se considera una partición de evaluación.

No se debe dividir por fotograma aleatorio. Los fotogramas próximos de un mismo video deben mantenerse juntos. La detección de duplicados visuales entre videos distintos se abordará en una fase adicional.

## Validación

Desde `Arqueria-Vision-AI`:

```bash
python scripts/validate_manifest.py --manifest configs/dataset-manifest.example.csv --root .
python scripts/validate_manifest.py --manifest RUTA/manifest.csv --root RUTA/DATASET --check-files
```

La opción `--check-files` comprueba que las rutas relativas existan. No verifica aún que las anotaciones COCO contengan la categoría o el objeto esperado; esa comprobación se añadirá al integrador COCO-manifiesto.

No almacenar videos privados, rostros, nombres ni otros datos personales en GitHub. Mantener el dataset real en almacenamiento privado con acceso autorizado.
