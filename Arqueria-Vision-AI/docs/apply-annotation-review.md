# Consolidación de revisión de anotaciones

La galería `scripts/review_annotations.py` exporta un CSV con las columnas
`annotation_id,image_id,file_name,category,status`. Después de revisar visualmente
las cajas, aplique las decisiones al COCO original:

```bash
python scripts/apply_annotation_review.py \
  --coco data/instances.json \
  --review-csv reports/annotation-review.csv \
  --clean-output reports/clean-coco.json \
  --pending-output reports/review-pending.csv \
  --summary-output reports/review-summary.json
```

## Política de inclusión

- `correcta`: se conserva sin modificar la anotación original.
- `corregir`: se excluye del COCO limpio y queda en el CSV pendiente de intervención manual.
- `descartar`: se excluye del COCO limpio y queda registrado.
- `pendiente` o sin fila en el CSV: se excluye y se registra como pendiente.

El script conserva intactas las listas `images` y `categories`; no cambia cajas ni
corrige geometrías automáticamente. Nunca sobrescribe el COCO fuente. Rechaza IDs
duplicados en COCO o CSV, estados desconocidos, referencias a anotaciones inexistentes
y discrepancias de imagen o categoría en el CSV.

La galería mantiene los estados en memoria del navegador. Exporte el CSV antes de
cerrarla; de lo contrario, las decisiones no quedan guardadas. Las rutas de imagen
de la galería son locales al equipo donde se generó el HTML.

Este proceso no se ha ejecutado sobre un dataset real del proyecto. La validación
automatizada usa únicamente datos sintéticos de prueba.
