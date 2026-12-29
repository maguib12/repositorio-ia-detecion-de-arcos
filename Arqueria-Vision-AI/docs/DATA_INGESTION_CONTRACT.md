# Contrato de adquisición de datos — Arquería Visión Next

Versión: 1.0.0  
Estado: especificación para integración; no implica que el exportador ya esté implementado en Arquería Visión Next.

## Objetivo

Arquería Visión Next captura/importa vídeo, selecciona fotogramas y anota componentes. Este repositorio independiente valida los datos, prepara particiones, entrena, evalúa y exporta ONNX. **El entrenamiento nunca se ejecuta dentro de Arquería Visión Next.**

## Privacidad

- No subir videos originales, fotogramas privados, rostros, nombres reales ni identificadores personales a GitHub público.
- Generar el paquete localmente o transferirlo a almacenamiento privado autorizado.
- Usar seudónimos estables para `archer_id` y `session_id`.
- Registrar autorización y procedencia; permitir excluir sesiones antes de congelar un dataset.
- No incluir tokens, secretos ni URL firmadas en los metadatos.

## Estructura del paquete ZIP

```text
archery-dataset-export/
  export-manifest.json
  dataset-manifest.csv
  classes.json
  archery-component-profiles.json
  images/candidates/<frame_id>.jpg
  annotations/instances_draft.json
  checksums.sha256
```

Los videos fuente no son obligatorios en el ZIP: se conserva su SHA-256 y un ID estable para trazabilidad. Si se deben conservar originales, hacerlo en almacenamiento privado cifrado, separado del repositorio de código.

## export-manifest.json

Campos obligatorios: `schema_version` (`1.0.0`), `export_id` (UUID), `created_at_utc` (ISO-8601 UTC), `app_name`, `app_version`, `source_commit`, `taxonomy_version`, `frame_count`, `annotation_count` y `files` (ruta relativa, tamaño en bytes y SHA-256 de cada archivo de datos).

## dataset-manifest.csv

Cabecera exacta:

```csv
frame_id,source_video_id,session_id,archer_id,frame_index,timestamp_ms,image_path,split,annotation_file,annotation_image_id,review_status,source_sha256,frame_sha256,archery_profile,camera_view
```

Reglas:
1. `frame_id` es único en toda la exportación.
2. `source_video_id` es estable y se deriva del SHA-256 del vídeo, no de su nombre privado.
3. `source_sha256` identifica el vídeo; `frame_sha256` identifica los bytes de la imagen exportada.
4. `session_id` y `archer_id` son seudónimos.
5. `timestamp_ms` es el instante del fotograma en el vídeo original.
6. `image_path` es relativo al paquete y no puede escapar de su raíz.
7. La aplicación exporta siempre `split=quarantine`. El pipeline externo asigna train/val/test agrupando por vídeo/sesión; nunca se divide aleatoriamente por fotograma.
8. `review_status`: `pending`, `reviewed`, `approved` o `rejected`. Solo `approved` puede entrenar.
9. `annotation_file` y `annotation_image_id` deben referenciar la imagen correcta en COCO.
10. `archery_profile`: `recurve` o `compound`. `camera_view`: vista real, por ejemplo `front`, `rear`, `left_side`, `right_side`, `top` o `unknown`.

## Procedencia del video en el paquete Next v2

En el JSON v2 de Arquería Visión Next, cada anotación puede incluir el objeto `sourceVideo` cuando la aplicación ha verificado la secuencia y el registro de video:

```json
{
  "sourceVideo": {
    "id": "sha256:<64-hex-lowercase>",
    "sha256": "<64-hex-lowercase>",
    "mimeType": "video/mp4",
    "size": 123456,
    "durationMs": 12000
  }
}
```

- `id` debe ser exactamente `sha256:` seguido del hash SHA-256 del archivo fuente.
- `sha256` debe contener 64 caracteres hexadecimales.
- `mimeType`, `size` y `durationMs` son metadatos técnicos opcionales; tamaño y duración no pueden ser negativos.
- El video original, su Blob y su ruta local nunca se incluyen en el paquete.
- Si falta la procedencia, el validador emite advertencia y la anotación debe permanecer en cuarentena; no se inventa un ID ni un hash.
- Todas las anotaciones de la misma combinación `sequenceId` + `athleteId` deben usar el mismo hash.

El adaptador Next v2 → COCO traslada `sourceVideo.id` a `images[].source_video_id` y `sourceVideo.sha256` a `images[].source_sha256`. El manifiesto CSV usa las columnas `source_video_id` y `source_sha256` en formato snake_case. Esto permite detectar fuga entre splits por video/sesión sin transportar el video original.

## Anotaciones COCO

`annotations/instances_draft.json` usa COCO Object Detection:
- `images[].id` entero único; `file_name` relativo; `width` y `height` reales.
- Cada imagen conserva como metadatos `frame_id`, `source_video_id`, `session_id`, `archer_id`, `timestamp_ms`, `archery_profile` y `camera_view`.
- `categories` debe coincidir exactamente con la configuración de clases aprobada y específica de la modalidad (`classes.recurvo.next-v2.json` o `classes.compuesto.next-v2.json`); nunca usar la configuración global provisional de 14 clases como sustituto.
- La configuración del modelo conserva IDs internos contiguos desde 0. El conversor Next v2 → COCO asigna `category_id` desde 1, en el mismo orden; el validador de entrenamiento construye explícitamente el mapeo COCO → etiqueta interna. No remapear ni reordenar categorías automáticamente.
- El `profile` de `info`, el `archery_profile` de cada imagen y la columna `archery_profile` del manifiesto deben coincidir con la modalidad de la configuración aprobada (`recurve` o `compound`). No mezclar modalidades en un mismo snapshot.
- Las configuraciones actuales están en estado candidato y no habilitan congelamiento hasta que la revisión del paquete real apruebe explícitamente la taxonomía.
- `annotations[].bbox` usa `[x,y,width,height]` en píxeles de la imagen original, con dimensiones positivas y dentro de los límites.
- `image_id` y `category_id` deben existir en sus colecciones respectivas.
- Los casos dudosos quedan en revisión y no se exportan como aprobados.

El checklist conserva `frame_id`, `profile`, `class_name`, `status`, `reason` y `reviewed`. Estados válidos: `visible`, `occluded`, `out_of_frame`, `not_applicable`. Estados distintos de visible requieren motivo y no llevan caja; visible requiere anotación aprobada.

## Perfiles

- `recurve`: componentes del recurvo; cable, peep sight y D-loop se marcan no aplicables cuando corresponda.
- `compound`: componentes del compuesto, incluidos cables, peep sight y D-loop cuando estén presentes.
- Son plantillas, no verdades universales: la revisión humana determina si cada pieza está visible, oculta, fuera de cuadro o no aplica.

## Flujo externo

Desde `Arqueria-Vision-AI/`, importar el ZIP en un espacio privado y ejecutar las herramientas existentes. Consultar siempre `--help` para confirmar opciones reales:

```bash
python scripts/validate_manifest.py --help
python scripts/validate_coco.py --help
python scripts/reconcile_manifest_coco.py --help
python scripts/check_split_leakage.py --help
python scripts/audit_split_duplicates.py --help
```

Después se ejecutan auditorías de calidad, se asignan particiones por vídeo/sesión, se congela el snapshot y recién entonces se permite entrenar.

Antes de congelar, generar también un informe descriptivo de cobertura y diversidad:

```bash
python scripts/dataset_coverage_report.py --classes configs/classes.recurvo.next-v2.json --manifest dataset-manifest.csv --coco annotations/train.json annotations/val.json annotations/test.json --min-instances 50 --min-images 20 --json-out reports/recurve-coverage.json
```

Usar la configuración y los archivos COCO de una sola modalidad por ejecución. Los umbrales de 50 instancias y 20 imágenes por clase son objetivos internos orientativos, configurables y no constituyen una garantía estadística ni una condición automática de entrenamiento. El informe desglosa instancias, imágenes, sesiones, vídeos, vistas de cámara y perfiles por clase; las clases por debajo de los objetivos se marcan como advertencias, mientras que los enlaces de manifiesto inválidos se reportan como problemas de integridad. Revisar manualmente el informe y la distribución por sesión antes de aprobar un snapshot. No asumir parámetros de CLI no documentados por cada script.

## Responsabilidades

| Arquería Visión Next | Repositorio AI |
|---|---|
| Capturar/importar vídeos | Extraer/recibir fotogramas |
| Seleccionar segmentos y fotogramas | Auditar calidad y duplicados |
| Anotar componentes y checklist | Validar y preparar COCO |
| Exportar ZIP verificable | Asignar splits por vídeo/sesión |
| Mostrar estado de exportación | Entrenar, evaluar y registrar métricas |
| Consumir ONNX aprobado | Exportar y validar ONNX |

## Criterios de aceptación

1. Exportación repetible con hashes verificables.
2. Ningún video/fotograma privado se envía a GitHub público.
3. La app no asigna splits de entrenamiento.
4. Rechazar rutas absolutas/path traversal, hashes incorrectos, IDs duplicados y categorías desconocidas.
5. Mantener trazabilidad vídeo → fotograma → perfil → anotación.
6. Permitir filtrar y evaluar recurvo y compuesto por separado.
7. Bloquear entrenamiento si faltan anotaciones reales aprobadas o existe fuga entre particiones.
8. Publicar ONNX solo junto con clases, configuración de pre/postprocesamiento y reporte de evaluación.

## Estado y siguientes pasos

Este documento fija el contrato y la adaptación de procedencia implementada en las ramas de trabajo de los PR #31 (Arquería Visión Next) y #39 (repositorio AI). Los PR continúan sujetos a CI/revisión y no se consideran desplegados. La existencia del contrato y de las pruebas no demuestra que haya un dataset real aprobado: el recorrido completo debe verificarse con un paquete de prueba autorizado antes de congelar datos o entrenar.
