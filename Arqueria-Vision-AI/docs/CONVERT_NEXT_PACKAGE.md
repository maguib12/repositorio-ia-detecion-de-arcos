# Conversión del paquete Next v2 a COCO (borrador)

## Comando

Desde la carpeta \`Arqueria-Vision-AI\`:

\`\`\`bash
python scripts/convert_next_package_to_coco.py \
  --input /ruta/privada/next-export.json \
  --output /ruta/privada/recurvo-coco-draft.zip
\`\`\`

Para compuesto, usar el paquete Next v2 con \`bow: "compuesto"\` y un nombre de salida distinto. El conversor conserva el perfil del paquete y no mezcla taxonomías.

## Contenido generado

- \`images/<perfil>_frame_XXXXXX.<ext>\`: bytes de imagen extraídos de los data URLs.
- \`annotations/instances_draft.json\`: estructura COCO Object Detection.
- \`annotations/keypoints_auxiliary.json\`: keypoints normalizados, preservados como datos auxiliares.
- \`dataset-manifest.csv\`: metadatos de atleta/sesión/fotograma; split inicial \`quarantine\`.
- \`classes.json\`: categorías e IDs usados en COCO.
- \`conversion-report.json\`: conteos, advertencias y estado del paquete.

Las cajas normalizadas \`x1,y1,x2,y2\` se convierten a \`[x,y,width,height]\` en píxeles usando las dimensiones de la imagen.


## Procedencia del vídeo fuente (ejecución local y privada)

El generador calcula SHA-256 leyendo cada vídeo desde una ruta local indicada por el usuario. El vídeo no se copia al repositorio ni al ZIP. Preparar un CSV privado:

\`\`\`csv
sequence_id,video_path
session-001,D:\Videos\sesion-001.mp4
session-002,D:\Videos\sesion-002.mp4
\`\`\`

Ejecutar:

\`\`\`bash
python scripts/build_source_provenance.py --mapping-csv /ruta/privada/video-map.csv --output /ruta/privada/source-provenance.json
\`\`\`

El JSON contiene, por cada \`sequence_id\`, un ID estable derivado del hash y el SHA-256 completo. No incluye la ruta local. No compartir el CSV privado. Antes de incorporar la procedencia al COCO, comprobar manualmente que cada \`sequence_id\` corresponde al vídeo correcto y que no se reutilizó para sesiones diferentes.

## Restricción de seguridad

El ZIP se marca siempre \`draft_not_training_ready\`. El paquete Next v2 revisado no aporta un ID de vídeo fuente verificable ni SHA-256 del vídeo. El conversor deja esos campos vacíos/nulos deliberadamente; no fabrica procedencia ni asigna particiones definitivas. Antes de entrenar, se debe enriquecer el manifiesto con trazabilidad real, calcular/verificar hashes, y asignar train/validation/test agrupando por vídeo/sesión para impedir fuga entre particiones.

Este conversor no demuestra que las anotaciones sean visualmente correctas y no entrena modelos ni exporta ONNX.
