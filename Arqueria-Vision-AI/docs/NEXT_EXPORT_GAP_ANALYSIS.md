# Brecha de integración: exportación actual de Arquería Visión Next

Fecha de revisión: 2026-12-22
Rama revisada de Next: `main`
Archivo revisado: `src/equipment-annotation-dataset.js`

## Resultado

La exportación actual de Next **no cumple todavía** el contrato ZIP/CSV/COCO definido en `DATA_INGESTION_CONTRACT.md`. No debe conectarse directamente al entrenamiento ni presentarse como un dataset COCO listo.

## Evidencia del formato actual

La función `buildEquipmentTrainingExport(annotations, { bow, partition })`:
- genera JSON con `format=arqueria-vision-equipment-annotations` y `formatVersion=2`;
- recibe una partición `train | validation | test` y declara `splitUnit=athlete`;
- incluye solo anotaciones aprobadas;
- conserva las clases por modalidad y las cajas normalizadas `x1,y1,x2,y2`;
- no incluye los bytes de imagen en esa exportación base.

La función `buildEquipmentTrainingPackage(...)` añade un arreglo `assets` con imágenes como data URLs Base64 y registra los activos faltantes. Esto no equivale a un ZIP con archivos JPG y anotaciones COCO.

Las anotaciones contienen `athleteId`, `sequenceId`, `frameIndex`, `timestampMs`, `view`, dimensiones de imagen, objetos y keypoints. No se observa en el esquema revisado un SHA-256 del vídeo fuente ni del fotograma, ni un `source_video_id` estable derivado de esos bytes.

## Diferencias que bloquean el entrenamiento

| Campo / regla | Next actual | Contrato AI |
|---|---|---|
| Contenedor | JSON con assets Base64 | ZIP con imágenes como archivos |
| Anotación | Objetos propios de Next | COCO Object Detection |
| Caja | `x1,y1,x2,y2` normalizados | `x,y,width,height` en píxeles |
| Partición | `train/validation/test` seleccionada en Next | Next debe emitir `quarantine`; AI asigna splits |
| Agrupación | `splitUnit=athlete` | Por vídeo/sesión; evitar fuga |
| Procedencia | `sequenceId`, IDs y timestamp | IDs estables + SHA-256 de fuente y fotograma |
| Modalidad | `recurvo/compuesto` | `recurve/compound` |
| Vista | `lateral-left/lateral-right/frontal/superior` | Normalización a valores documentados |

## Decisión técnica

1. Mantener el JSON actual como formato interno/legado, sin modificar su significado de manera silenciosa.
2. Crear un exportador nuevo y versionado desde Next que emita ZIP/CSV/COCO según el contrato; exportar siempre a cuarentena.
3. Derivar o adjuntar un identificador de vídeo fuente verificable y calcular SHA-256 sobre el vídeo y cada imagen exportada. No inventar hashes ni inferir procedencia desde nombres.
4. Convertir cada caja normalizada a píxeles usando las dimensiones reales: `x=x1*W`, `y=y1*H`, `width=(x2-x1)*W`, `height=(y2-y1)*H`.
5. Mantener keypoints como metadatos/anotaciones auxiliares: el detector de cajas no los aprende automáticamente.
6. Convertir `recurvo/compuesto` y vistas mediante un mapa explícito y versionado, no con sustituciones implícitas.
7. La asignación train/val/test debe ejecutarse fuera de Next, agrupando por fuente/sesión y documentando la política para atletas que aparecen en múltiples sesiones.

## Estado de validación

- Revisión estática del código fuente: realizada.
- Prueba de exportación real con datos: no realizada.
- Conversión a COCO: no implementada.
- ZIP de intercambio real: no generado.
- Entrenamiento y ONNX: no iniciados.

Este documento describe una brecha comprobada en el código revisado; no afirma que la integración esté terminada.
