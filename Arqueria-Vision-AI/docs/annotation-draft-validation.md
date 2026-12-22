# Validación de borradores COCO

El anotador local exporta un borrador independiente. Antes de usarlo como parte del dataset, ejecutar:

```bash
python scripts/validate_annotation_draft.py \
  --annotations /ruta/dataset/archery-annotations-draft.json \
  --images /ruta/dataset \
  --classes configs/classes.json
```

La herramienta verifica IDs únicos, referencias de imagen y categoría, dimensiones positivas, rutas dentro del directorio de imágenes, existencia de archivos, procedencia de cada fotograma, cajas COCO finitas y positivas, límites de imagen, área y `iscrowd`. Con `--classes` exige coincidencia exacta entre IDs/nombres de categorías y la taxonomía configurada.

No modifica el borrador ni el dataset. Un resultado válido solo certifica integridad estructural; no confirma que las cajas estén bien dibujadas, que la clase visual sea correcta o que la taxonomía sea adecuada para todos los tipos de arco. La revisión humana sigue siendo obligatoria.
