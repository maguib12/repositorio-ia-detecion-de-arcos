#!/usr/bin/env python3
"""Validate COCO detection annotations and referenced image files."""
import argparse, json
from collections import Counter
from pathlib import Path

def validate(annotation_path, image_root):
    errors=[]
    try: data=json.loads(annotation_path.read_text(encoding="utf-8"))
    except Exception as exc: return [f"Cannot read annotation JSON: {exc}"]
    for key in ("images","annotations","categories"):
        if not isinstance(data.get(key),list): errors.append(f"Missing or invalid '{key}' list.")
    if errors: return errors
    image_ids=[x.get("id") for x in data["images"]]
    category_ids=[x.get("id") for x in data["categories"]]
    if len(image_ids)!=len(set(image_ids)): errors.append("Duplicate image IDs.")
    if len(category_ids)!=len(set(category_ids)): errors.append("Duplicate category IDs.")
    image_by_id={x.get("id"):x for x in data["images"]}
    known_images=set(image_ids); known_categories=set(category_ids)
    missing=[]; counts=Counter()
    for im in data["images"]:
        name=im.get("file_name")
        if not name: errors.append(f"Image {im.get('id')} has no file_name."); continue
        if not (image_root/name).is_file(): missing.append(name)
        if not isinstance(im.get("width"),(int,float)) or not isinstance(im.get("height"),(int,float)) or im["width"]<=0 or im["height"]<=0:
            errors.append(f"Invalid dimensions for {name}.")
    if missing: errors.append(f"{len(missing)} image files missing; examples: {missing[:5]}")
    for ann in data["annotations"]:
        aid=ann.get("id")
        if ann.get("image_id") not in known_images: errors.append(f"Annotation {aid}: unknown image_id.")
        cid=ann.get("category_id")
        if cid not in known_categories: errors.append(f"Annotation {aid}: unknown category_id.")
        else: counts[cid]+=1
        bbox=ann.get("bbox")
        if not isinstance(bbox,list) or len(bbox)!=4:
            errors.append(f"Annotation {aid}: bbox must be [x,y,width,height]."); continue
        x,y,w,h=bbox
        if not all(isinstance(v,(int,float)) for v in bbox) or w<=0 or h<=0:
            errors.append(f"Annotation {aid}: invalid bbox {bbox}."); continue
        im=image_by_id.get(ann.get("image_id"))
        if im and (x<0 or y<0 or x+w>im["width"]+1 or y+h>im["height"]+1):
            errors.append(f"Annotation {aid}: bbox outside image bounds.")
    print(f"images={len(data['images'])} annotations={len(data['annotations'])} categories={len(data['categories'])}")
    print("instances_per_category_id="+json.dumps(dict(counts),sort_keys=True))
    return errors

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--annotations",type=Path,required=True)
    p.add_argument("--images",type=Path,required=True)
    a=p.parse_args()
    errors=validate(a.annotations,a.images)
    if errors:
        print("\n".join("ERROR: "+e for e in errors)); return 1
    print("COCO basic validation passed."); return 0
if __name__=="__main__": raise SystemExit(main())
