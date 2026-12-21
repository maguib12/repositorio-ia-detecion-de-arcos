# Pruebas automatizadas

Desde la carpeta `Arqueria-Vision-AI`:

```bash
python -m py_compile scripts/validate_coco.py scripts/check_split_leakage.py
python -m unittest discover -s tests -v
```

GitHub Actions ejecuta ambos comandos en cada push o pull request que modifique esta carpeta.

Las pruebas usan fixtures sintéticos. No validan un dataset real ni certifican el rendimiento de un modelo. Para validar datos reales se deben ejecutar los scripts con rutas locales autorizadas y revisar los informes.
