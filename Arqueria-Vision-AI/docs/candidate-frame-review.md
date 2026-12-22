# Galería local de triaje de fotogramas

Genera una galería HTML local para revisar visualmente los candidatos en cuarentena. Combina miniaturas, datos del manifiesto e indicadores del informe de calidad.

## Uso

Primero generar el informe:

```bash
python scripts/audit_frame_quality.py --manifest /ruta/dataset/dataset-manifest.csv --dataset-root /ruta/dataset --json-out /ruta/dataset/reports/frame-quality.json
```

Después crear la galería:

```bash
python scripts/review_candidate_frames.py \
  --manifest /ruta/dataset/dataset-manifest.csv \
  --dataset-root /ruta/dataset \
  --quality-report /ruta/dataset/reports/frame-quality.json \
  --output /ruta/dataset/reports/frame-triage.html
```

En la galería se puede marcar cada fotograma como `keep`, `reject`, `needs_crop_review` o `uncertain`. El botón exporta un CSV independiente. No modifica el manifiesto, no cambia la cuarentena, no crea anotaciones ni aprueba datos.

La selección `keep` significa únicamente que el fotograma merece pasar a la etapa de anotación; no confirma que sus componentes estén correctamente etiquetados ni que el encuadre sea biomecánicamente útil. Abrir el HTML en el equipo donde residen las imágenes mantiene el dataset local.
