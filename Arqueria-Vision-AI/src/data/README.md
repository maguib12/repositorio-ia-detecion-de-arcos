# Preparación de datos

Antes de entrenar:

1. Exportar anotaciones existentes sin modificar el origen.
2. Crear una tabla de correspondencia entre etiquetas de la app y `configs/classes.json`.
3. Convertir a COCO preservando dimensiones y coordenadas.
4. Rechazar cajas con ancho/alto <= 0, coordenadas fuera de imagen o categorías desconocidas.
5. Agrupar por video/sesión para generar train/val/test sin fuga de fotogramas similares.
6. Generar un informe de cantidad de instancias por clase y revisar visualmente las etiquetas.

No iniciar entrenamiento hasta resolver categorías incompatibles y anotaciones inválidas.
