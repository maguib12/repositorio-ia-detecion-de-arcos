# Informe consolidado de preparación para entrenamiento

El script `scripts/training_readiness_report.py` genera un informe de solo lectura a partir de los JSON COCO de train y val (y opcionalmente test), la taxonomía y los perfiles de componentes.

## Ejecución

Desde `Arqueria-Vision-AI`:

```bash
python scripts/training_readiness_report.py \
  --classes configs/classes.json \
  --profiles configs/archery-component-profiles.json \
  --split-coco train=dataset/annotations/train.json \
  --split-coco val=dataset/annotations/val.json \
  --split-coco test=dataset/annotations/test.json \
  --json-out reports/training-readiness.json
```

`train` y `val` son obligatorios. `test` es opcional. Reemplace las rutas por las rutas reales del dataset local; no suba imágenes o vídeos privados al repositorio.

## Interpretación

- `BLOCKED`: hay al menos un bloqueo; no iniciar entrenamiento.
- `READY_WITH_WARNINGS`: los bloqueos estructurales pasaron, pero existen advertencias que requieren revisión.
- `READY`: los gates implementados pasaron. No significa que haya datos estadísticamente suficientes ni que el modelo vaya a rendir bien.

Los bloqueos incluyen categorías COCO que no coinciden exactamente con `classes.json`, clases configuradas sin instancias, referencias inválidas, ausencia del checklist (por defecto), filas del checklist no confirmadas visualmente, estados/motivos incoherentes, desacuerdos entre checklist y cajas, checklist incompleto y contaminación entre splits cuando `source_video_id` o `session_id` están presentes en los metadatos de las imágenes COCO.

Por defecto se emite una advertencia si una clase tiene menos de cinco instancias (`--warn-below 5`). Es un umbral operativo configurable, no un mínimo estadístico universal. Use `--warn-below 0` para desactivarlo. `--allow-missing-checklist` permite omitir el checklist deliberadamente, pero reduce la cobertura de control y no debe usarse para certificar una anotación revisada.

## Límites

El informe no reemplaza `validate_dataset_readiness.py`, la auditoría geométrica, el análisis de calidad de fotogramas ni la inspección visual experta. No calcula mAP, no evalúa la representatividad de las sesiones, no prueba duplicados perceptuales entre splits y no certifica que las cajas sean correctas. `READY` solo significa que pasaron los controles estructurales descritos arriba. El dataset real debe permanecer local y ser revisado antes de entrenar.
