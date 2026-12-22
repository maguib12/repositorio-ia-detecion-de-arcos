# Reconciliación de taxonomía: Vision Next ↔ detector

Estado: análisis estático de los archivos en las ramas `main` consultadas el 2026-12-22. No autoriza todavía conversión ni entrenamiento.

## Hallazgo comprobado

El módulo `src/equipment-annotation-dataset.js` de Arquería Visión Next define 16 clases para recurvo y 24 para compuesto. La taxonomía `Arqueria-Vision-AI/configs/classes.json` define 14 clases globales. Por tanto, **no son compatibles directamente**: no se debe asumir que basta con cambiar `num_classes` o renombrar etiquetas.

Además, el esquema de Next usa cajas normalizadas `x1,y1,x2,y2` y keypoints por objeto. El detector RT-DETRv2 con COCO necesita cajas `[x,y,width,height]` en píxeles para la imagen de entrenamiento. La conversión requiere dimensiones originales y una transformación explícita; los keypoints deben conservarse aparte porque la detección de cajas no los aprende por sí sola.

## Clases de Next observadas

- Recurvo (16): `string`, `upperLimb`, `lowerLimb`, `riser`, `grip`, `arrow`, `arrowRest`, `nockingPoint`, `stabilizer`, `longStabilizer`, `sideStabilizer`, `sight`, `clicker`, `plunger`, `fingerTab`, `stringServing`.
- Compuesto (24): `string`, `upperLimb`, `lowerLimb`, `riser`, `grip`, `arrow`, `arrowRest`, `nockingPoint`, `stabilizer`, `longStabilizer`, `sideStabilizer`, `upperCable`, `lowerCable`, `upperCam`, `lowerCam`, `sight`, `peepSight`, `dLoop`, `releaseAid`, `cableGuard`, `cableSlide`, `idlerWheel`, `limbBolt`, `stringServing`.

## Taxonomía actual del detector (14)

`bow`, `upper_limb`, `lower_limb`, `string`, `cable`, `riser`, `sight`, `arrow`, `rest`, `stabilizer`, `clicker`, `plunger`, `peep_sight`, `d_loop`.

## Tabla de correspondencia preliminar

| Clase Next | Clase detector candidata | Decisión |
|---|---|---|
| `upperLimb` | `upper_limb` | Alias posible; validar geometría/etiquetas |
| `lowerLimb` | `lower_limb` | Alias posible; validar geometría/etiquetas |
| `string` | `string` | Coincidencia nominal; validar definición |
| `riser` | `riser` | Coincidencia nominal |
| `sight` | `sight` | Coincidencia nominal |
| `arrow` | `arrow` | Coincidencia nominal |
| `clicker` | `clicker` | Coincidencia nominal |
| `plunger` | `plunger` | Coincidencia nominal |
| `peepSight` | `peep_sight` | Alias posible |
| `dLoop` | `d_loop` | Alias posible |
| `arrowRest` | `rest` | Candidato; confirmar si incluye el mismo concepto |
| `upperCable`, `lowerCable` | `cable` | No fusionar sin decidir si perder distinción es aceptable |
| `grip`, `nockingPoint`, `stabilizer` variantes, `fingerTab`, `stringServing`, `upperCam`, `lowerCam`, `releaseAid`, `cableGuard`, `cableSlide`, `idlerWheel`, `limbBolt` | ninguna exacta | Requieren clase nueva o exclusión explícita, nunca descarte silencioso |
| objeto `bow` | `bow` | La lista de clases de Next no contiene una clase explícita equivalente en el módulo inspeccionado |

Esta tabla es una guía para revisión, no un mapping de producción. Las clases de Next que representan subcomponentes diferentes no se deben fusionar automáticamente.

## Decisión técnica recomendada

Mantener la taxonomía detallada de Next como fuente canónica de anotación y definir un mapping versionado y explícito por modelo. Hay dos rutas:

1. **Detector detallado**: entrenar con todas las clases compatibles de cada modalidad, usando modelos separados recurvo/compuesto. Requiere ampliar `classes.json`, actualizar `num_classes` y preparar anotaciones COCO por perfil.
2. **Detector general**: conservar las 14 clases globales y mapear únicamente clases aprobadas. Se perderá detalle (por ejemplo cable superior/inferior); no es adecuado si Next necesita localizar cada componente por separado.

Recomendación: ruta 1 para el objetivo de identificación precisa. Considerar un detector compartido solo si la evaluación demuestra que la separación por modalidad no aporta beneficio.

## Requisitos para el adaptador de exportación

1. Preservar IDs de anotación, `athleteId`, `sequenceId`, `frameIndex`, `timestampMs`, `view`, modalidad y versión de protocolo.
2. Convertir cajas normalizadas: `x=x1*W`, `y=y1*H`, `width=(x2-x1)*W`, `height=(y2-y1)*H`; validar límites y dimensiones.
3. Convertir nombres de vista de Next: `lateral-left`, `lateral-right`, `frontal`, `superior` a valores normalizados del contrato sin perder el original.
4. Exportar keypoints como anotaciones auxiliares; no convertirlos en cajas ni afirmar que el detector de objetos los aprenderá.
5. Extraer `assetDataUrl` a archivos binarios, verificar MIME, dimensiones y SHA-256; nunca entrenar con imágenes faltantes.
6. Mantener `review.status=approved` como condición obligatoria.
7. No exportar IDs personales en claro; reemplazar `athleteId` y `annotatorId` por seudónimos antes de transferir.
8. No asignar splits por fotograma. Resolver train/validation/test agrupando atletas y sesiones para evitar fuga.
9. Mantener la información de partición fuera de la app o asignarla en el pipeline externo.
10. Auditar duplicados, distribución por clase, diversidad de cámaras y desbalance antes de entrenar.

## Bloqueo actual

No iniciar entrenamiento ni convertir datos reales hasta:
- decidir si se adopta detector detallado por modalidad;
- aprobar mapping y versión de taxonomía;
- inspeccionar un paquete real de exportación de Next;
- validar privacidad y permisos del material;
- comprobar que los archivos de imagen se exportan completos y que las anotaciones apuntan a esos archivos.
