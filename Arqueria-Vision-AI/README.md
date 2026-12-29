# Arquería Visión AI

Repositorio independiente para preparar datos, entrenar, evaluar y exportar modelos de visión artificial para Arquería Visión Next.

## Primer objetivo

Entrenar un detector de componentes del arco con **RT-DETRv2 (PyTorch)** y exportar un modelo ONNX validado. La aplicación principal solo recibirá el modelo de producción, sus etiquetas y metadatos.

## Principios

- No subir videos privados ni datos personales al repositorio.
- Mantener separados los conjuntos de entrenamiento, validación y prueba por sesión/video de origen.
- No considerar fotogramas casi idénticos como evidencia independiente.
- Medir resultados por clase; no declarar el modelo listo solo por completar épocas.
- Registrar versión del código, dataset, pesos, configuración y exportación.
- Conservar el preprocesamiento y postprocesamiento exactos al comparar PyTorch con ONNX.

## Estructura

```text
datasets/
  raw/                 # No versionar videos privados
  images/
  annotations/
  splits/
configs/
notebooks/
src/data/
src/evaluation/
src/export/
models/checkpoints/    # No versionar checkpoints grandes
models/onnx/           # Solo modelos aprobados/versionados
reports/
tests/
```

## Modelo inicial

Implementación de referencia: https://github.com/lyuwenyu/RT-DETR

Se usará la rama RT-DETRv2 PyTorch. Antes de ejecutar entrenamiento, se debe fijar un commit/tag concreto del repositorio upstream y revisar sus dependencias/licencia. No se debe instalar una versión flotante `main` para un entrenamiento reproducible.

## Flujo de trabajo

1. Exportar anotaciones desde Arquería Visión Next.
2. Convertirlas a COCO y validar imágenes, cajas, categorías y archivos.
3. Validar la trazabilidad del manifiesto: SHA-256 completo del vídeo, identidad única vídeo/hash, pares vídeo/fotograma únicos y rutas de imagen sin reutilización.
4. Separar train/val/test por video o sesión, no aleatoriamente por fotograma.
5. Inspeccionar visualmente una muestra de cada clase.
6. Entrenar RT-DETRv2 con pesos preentrenados.
7. Evaluar mAP50, mAP50-95, precision y recall por clase.
8. Revisar falsos positivos/negativos, especialmente en piezas pequeñas.
9. Exportar ONNX con el exportador correspondiente a la configuración/checkpoint.
10. Comparar salidas PyTorch y ONNX sobre un conjunto fijo.
11. Publicar únicamente el artefacto aprobado para la aplicación.

## Clases iniciales

Ver `configs/classes.json` para la propuesta global histórica de 14 clases. Para el contrato detallado de Arquería Visión Next v2 se añadieron `configs/classes.recurvo.next-v2.json` (16 clases) y `configs/classes.compuesto.next-v2.json` (24 clases). Ambas permanecen como candidatas hasta validar un paquete real y aprobar formalmente la taxonomía; el congelamiento del dataset exige `status: approved` y correspondencia exacta con COCO.

## Datos

No subir aquí videos originales, rostros, nombres de arqueros ni material privado. Usar identificadores seudónimos para sesiones y arqueros. Los datos se almacenarán de forma privada y con autorización.

## Estado

- [x] Definición de arquitectura del repositorio.
- [x] Taxonomía inicial propuesta.
- [x] Especificación inicial de exportación.
- [ ] Crear repositorio privado en GitHub.
- [ ] Importar y validar anotaciones existentes.
- [ ] Entrenar primera línea base.
- [ ] Evaluar y exportar ONNX.
- [ ] Integrar modelo en Arquería Visión Next.

## Conciliación manifiesto–COCO

Después de validar el manifiesto, se puede comprobar que cada fila anotada apunta al registro de imagen correcto dentro del COCO:

```bash
python scripts/reconcile_manifest_coco.py \
  --manifest datasets/manifest.csv \
  --root datasets \
  --check-files \
  --json-out reports/manifest-coco-reconciliation.json
```

El control verifica que el `annotation_file` pueda leerse, que `annotation_image_id` exista y que el `file_name` COCO resuelva al mismo archivo que `image_path` en el manifiesto. También informa imágenes COCO sin referencia desde el manifiesto. Las filas `quarantine` pueden permanecer sin anotación.

La comparación SHA-256 del fotograma solo se realiza si el manifiesto y el registro COCO contienen ambos el hash. Una correspondencia estructural no certifica que las cajas estén visualmente bien dibujadas; se mantiene la revisión visual como control separado.

## Duplicados entre particiones

Para detectar fotogramas repetidos o visualmente muy parecidos entre `train`, `val` y `test`:

```bash
python scripts/audit_split_duplicates.py \
  --manifest datasets/manifest.csv \
  --dataset-root datasets \
  --distance-threshold 4 \
  --json-out reports/cross-split-duplicates.json
```

El informe separa coincidencias SHA-256 exactas de candidatos perceptuales dHash. Solo compara pares que pertenecen a particiones distintas; los registros `quarantine` quedan fuera. Un candidato perceptual requiere revisión manual y no provoca eliminación ni reasignación automática. Ejecutar además `check_split_leakage.py` para verificar que un mismo vídeo o sesión no esté distribuido entre particiones.

### Cobertura completa de perfil por fotograma

El validador de checklist puede detectar también fotogramas/perfiles que no tienen ninguna fila en el CSV, siempre que se proporcione un inventario externo de pares esperados:

```bash
python scripts/validate_frame_checklist.py \
  --checklist datasets/component-checklist.csv \
  --coco datasets/annotations/train.json \
  --profiles configs/archery-component-profiles.json \
  --classes configs/classes.json \
  --expected-frame-profiles datasets/expected-frame-profiles.csv \
  --output reports/checklist-validation.json
```

El archivo `expected-frame-profiles.csv` debe contener las columnas `frame_id,profile` y una fila por cada fotograma/perfil que deba revisarse. Así se detectan tanto pares completamente ausentes como pares inesperados. Sin ese inventario externo, el validador solo puede exigir componentes faltantes dentro de pares frame/perfil que ya aparecen al menos una vez en el checklist.

## Resumen consolidado de calidad del dataset

Cuando se hayan generado los informes individuales, se pueden combinar en un resumen único sin repetir ni alterar las auditorías originales:

```bash
python scripts/dataset_quality_summary.py \
  --readiness reports/training-readiness.json \
  --annotation-quality reports/annotation-quality.json \
  --frame-quality reports/frame-quality.json \
  --reconciliation reports/manifest-coco-reconciliation.json \
  --split-duplicates reports/cross-split-duplicates.json \
  --split-leakage reports/recurvo-split-leakage.json \
  --checklist reports/checklist-validation.json \
  --json-out reports/dataset-quality-summary.json
```

Los informes son opcionales para permitir ejecuciones parciales, pero un control omitido se marca como no verificado cuando corresponde. Una discrepancia manifiesto–COCO, fuga de vídeo/sesión, duplicados exactos entre particiones o errores del checklist bloquean el estado consolidado. Los candidatos perceptuales, avisos geométricos y señales de desenfoque/exposición quedan como advertencias para revisión. El estado READY no certifica la corrección visual de las cajas ni sustituye la revisión experta.

## Congelar snapshot reproducible antes de entrenar

Después de aprobar y validar las particiones, genera una huella inmutable del manifiesto, las imágenes, los COCO y los contratos/configuraciones:

```bash
python scripts/freeze_training_snapshot.py \
  --root . \
  --manifest datasets/manifest.csv \
  --classes configs/classes.json \
  --profiles configs/archery-component-profiles.json \
  --export-contract configs/export-contract.json \
  --split-coco train=datasets/annotations/instances_train.json \
  --split-coco val=datasets/annotations/instances_val.json \
  --json-out reports/training-snapshot.json
```

El gate exige filas aprobadas, rutas existentes y seguras, correspondencia manifiesto–COCO, cobertura completa de imágenes COCO y separación por vídeo/sesión. Calcula SHA-256 de cada imagen, de los COCO, del manifiesto y de las configuraciones. No copia vídeos ni imágenes y no sustituye la inspección visual de las anotaciones. Ejecutarlo antes de cada entrenamiento y conservar el JSON junto al registro de configuración y métricas.

## Contrato de taxonomía y perfiles

El informe de preparación también valida la coherencia entre `configs/classes.json`, `configs/archery-component-profiles.json` y las categorías de cada partición COCO:

- Los IDs de clase deben ser enteros (no booleanos), únicos; los nombres deben ser no vacíos y únicos.
- Cada perfil debe declarar componentes válidos, sin clases desconocidas ni repetidas, y con requisito `visible_or_explain`, `optional` o `not_applicable`.
- Cada COCO debe tener exactamente las categorías configuradas, sin IDs ni nombres duplicados y sin categorías mal formadas.
- No se remapean IDs por posición ni se corrigen automáticamente nombres: cualquier diferencia bloquea el informe para evitar entrenar con etiquetas ambiguas.

Esta validación comprueba la consistencia estructural del contrato; no demuestra que la taxonomía sea biomecánicamente completa ni que las anotaciones reales sean correctas. La taxonomía inicial sigue pendiente de aprobación experta y conciliación con los datos reales.
## Asignación determinista de particiones por video

El conversor genera un manifiesto en `quarantine`. Para crear particiones de entrenamiento, validación y prueba, primero separar recurvo y compuesto y ejecutar el asignador por perfil:

```bash
python scripts/assign_video_splits.py \
  --input datasets/recurvo/dataset-manifest.csv \
  --output datasets/recurvo/dataset-manifest-split.csv \
  --profile recurve

python scripts/assign_video_splits.py \
  --input datasets/compuesto/dataset-manifest.csv \
  --output datasets/compuesto/dataset-manifest-split.csv \
  --profile compound
```

El asignador exige SHA-256 válido y coincidente con `source_video_id` en todas las filas, requiere al menos tres grupos independientes y mantiene unidos tanto los fotogramas del mismo video como todos los videos que comparten `session_id`. Usa componentes conectados para que una relación compartida de video o sesión no pueda cruzar particiones. La asignación es determinista y escribe un archivo nuevo; no modifica el manifiesto de entrada. Los registros sin procedencia verificada se rechazan y deben permanecer en cuarentena para revisión. Con pocos videos, las proporciones pueden diferir de 70/15/15; no se debe interpretar una partición pequeña como evaluación estadísticamente suficiente. Ejecutar después la auditoría de vídeo/sesión y la de duplicados entre particiones:

```bash
python scripts/check_split_leakage.py \
  --manifest datasets/recurvo/dataset-manifest-split.csv \
  --json-out reports/recurvo-split-leakage.json

python scripts/check_split_leakage.py \
  --manifest datasets/compuesto/dataset-manifest-split.csv \
  --json-out reports/compuesto-split-leakage.json
```

El checker revisa ambos campos (`source_video_id` y `session_id`) por defecto. El informe JSON se puede entregar al resumen consolidado mediante `--split-leakage`; cualquier grupo que cruce particiones bloquea la preparación.
