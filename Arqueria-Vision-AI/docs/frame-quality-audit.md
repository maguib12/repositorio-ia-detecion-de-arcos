# Auditoría de calidad de fotogramas candidatos

## Dependencias

```bash
pip install opencv-python-headless numpy
```

## Ejecución

Desde `Arqueria-Vision-AI`:

```bash
python scripts/audit_frame_quality.py \
  --manifest /ruta/dataset/dataset-manifest.csv \
  --dataset-root /ruta/dataset \
  --blur-threshold 80 \
  --near-duplicate-distance 4 \
  --json-out /ruta/dataset/reports/frame-quality.json
```

## Indicadores

- Nitidez aproximada mediante varianza del Laplaciano.
- Brillo medio y fracción de píxeles muy oscuros o muy claros.
- Hash perceptual difference-hash (dHash) para proponer pares visualmente similares.
- Dimensiones de cada fotograma.

Los umbrales son heurísticos iniciales, no criterios universales. Deben calibrarse sobre videos reales de arquería, iluminación y cámaras utilizadas. Los pares dHash son candidatos para revisión y no duplicados confirmados.

## No automatiza decisiones

El informe no borra imágenes, no cambia el estado de revisión, no aprueba anotaciones y no asigna splits. Cada fotograma conserva la marca `visual_review_required`. Esta herramienta tampoco puede determinar si el arco está completo o si una cuerda, pala u otro componente está dentro de la imagen; eso requiere una revisión visual o un detector entrenado y validado.
