# Reconciliación de taxonomía: Vision Next ↔ detector

Estado: revisión de taxonomía actualizada el 2026-12-28. El adaptador de PR #39 ya convierte los paquetes de Next conservando las clases nativas por modalidad; esto no significa que la taxonomía final del modelo esté aprobada ni que se pueda entrenar.

## Hallazgo comprobado

El módulo `src/equipment-annotation-dataset.js` de Arquería Visión Next define 16 clases para recurvo y 24 para compuesto. La taxonomía `Arqueria-Vision-AI/configs/classes.json` define 14 clases globales. Por tanto, **no son compatibles directamente** con una única lista global de 14 clases. El adaptador de intercambio conserva ahora la lista exacta de Next (16/24) en COCO por modalidad. Sigue pendiente definir la taxonomía de producción y la correspondencia exacta con los IDs/configuración del modelo.

Además, el esquema de Next usa cajas normalizadas `x1,y1,x2,y2` y keypoints por objeto. El detector RT-DETRv2 con COCO necesita cajas `[x,y,width,height]` en píxeles para la imagen de entrenamiento. La conversión requiere dimensiones originales y una transformación explícita; los keypoints deben conservarse aparte porque la detección de cajas no los aprende por sí sola.

## Clases de Next observadas

- Recurvo (16): `string`, `upperLimb`, `lowerLimb`, `riser`, `grip`, `arrow`, `arrowRest`, `nockingPoint`, `stabilizer`, `longStabilizer`, `sideStabilizer`, `sight`, `clicker`, `plunger`, `fingerTab`, `stringServing`.
- Compuesto (24): `string`, `upperLimb`, `lowerLimb`, `riser`, `grip`, `arrow`, `arrowRest`, `nockingPoint`, `stabilizer`, `longStabilizer`, `sideStabilizer`, `upperCable`, `lowerCable`, `upperCam`, `lowerCam`, `sight`, `peepSight`, `dLoop`, `releaseAid`, `cableGuard`, `cableSlide`, `idlerWheel`, `limbBolt`, `stringServing`.

## Configuraciones candidatas separadas (Next v2)

Se añadieron dos archivos de configuración que conservan el orden y los nombres exactos de las clases del exportador Next v2:

- `configs/classes.recurvo.next-v2.json`: 16 clases, IDs internos contiguos 0–15.
- `configs/classes.compuesto.next-v2.json`: 24 clases, IDs internos contiguos 0–23.

Ambas configuraciones están marcadas `candidate_pending_real_package_validation`. Son candidatas de taxonomía, no configuraciones aprobadas de entrenamiento. El conversor COCO asigna IDs de categoría desde 1, por lo que el snapshot compara cada categoría COCO con el ID de configuración + 1 y exige igualdad exacta de nombres y orden.

El congelamiento del snapshot ahora exige `status: approved` en el archivo de clases. No se debe cambiar el estado de estas configuraciones hasta validar un paquete real autorizado, inspeccionar etiquetas y confirmar que el orden coincide con el mapping del modelo. La configuración global de 14 clases permanece intacta y no se debe usar para estos paquetes detallados.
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

## Estado de integración y bloqueo de entrenamiento

- **Conversión estructural:** implementada en la rama de trabajo del PR #39. El conversor lee la lista de clases del paquete validado y crea categorías COCO por modalidad, sin colapsar clases de Next.
- **Intercambio real:** pendiente de validación con un paquete autorizado generado por la app. CI solo comprueba código y fixtures sintéticos.
- **Modelo de producción:** bloqueado hasta definir una configuración de clases por modalidad, IDs contiguos, preprocesamiento y mapping versionado. La configuración global de 14 clases no debe reutilizarse como si coincidiera con las listas de 16/24.
- **Entrenamiento:** no iniciado con datos reales. No congelar snapshot ni exportar ONNX hasta validar privacidad, procedencia, etiquetas, splits por vídeo/sesión y evaluación independiente.

La conversión de intercambio no exige fusionar clases: la decisión sobre el modelo sí exige aprobar explícitamente si será un detector detallado por modalidad o un modelo general con pérdida documentada de detalle.
