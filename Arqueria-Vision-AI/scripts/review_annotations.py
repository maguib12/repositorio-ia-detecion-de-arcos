#!/usr/bin/env python3
"""Create a local interactive HTML review gallery for COCO bounding boxes."""
import argparse
import html
import json
import math
from pathlib import Path


def build_review(coco_path, image_root, output):
    coco_path = Path(coco_path).resolve()
    image_root = Path(image_root).resolve()
    data = json.loads(coco_path.read_text(encoding="utf-8"))
    if not all(isinstance(data.get(k), list) for k in ("images", "annotations", "categories")):
        raise ValueError("COCO requires images, annotations, and categories lists")
    categories = {c["id"]: c["name"] for c in data["categories"]}
    annotations = {}
    for ann in data["annotations"]:
        annotations.setdefault(ann.get("image_id"), []).append(ann)
    records = []
    for im in data["images"]:
        width, height = im.get("width"), im.get("height")
        if not isinstance(width, (int, float)) or not isinstance(height, (int, float)) or width <= 0 or height <= 0:
            raise ValueError("each image must have positive width and height")
        rel = Path(im["file_name"])
        img_path = (image_root / rel).resolve()
        if image_root not in img_path.parents and img_path != image_root:
            raise ValueError("image path escapes image root: " + str(rel))
        if not img_path.is_file():
            raise ValueError("image file not found: " + str(img_path))
        boxes = []
        for ann in annotations.get(im.get("id"), []):
            bbox = ann.get("bbox")
            warnings = []
            if not isinstance(bbox, list) or len(bbox) != 4 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in bbox):
                warnings.append("bbox inválida")
                bbox = [0, 0, 0, 0]
            x, y, w, h = bbox
            if w <= 0 or h <= 0:
                warnings.append("ancho/alto no positivo")
            if x < 0 or y < 0 or x + w > width or y + h > height:
                warnings.append("caja fuera de los límites de imagen")
            if w > 0 and h > 0 and max(w / h, h / w) > 20:
                warnings.append("relación de aspecto extrema")
            boxes.append({"id": ann.get("id"), "category": categories.get(ann.get("category_id"), "UNKNOWN"),
                          "bbox": bbox, "warnings": warnings})
        records.append({"id": im.get("id"), "file": str(rel).replace("\\", "/"),
                        "width": width, "height": height, "boxes": boxes,
                        "src": img_path.as_uri()})
    payload = json.dumps(records, ensure_ascii=False).replace("</", "<\\/")
    page = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Revisión visual COCO</title><style>
body{font:15px system-ui;margin:0;background:#f4f5f7;color:#202124}header{position:sticky;top:0;background:white;padding:12px 18px;border-bottom:1px solid #ddd;z-index:2}
main{max-width:1100px;margin:18px auto;padding:0 12px}.item{background:white;padding:14px;margin:14px 0;border:1px solid #ddd;border-radius:10px}
.scene{position:relative;display:inline-block;max-width:100%;line-height:0}.scene img{display:block;max-width:100%;height:auto}.scene svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.box{fill:#00a2ff22;stroke:#0077cc;stroke-width:2;vector-effect:non-scaling-stroke}.warn{stroke:#d33;stroke-dasharray:5 3}
.controls{display:flex;gap:12px;flex-wrap:wrap;margin-top:10px}.warning{color:#b42318;font-weight:600}.meta{color:#555;font-size:13px}
button,select{padding:7px 10px}label{display:inline-flex;gap:6px;align-items:center}
</style></head><body><header><strong>Revisión de anotaciones COCO</strong> · <span id="progress"></span>
<button id="export">Exportar revisión CSV</button></header><main id="gallery"></main>
<script>
const records = PAYLOAD;
const status = new Map();
const esc = s => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function update(){const total=records.reduce((n,r)=>n+r.boxes.length,0);const done=[...status.values()].filter(x=>x!=='pendiente').length;document.getElementById('progress').textContent=done+' / '+total+' anotaciones revisadas';}
const gallery=document.getElementById('gallery');
for(const r of records){const card=document.createElement('section');card.className='item';
const head=document.createElement('div');head.innerHTML='<strong>'+esc(r.file)+'</strong> <span class="meta">· imagen '+esc(r.id)+' · '+r.width+'×'+r.height+' · '+r.boxes.length+' cajas</span>';card.append(head);
const scene=document.createElement('div');scene.className='scene';const img=document.createElement('img');img.src=r.src;img.alt=r.file;img.width=r.width;img.height=r.height;scene.append(img);
const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 '+r.width+' '+r.height);
for(const b of r.boxes){const [x,y,w,h]=b.bbox;const rect=document.createElementNS(svg.namespaceURI,'rect');rect.setAttribute('x',x);rect.setAttribute('y',y);rect.setAttribute('width',Math.max(0,w));rect.setAttribute('height',Math.max(0,h));rect.setAttribute('class','box'+(b.warnings.length?' warn':''));svg.append(rect);
const label=document.createElementNS(svg.namespaceURI,'text');label.setAttribute('x',x);label.setAttribute('y',Math.max(12,y-3));label.setAttribute('font-size','12');label.setAttribute('fill','#111');label.textContent=b.category+' #'+b.id;svg.append(label);}
scene.append(svg);card.append(scene);
for(const b of r.boxes){const row=document.createElement('div');row.className='controls';const title=document.createElement('span');title.textContent=b.category+' · anotación '+b.id;row.append(title);
if(b.warnings.length){const warning=document.createElement('span');warning.className='warning';warning.textContent='⚠ '+b.warnings.join('; ');row.append(warning);}
const select=document.createElement('select');select.innerHTML='<option value="pendiente">Pendiente</option><option value="correcta">Correcta</option><option value="corregir">Corregir</option><option value="descartar">Descartar</option>';
select.addEventListener('change',()=>{status.set(String(b.id),select.value);update();});row.append(select);card.append(row);}
gallery.append(card);}
update();
document.getElementById('export').addEventListener('click',()=>{const lines=['annotation_id,image_id,file_name,category,status'];for(const r of records)for(const b of r.boxes)lines.push([b.id,r.id,r.file,b.category,status.get(String(b.id))||'pendiente'].map(v=>'"'+String(v).replace(/"/g,'""')+'"').join(','));const blob=new Blob([lines.join('\\n')],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='annotation-review.csv';a.click();URL.revokeObjectURL(a.href);});
</script></main></body></html>""".replace("PAYLOAD", payload)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    return len(records), sum(len(r["boxes"]) for r in records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coco", type=Path, required=True)
    parser.add_argument("--image-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("reports/annotation-review.html"))
    args = parser.parse_args()
    try:
        images, boxes = build_review(args.coco, args.image_root, args.output)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print("images=" + str(images) + " annotations=" + str(boxes))
    print("HTML review: " + str(args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
