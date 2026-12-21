# Fase 2 — Validación del dataset

Esta entrega añade:
1. `scripts/validate_coco.py`: verifica estructura COCO, IDs, categorías, imágenes, dimensiones y cajas.
2. `scripts/check_split_leakage.py`: detecta si un video/sesión aparece repartido entre train, val y test.

Desde `Arqueria-Vision-AI`:

```bash
python scripts/validate_coco.py --annotations datasets/annotations/instances_train.json --images datasets/images/train
python scripts/check_split_leakage.py --manifest datasets/splits/split_manifest.csv --group-column source_video_id
```

Repite la validación COCO para train, val y test. El CSV debe incluir `source_video_id` y `split`; se recomienda también `session_id`, `image_id` y `file_name`.

No se inicia entrenamiento hasta que estos controles pasen y exista un dataset real anotado. La taxonomía actual de 14 clases es una propuesta que debe coincidir con las etiquetas reales exportadas desde la aplicación.
