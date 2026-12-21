# Pruebas

Ejecutar desde `Arqueria-Vision-AI`:

```bash
python -m unittest discover -s tests -v
python -m py_compile scripts/validate_coco.py scripts/check_split_leakage.py
```

Cobertura actual: integridad COCO básica, categorías desconocidas, cajas fuera de imagen y archivos de imagen faltantes. Pendiente ampliar pruebas de particiones, contrato del modelo, ONNX checker y comparación PyTorch/ONNX.

Las pruebas usan datos sintéticos y no sustituyen la validación del dataset real.
