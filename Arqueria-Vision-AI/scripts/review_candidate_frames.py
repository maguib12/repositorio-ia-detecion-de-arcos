#!/usr/bin/env python3
"""Build a local visual triage gallery for quarantined candidate frames."""
import argparse
import csv
import html
import json
from pathlib import Path


def build_gallery(manifest_path, dataset_root, quality_report, output):
    root = Path(dataset_root).resolve()
    report_path = Path(quality_report)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    metrics = {item["frame_id"]: item for item in report.get("frames", [])}
    records = []
    with Path(manifest_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"frame_id", "image_path", "split", "review_status"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("Manifest is missing required columns")
        for line, row in enumerate(reader, start=2):
            if row["split"].strip().lower() != "quarantine":
                continue
            relative = Path(row["image_path"])
            if relative.is_absolute():
                raise ValueError(f"CSV line {line}: absolute image path is not allowed")
            path = (root / relative).resolve()
            if root not in path.parents or not path.is_file():
                raise ValueError(f"CSV line {line}: image missing or outside dataset root")
            metric = metrics.get(row["frame_id"], {})
            records.append({
                "frame_id": row["frame_id"], "image_path": relative.as_posix(),
                "src": path.as_uri(), "source_video_id": row.get("source_video_id", ""),
                "session_id": row.get("session_id", ""), "archer_id": row.get("archer_id", ""),
                "timestamp_ms": row.get("timestamp_ms", ""),
                "review_status": row["review_status"],
                "width": metric.get("width", ""), "height": metric.get("height", ""),
                "sharpness": metric.get("laplacian_variance", ""),
                "brightness": metric.get("mean_brightness", ""),
                "flags": metric.get("flags", []),
            })
    records.sort(key=lambda r: (bool(r["flags"]), float(r["sharpness"] or 0)))
    payload = json.dumps(records, ensure_ascii=False).replace("</", "<\\/")
    page = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Triaje de fotogramas</title>
<style>
body{font:14px system-ui;margin:0;background:#f4f5f7;color:#202124}header{position:sticky;top:0;background:white;padding:12px 16px;border-bottom:1px solid #ddd;z-index:2}
main{max-width:1200px;margin:auto;padding:14px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px}
.card{background:white;border:1px solid #ddd;border-radius:10px;padding:10px}.card img{width:100%;height:230px;object-fit:contain;background:#171717}
.meta{font-size:12px;color:#555;overflow-wrap:anywhere}.flags{color:#a33}.controls{display:flex;gap:8px;align-items:center;margin-top:8px;flex-wrap:wrap}
button,select{padding:7px} .chosen{border:2px solid #287a42}.rejected{opacity:.55}
</style></head><body><header><b>Triaje visual de fotogramas candidatos</b> · <span id="progress"></span>
<button id="export">Exportar decisiones CSV</button></header><main><p>Las decisiones se exportan a un archivo separado. Esta galería no modifica el manifiesto ni aprueba anotaciones.</p><div class="grid" id="grid"></div></main>
<script>
const rows=PAYLOAD;const decisions=new Map();const grid=document.getElementById('grid');
function refresh(){document.getElementById('progress').textContent=decisions.size+' / '+rows.length+' decisiones';}
for(const r of rows){const card=document.createElement('article');card.className='card';const img=document.createElement('img');img.src=r.src;img.alt=r.frame_id;card.append(img);
const title=document.createElement('b');title.textContent=r.frame_id;card.append(title);
const meta=document.createElement('div');meta.className='meta';meta.textContent=r.image_path+' · '+r.width+'×'+r.height+' · nitidez '+r.sharpness+' · brillo '+r.brightness;card.append(meta);
const flags=document.createElement('div');flags.className='flags';flags.textContent=(r.flags||[]).join(', ')||'Sin alertas básicas';card.append(flags);
const details=document.createElement('div');details.className='meta';details.textContent='Video: '+r.source_video_id+' · Sesión: '+r.session_id+' · Tiempo: '+r.timestamp_ms+' ms';card.append(details);
const controls=document.createElement('div');controls.className='controls';const select=document.createElement('select');
select.innerHTML='<option value="">Sin decisión</option><option value="keep">Conservar para anotación</option><option value="reject">Descartar candidato</option><option value="needs_crop_review">Revisar encuadre</option><option value="uncertain">No concluyente</option>';
select.addEventListener('change',()=>{if(select.value)decisions.set(r.frame_id,select.value);else decisions.delete(r.frame_id);card.classList.toggle('chosen',select.value==='keep');card.classList.toggle('rejected',select.value==='reject');refresh();});controls.append(select);card.append(controls);grid.append(card);}
refresh();
document.getElementById('export').addEventListener('click',()=>{const lines=['frame_id,decision'];for(const [id,value] of decisions)lines.push('"'+id.replace(/"/g,'""')+'","'+value+'"');const blob=new Blob([lines.join('\\n')],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='frame-triage-decisions.csv';a.click();URL.revokeObjectURL(a.href);});
</script></body></html>""".replace("PAYLOAD", payload)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    return len(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--quality-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("reports/frame-triage.html"))
    args = parser.parse_args()
    count = build_gallery(args.manifest, args.dataset_root, args.quality_report, args.output)
    print(f"candidate_frames={count}")
    print(f"gallery={args.output}")


if __name__ == "__main__":
    main()
