#!/usr/bin/env python3
"""Generate a local browser-based COCO bounding-box annotator for kept frames."""
import argparse
import csv
import json
from pathlib import Path


def load_classes(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    classes = data.get("classes") if isinstance(data, dict) else None
    if not isinstance(classes, list) or not classes:
        raise ValueError("classes file must contain a non-empty classes list")
    ids, names = set(), set()
    normalized = []
    for item in classes:
        if not isinstance(item, dict) or not isinstance(item.get("id"), int) or not item.get("name"):
            raise ValueError("each class needs an integer id and a name")
        if item["id"] in ids or item["name"] in names:
            raise ValueError("class IDs and names must be unique")
        ids.add(item["id"])
        names.add(item["name"])
        normalized.append({"id": item["id"], "name": item["name"],
                           "display_name": item.get("display_name", item["name"])})
    return normalized


def load_kept_frames(manifest_path, decisions_path, dataset_root):
    root = Path(dataset_root).resolve()
    decisions = {}
    with Path(decisions_path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"frame_id", "decision"}.issubset(reader.fieldnames):
            raise ValueError("decisions CSV requires frame_id and decision columns")
        for row in reader:
            frame_id = row["frame_id"].strip()
            if not frame_id or frame_id in decisions:
                raise ValueError("empty or duplicate frame_id in decisions CSV")
            decisions[frame_id] = row["decision"].strip().lower()

    frames = []
    seen = set()
    with Path(manifest_path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = {"frame_id", "image_path", "split"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("manifest requires frame_id, image_path and split columns")
        for line, row in enumerate(reader, start=2):
            frame_id = row["frame_id"].strip()
            if decisions.get(frame_id) != "keep":
                continue
            if frame_id in seen:
                raise ValueError(f"duplicate frame_id in manifest at line {line}: {frame_id}")
            seen.add(frame_id)
            relative = Path(row["image_path"])
            if relative.is_absolute():
                raise ValueError(f"absolute image path at manifest line {line}")
            path = (root / relative).resolve()
            if root not in path.parents or not path.is_file():
                raise ValueError(f"missing image or path outside dataset root at line {line}")
            frames.append({
                "frame_id": frame_id, "file_name": relative.as_posix(),
                "src": path.as_uri(), "source_video_id": row.get("source_video_id", ""),
                "session_id": row.get("session_id", ""), "archer_id": row.get("archer_id", ""),
                "timestamp_ms": row.get("timestamp_ms", "")
            })
    unknown = set(decisions) - seen
    if unknown:
        raise ValueError("decision references frame IDs absent from manifest: " + ", ".join(sorted(unknown)[:10]))
    return frames


def build_annotator(manifest, decisions, classes_path, dataset_root, output, profiles_path=None):
    classes = load_classes(classes_path)
    frames = load_kept_frames(manifest, decisions, dataset_root)
    profiles_path = Path(profiles_path) if profiles_path else Path(classes_path).with_name("archery-component-profiles.json")
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))["profiles"] if profiles_path.is_file() else {}
    payload = json.dumps({"frames": frames, "classes": classes, "profiles": profiles}, ensure_ascii=False).replace("</", "<\\/")
    page = r"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Anotador COCO local</title>
<style>
body{font:15px system-ui;margin:0;background:#f3f4f6;color:#202124}header{position:sticky;top:0;background:#fff;padding:12px 16px;border-bottom:1px solid #ddd;z-index:3}
main{max-width:1100px;margin:18px auto;padding:0 12px}.panel{background:white;border:1px solid #ddd;border-radius:10px;padding:14px}
canvas{display:block;max-width:100%;height:auto;cursor:crosshair;background:#222;touch-action:none}
.toolbar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:10px 0}
button,select{font:inherit;padding:8px 11px}.muted{color:#555;font-size:13px}.box{color:#1769aa}
</style></head><body><header><b>Anotador visual COCO</b> · <span id="progress"></span>
<button id="export">Exportar COCO JSON</button></header><main><section class="panel">
<p>Dibuja cajas arrastrando sobre la imagen. Haz clic en una caja para seleccionarla; arrástrala para moverla o arrastra su esquina inferior derecha para redimensionarla. Puedes cambiar su clase o eliminarla. Los cambios se guardan automáticamente en este navegador.</p>
<div class="toolbar"><label>Perfil <select id="profile"></select></label><label>Clase <select id="category"></select></label><button id="undo">Deshacer última</button><button id="delete">Eliminar seleccionada</button><button id="prev">Anterior</button><button id="next">Siguiente</button></div>
<h3 id="frameTitle"></h3><canvas id="canvas"></canvas><p class="muted" id="frameMeta"></p>
<div id="annotationList" class="muted"></div><h3>Control de componentes del fotograma</h3><div id="checklist"></div><p id="saveStatus" class="muted">Borrador local</p></section></main>
<script>
const DATA = PAYLOAD;
const frames=DATA.frames, classes=DATA.classes, profiles=DATA.profiles||{};
const category=document.getElementById('category'), profileSelect=document.getElementById('profile'), canvas=document.getElementById('canvas'), ctx=canvas.getContext('2d');
for(const c of classes){const o=document.createElement('option');o.value=c.id;o.textContent=c.display_name+' ('+c.name+')';category.append(o);}
let index=0, annotations=[], checklist={}, profileByFrame={}, start=null, draft=null, image=null, nextId=1, selectedId=null, gesture=null;
const storageKey='archery-annotator-v2:'+frames.map(f=>f.frame_id).join('|');
try{const saved=JSON.parse(localStorage.getItem(storageKey)||'null');if(saved&&Array.isArray(saved.annotations)){annotations=saved.annotations;checklist=saved.checklist||{};profileByFrame=saved.profileByFrame||{};nextId=Math.max(0,...annotations.map(a=>a.id))+1;}}catch(e){}
function persist(){try{localStorage.setItem(storageKey,JSON.stringify({annotations,checklist,profileByFrame,nextId}));}catch(e){document.getElementById('saveStatus').textContent='No se pudo guardar automáticamente';}document.getElementById('saveStatus').textContent='Borrador guardado en este navegador';}
function selected(){return annotations.find(a=>a.id===selectedId)||null;}
for(const [key,p] of Object.entries(profiles)){const o=document.createElement('option');o.value=key;o.textContent=p.label;profileSelect.append(o);}
function profile(){return profiles[profileSelect.value]||{components:[]};}
function checkKey(frame,name){return frame+'|'+profileSelect.value+'|'+name;}function checkKeyFor(frame,profile,name){return frame+'|'+profile+'|'+name;}
function renderChecklist(){const root=document.getElementById('checklist');root.innerHTML='';for(const item of profile().components){const key=checkKey(current().frame_id,item.class_name);const old=checklist[key]||(checklist[key]={status:item.required==='not_applicable'?'not_applicable':'visible',reason:'',reviewed:false});const line=document.createElement('div');line.className='toolbar';const label=document.createElement('label');label.textContent=item.class_name+' ';const status=document.createElement('select');for(const v of ['visible','occluded','out_of_frame','not_applicable']){const o=document.createElement('option');o.value=v;o.textContent=v;status.append(o);}status.value=old.status|| (item.required==='not_applicable'?'not_applicable':'visible');const reviewed=document.createElement('input');reviewed.type='checkbox';reviewed.checked=!!old.reviewed;reviewed.title='Confirmar revisión visual';reviewed.onchange=()=>{checklist[key]={status:status.value,reason:reason.value,reviewed:reviewed.checked};persist();};const reason=document.createElement('input');reason.placeholder='Motivo si no es visible';reason.value=old.reason||'';reason.style.minWidth='190px';status.onchange=()=>{checklist[key]={status:status.value,reason:reason.value,reviewed:reviewed.checked};persist();};reason.onchange=()=>{checklist[key]={status:status.value,reason:reason.value,reviewed:reviewed.checked};persist();};label.append(status);line.append(label,reason,reviewed,document.createTextNode('Revisado'));root.append(line);}persist();}
profileSelect.onchange=()=>{profileByFrame[current().frame_id]=profileSelect.value;renderChecklist();persist();};

function current(){return frames[index];}
function render(){const f=current();profileSelect.value=profileByFrame[f.frame_id]||profileSelect.value||Object.keys(profiles)[0]||'';profileByFrame[f.frame_id]=profileSelect.value;renderChecklist();document.getElementById('progress').textContent=(index+1)+' / '+frames.length+' fotogramas';document.getElementById('frameTitle').textContent=f.file_name;
document.getElementById('frameMeta').textContent='ID: '+f.frame_id+' · Video: '+f.source_video_id+' · Sesión: '+f.session_id+' · Tiempo: '+f.timestamp_ms+' ms';
image=new Image();image.onload=()=>{canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;paint();};image.onerror=()=>alert('No se pudo cargar '+f.file_name);image.src=f.src;}
function paint(){if(!image)return;ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(image,0,0);
for(const a of annotations.filter(x=>x.image_id===index+1)){const chosen=a.id===selectedId;ctx.strokeStyle=chosen?'#ff9f1c':'#00d084';ctx.lineWidth=Math.max(2,canvas.width/500);ctx.strokeRect(...a.bbox);ctx.fillStyle=chosen?'#ff9f1c':'#00d084';ctx.font=Math.max(14,canvas.width/70)+'px sans-serif';ctx.fillText(classes.find(c=>c.id===a.category_id).display_name,a.bbox[0]+3,Math.max(16,a.bbox[1]-5));if(chosen){const x=a.bbox[0]+a.bbox[2],y=a.bbox[1]+a.bbox[3],r=Math.max(6,canvas.width/180);ctx.fillRect(x-r,y-r,r*2,r*2);}}
if(draft){ctx.strokeStyle='#ffb020';ctx.lineWidth=Math.max(2,canvas.width/500);ctx.setLineDash([8,5]);ctx.strokeRect(...draft);ctx.setLineDash([]);}list();}
function list(){const items=annotations.filter(x=>x.image_id===index+1);document.getElementById('annotationList').textContent=items.length+' cajas: '+items.map(a=>'#'+a.id+' '+classes.find(c=>c.id===a.category_id).display_name+(a.id===selectedId?' [seleccionada]':'')).join(' · ');}
function point(e){const r=canvas.getBoundingClientRect();return [(e.clientX-r.left)*canvas.width/r.width,(e.clientY-r.top)*canvas.height/r.height];}
function hit(p){const items=annotations.filter(a=>a.image_id===index+1);for(let i=items.length-1;i>=0;i--){const a=items[i],b=a.bbox,margin=Math.max(8,canvas.width/150);if(p[0]>=b[0]-margin&&p[0]<=b[0]+b[2]+margin&&p[1]>=b[1]-margin&&p[1]<=b[1]+b[3]+margin){const corner=Math.hypot(p[0]-(b[0]+b[2]),p[1]-(b[1]+b[3]))<margin*1.8;return {a,mode:corner?'resize':'move'};}}return null;}
canvas.addEventListener('pointerdown',e=>{if(!image)return;const p=point(e),h=hit(p);if(h){selectedId=h.a.id;category.value=String(h.a.category_id);gesture=h.mode;start=p;draft=[...h.a.bbox];}else{selectedId=null;gesture='draw';start=p;draft=[p[0],p[1],0,0];}canvas.setPointerCapture(e.pointerId);paint();});
canvas.addEventListener('pointermove',e=>{if(!start||!gesture)return;const p=point(e);if(gesture==='draw'){draft=[Math.min(start[0],p[0]),Math.min(start[1],p[1]),Math.abs(p[0]-start[0]),Math.abs(p[1]-start[1])];}
else{const a=selected();if(!a)return;if(gesture==='move'){const dx=p[0]-start[0],dy=p[1]-start[1];draft=[Math.max(0,Math.min(canvas.width-a.bbox[2],a.bbox[0]+dx)),Math.max(0,Math.min(canvas.height-a.bbox[3],a.bbox[1]+dy)),a.bbox[2],a.bbox[3]];}else{draft=[a.bbox[0],a.bbox[1],Math.max(1,Math.min(canvas.width-a.bbox[0],a.bbox[2]+p[0]-start[0])),Math.max(1,Math.min(canvas.height-a.bbox[1],a.bbox[3]+p[1]-start[1]))];}}paint();});
canvas.addEventListener('pointerup',()=>{if(!start||!gesture)return;if(draft&&draft[2]>=2&&draft[3]>=2){if(gesture==='draw'){const a={id:nextId++,image_id:index+1,category_id:Number(category.value),bbox:draft.map(v=>Math.round(v*100)/100),area:Math.round(draft[2]*draft[3]*100)/100,iscrowd:0};annotations.push(a);selectedId=a.id;}else{const a=selected();if(a){a.bbox=draft.map(v=>Math.round(v*100)/100);a.area=Math.round(a.bbox[2]*a.bbox[3]*100)/100;}}persist();}start=null;draft=null;gesture=null;paint();});
category.addEventListener('change',()=>{const a=selected();if(a){a.category_id=Number(category.value);persist();paint();}});
document.getElementById('delete').onclick=()=>{if(selectedId!==null){annotations=annotations.filter(a=>a.id!==selectedId);selectedId=null;persist();paint();}};
document.getElementById('undo').onclick=()=>{const i=annotations.map(a=>a.image_id).lastIndexOf(index+1);if(i>=0){const removed=annotations.splice(i,1)[0];if(removed.id===selectedId)selectedId=null;persist();}paint();};
document.getElementById('prev').onclick=()=>{if(index>0){index--;selectedId=null;render();}};
document.getElementById('next').onclick=()=>{if(index<frames.length-1){index++;selectedId=null;render();}};
document.getElementById('export').onclick=async()=>{const images=[];for(let i=0;i<frames.length;i++){const f=frames[i],probe=new Image();probe.src=f.src;try{if(!probe.complete)await new Promise((resolve,reject)=>{probe.onload=resolve;probe.onerror=reject;});}catch(e){alert('No se pudo leer dimensión de '+f.file_name);return;}images.push({id:i+1,file_name:f.file_name,width:probe.naturalWidth,height:probe.naturalHeight,frame_id:f.frame_id,source_video_id:f.source_video_id,session_id:f.session_id,archer_id:f.archer_id,timestamp_ms:f.timestamp_ms});}
const frame_profiles=frames.map(f=>({frame_id:f.frame_id,profile:profileByFrame[f.frame_id]||''}));const component_checklist=Object.entries(checklist).map(([key,value])=>{const [frame_id,profile,class_name]=key.split('|');return {frame_id,profile,class_name,status:value.status,reason:value.reason||'',reviewed:!!value.reviewed};}).filter(row=>profileByFrame[row.frame_id]===row.profile);const issues=[];for(const f of frames){const p=profileByFrame[f.frame_id];if(!p){issues.push(f.frame_id+': perfil sin seleccionar');continue;}for(const item of (profiles[p]||{components:[]}).components){const key=checkKeyFor(f.frame_id,p,item.class_name),v=checklist[key];if(!v||!v.reviewed)issues.push(f.frame_id+' / '+item.class_name+': falta confirmar revisión');if(v&&v.status!=='visible'&&!String(v.reason||'').trim())issues.push(f.frame_id+' / '+item.class_name+': falta motivo');const count=annotations.filter(a=>a.image_id===frames.indexOf(f)+1&&a.category_id===classes.find(c=>c.name===item.class_name)?.id).length;if(v&&v.status==='visible'&&count===0)issues.push(f.frame_id+' / '+item.class_name+': marcado visible sin caja');if(v&&v.status!=='visible'&&count>0)issues.push(f.frame_id+' / '+item.class_name+': tiene caja pero no está visible');}}if(issues.length){alert('No se puede exportar. Corrige estas incidencias:\\n'+issues.slice(0,30).join('\\n'));return;}const blob=new Blob([JSON.stringify({info:{description:'Arquería Visión AI local annotations',frame_profiles,component_checklist},licenses:[],categories:classes.map(c=>({id:c.id,name:c.name,supercategory:'archery_component'})),images,annotations},null,2)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='archery-annotations-draft.json';a.click();URL.revokeObjectURL(a.href);};
if(frames.length){render();}else{document.getElementById('progress').textContent='No hay fotogramas keep';canvas.remove();}
</script></body></html>""".replace("PAYLOAD", payload)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")
    return len(frames), len(classes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--profiles", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=Path("reports/annotator.html"))
    args = parser.parse_args()
    try:
        frames, classes = build_annotator(args.manifest, args.decisions, args.classes,
                                          args.dataset_root, args.output, args.profiles)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(f"frames={frames} classes={classes} html={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
