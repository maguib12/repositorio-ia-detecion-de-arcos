# Validación del contrato del modelo

Antes de exportar un modelo, valide la taxonomía y el contrato:

```bash
python scripts/validate_model_contract.py
```

El modo normal es estricto: rechaza contratos con normalización o espacio de
coordenadas sin resolver. Para comprobar únicamente la estructura de un contrato
que aún está en borrador:

```bash
python scripts/validate_model_contract.py --allow-draft
```

La taxonomía debe tener IDs enteros, únicos, contiguos desde cero, nombres únicos
y nombres de presentación. El contrato exige entrada NCHW RGB float32, dimensiones
positivas, semántica de salida documentada, ONNX Runtime Web y controles de
equivalencia PyTorch/ONNX.

**Importante:** la configuración actual sigue siendo un borrador. No se debe
inventar normalización, letterbox, media/desviación ni decodificación de salida.
Estos detalles se completarán al fijar el commit, configuración y checkpoint
concretos de RT-DETRv2 y comprobar su exportador real.
