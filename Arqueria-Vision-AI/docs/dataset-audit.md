# Auditoría de cobertura del dataset

El auditor compara las categorías de uno o más archivos COCO con la taxonomía versionada en \`configs/classes.json\`. Informa instancias e imágenes por clase (incluye clases con cero instancias), imágenes sin anotaciones, categorías no reconocidas y enlaces del manifiesto que no encuentran su imagen COCO.

Desde \`Arqueria-Vision-AI\`:

\`\`\`bash
python scripts/audit_dataset.py \
  --classes configs/classes.json \
  --root /ruta/al/dataset \
  --coco annotations/train.json annotations/val.json annotations/test.json \
  --manifest /ruta/al/dataset/dataset-manifest.csv \
  --json-out reports/dataset-audit.json \
  --csv-out reports/class-coverage.csv
\`\`\`

Las rutas COCO relativas se resuelven desde \`--root\`; las rutas absolutas también se aceptan. El manifiesto se vincula usando exactamente \`annotation_file\` y \`annotation_image_id\`. El código de salida es distinto de cero si encuentra diferencias de taxonomía o enlaces no resueltos.

**Límite importante:** este informe mide cobertura y consistencia estructural; no determina si las cajas están bien dibujadas, si las etiquetas son semánticamente correctas ni si hay calidad visual suficiente. Eso requiere inspección visual de muestras y revisión humana. No entrena modelos ni necesita cargar imágenes en memoria.
