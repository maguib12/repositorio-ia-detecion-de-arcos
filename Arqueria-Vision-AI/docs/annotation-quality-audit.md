# Auditoría de calidad de anotaciones

Ejecuta sobre un borrador COCO exportado:

```bash
python scripts/audit_annotation_quality.py \
  --annotations /ruta/dataset/archery-annotations-draft.json \
  --output reports/annotation-quality.json
```

El informe resume cantidad de imágenes y anotaciones, cobertura de fotogramas (incluye imágenes sin ninguna caja), conteo por categoría y advertencias geométricas:

- **very_small_box**: caja con área inferior al 0,05 % del área de la imagen por defecto.
- **high_overlap_same_class**: dos cajas de la misma categoría con IoU de 0,90 o superior.
- **high_overlap_different_classes**: dos categorías distintas con IoU de 0,90 o superior.

Los umbrales se pueden ajustar con `--min-area-fraction` y `--overlap-iou`. El script no modifica datos ni decide automáticamente si una anotación es correcta. Una superposición puede ser legítima; una imagen sin cajas puede no contener componentes visibles. Las alertas son una cola de revisión humana.

**Limitación importante:** no se puede determinar qué componente falta solo con el COCO actual. Para auditar omisiones por fotograma hace falta definir una lista de componentes esperados según tipo de arco, ángulo y visibilidad, y registrar explícitamente “no visible/no aplica”. Esta fase no inventa esas etiquetas.
