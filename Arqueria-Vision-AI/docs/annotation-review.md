# Revisión visual de anotaciones

Genera una galería HTML local con las imágenes originales y las cajas COCO superpuestas. Permite marcar cada anotación como pendiente, correcta, corregir o descartar y exportar el estado de revisión a CSV desde el navegador.

Desde `Arqueria-Vision-AI`:

```bash
python scripts/review_annotations.py \
  --coco /datos/annotations/train.json \
  --image-root /datos/images \
  --output reports/revision-train.html
```

Abre el archivo HTML generado en un navegador con acceso a las rutas de imágenes originales. El HTML usa URLs locales de archivo; mueve el informe junto con el dataset o conserva las rutas absolutas accesibles en el mismo equipo.

La herramienta advierte sobre cajas inválidas, dimensiones no positivas, cajas fuera de los límites y relaciones de aspecto extremas. Son heurísticas para priorizar la inspección, no decisiones automáticas sobre la etiqueta. El CSV exportado registra el estado de revisión por anotación; no modifica el COCO original.
