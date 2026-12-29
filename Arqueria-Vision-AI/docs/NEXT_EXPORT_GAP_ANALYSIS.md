# Brecha de integración: exportación de Arquería Visión Next

Fecha de actualización: 2026-12-28  
Ramas de trabajo: PR #31 de Arquería Visión Next y PR #39 de este repositorio.

## Estado actual

La brecha de formato que existía en la revisión inicial se ha cubierto parcialmente en las ramas de trabajo:

1. Next genera un paquete JSON v2 con anotaciones aprobadas, imágenes embebidas como Base64 y procedencia de vídeo cuando se verifica la coincidencia de atleta, secuencia y SHA-256.
2. El repositorio AI valida el paquete Next v2 y lo convierte a un ZIP de borrador con imágenes binarias, COCO Object Detection, keypoints auxiliares, manifiesto CSV y reporte de conversión.
3. La exportación se mantiene en cuarentena. La aplicación no asigna train/val/test.
4. El pipeline externo agrupa por vídeo/sesión para asignar particiones y dispone de validaciones de fuga, duplicados, calidad y congelación de snapshot.

Los PR #31 y #39 han pasado sus ejecuciones CI en los heads documentados en los PR. Siguen abiertos; no se consideran fusionados ni desplegados.

## Lo que ya cubre el adaptador

- Conversión de cajas normalizadas `x1,y1,x2,y2` a COCO `[x,y,width,height]` en píxeles.
- Extracción de imágenes JPEG/PNG/WebP desde data URLs y hash SHA-256 de los bytes de imagen.
- Preservación de keypoints como datos auxiliares.
- Traslado de procedencia del vídeo fuente, ID `sha256:<digest>` y hash, cuando está disponible y verificada en Next.
- Manifiesto con campos de contrato, referencia al archivo COCO y al ID de imagen, perfil y vista normalizados.
- Separación de recurvo y compuesto, conservando las listas de clases nativas de cada modalidad.
- Rechazo de activos reutilizados con dimensiones inconsistentes y validación estructural del paquete.

## Límites que siguen abiertos

- No se ha validado un paquete real exportado desde la aplicación con vídeos y anotaciones autorizados.
- No se ha verificado visualmente que cada fotograma exportado corresponde a la anotación, ni que la selección temporal representa correctamente la fase del disparo.
- Los registros sin SHA-256 de vídeo verificable quedan sin procedencia y no deben pasar a entrenamiento.
- La conversión a COCO no valida la calidad semántica de las cajas ni de los keypoints.
- La taxonomía nativa Next contiene 16 clases de recurvo y 24 de compuesto. El archivo global de clases del detector sigue siendo una taxonomía distinta; debe definirse y aprobarse un contrato de modelo por modalidad antes de entrenar. No se deben fusionar clases automáticamente.
- La asignación de splits es determinista por grupos de vídeo/sesión; debe auditarse la distribución resultante y comprobarse que existen suficientes grupos independientes.
- No se ha congelado un snapshot real ni ejecutado entrenamiento V3/ONNX.

## Criterios para desbloquear entrenamiento

1. Exportar un paquete real desde Next con imágenes y anotaciones aprobadas.
2. Validar el JSON y convertirlo a ZIP/COCO en un entorno privado.
3. Revisar muestras visuales de cada clase y vista, incluyendo objetos pequeños y ocluidos.
4. Confirmar hashes, secuencia, atleta seudonimizado, timestamps y relación vídeo → fotograma → anotación.
5. Aprobar la taxonomía exacta por modalidad y su mapping de IDs a COCO/modelo.
6. Asignar train/val/test por grupos de vídeo/sesión y ejecutar auditorías de fuga, duplicados y balance.
7. Congelar snapshot con checksums y registrar el origen, versión de taxonomía y configuración.
8. Solo entonces entrenar, evaluar en conjunto independiente y exportar ONNX.

Este documento no afirma que exista ya un dataset real listo. CI verifica el código y fixtures sintéticos; no sustituye la validación con datos autorizados.
