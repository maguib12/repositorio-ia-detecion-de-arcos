# Lista de control de componentes por fotograma

Las plantillas iniciales están en `configs/archery-component-profiles.json` para recurvo y compuesto. Son puntos de partida, no reglas universales: accesorios y configuraciones cambian entre arcos. Revísalas con el responsable técnico antes de etiquetar datos reales.

Crear un CSV con estas columnas:

```csv
frame_id,profile,class_name,status,reason
frame_0001,compound,bow,visible,
frame_0001,compound,string,visible,
frame_0001,compound,cable,occluded,Oculto por la mano
```

Estados permitidos:

- `visible`: el componente aparece y debe tener al menos una caja COCO.
- `occluded`: está presente pero oculto; indicar motivo.
- `out_of_frame`: queda fuera del encuadre; indicar motivo.
- `not_applicable`: no corresponde a esa configuración; indicar motivo.

Validar:

```bash
python scripts/validate_frame_checklist.py \
  --checklist /ruta/checklist.csv \
  --coco /ruta/archery-annotations-draft.json \
  --profiles configs/archery-component-profiles.json \
  --classes configs/classes.json \
  --output reports/frame-checklist.json
```

El validador detecta filas ausentes, estados desconocidos, componentes visibles sin caja, cajas asignadas a componentes marcados como no visibles y motivos faltantes. Devuelve código distinto de cero si encuentra incidencias.

La herramienta no infiere automáticamente el tipo de arco ni la visibilidad: esos datos deben ser confirmados por quien revisa el fotograma. El estado válido no garantiza que la caja esté bien localizada.
