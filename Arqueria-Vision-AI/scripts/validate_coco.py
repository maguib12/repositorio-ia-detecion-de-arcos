#!/usr/bin/env python3
"""Validate COCO detection annotations and referenced image files."""
import argparse
import json
import math
from collections import Counter
from pathlib import Path


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate(annotation_path, image_root):
    errors = []
    try:
        data = json.loads(Path(annotation_path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [f"Cannot read annotation JSON: {exc}"]

    if not isinstance(data, dict):
        return ["COCO document must be a JSON object."]
    for key in ("images", "annotations", "categories"):
        if not isinstance(data.get(key), list):
            errors.append(f"Missing or invalid '{key}' list.")
    if errors:
        return errors

    image_ids, category_ids, annotation_ids = [], [], []
    for key, rows in (("images", data["images"]), ("categories", data["categories"]),
                      ("annotations", data["annotations"])):
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(f"{key}[{index}] must be an object.")
                continue
            ident = row.get("id")
            if not isinstance(ident, int) or isinstance(ident, bool):
                errors.append(f"{key}[{index}] has an invalid integer id.")
            else:
                {"images": image_ids, "categories": category_ids,
                 "annotations": annotation_ids}[key].append(ident)

    for label, ids in (("image", image_ids), ("category", category_ids),
                       ("annotation", annotation_ids)):
        if len(ids) != len(set(ids)):
            errors.append(f"Duplicate {label} IDs.")

    if any(not isinstance(x, dict) for x in data["images"]):
        return errors
    if any(not isinstance(x, dict) for x in data["categories"]):
        return errors
    if any(not isinstance(x, dict) for x in data["annotations"]):
        return errors

    image_by_id = {x.get("id"): x for x in data["images"]}
    known_images, known_categories = set(image_ids), set(category_ids)
    root = Path(image_root).resolve()
    missing, counts = [], Counter()

    for im in data["images"]:
        name = im.get("file_name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"Image {im.get('id')} has no valid file_name.")
            continue
        candidate = (root / name).resolve()
        if candidate != root and root not in candidate.parents:
            errors.append(f"Image {im.get('id')}: file_name escapes image root.")
            continue
        if not candidate.is_file():
            missing.append(name)
        width, height = im.get("width"), im.get("height")
        if not _is_number(width) or not _is_number(height) or width <= 0 or height <= 0:
            errors.append(f"Invalid dimensions for {name}.")

    if missing:
        errors.append(f"{len(missing)} image files missing; examples: {missing[:5]}")

    for ann in data["annotations"]:
        aid = ann.get("id")
        image_id, category_id = ann.get("image_id"), ann.get("category_id")
        if image_id not in known_images:
            errors.append(f"Annotation {aid}: unknown image_id.")
        if category_id not in known_categories:
            errors.append(f"Annotation {aid}: unknown category_id.")
        else:
            counts[category_id] += 1

        bbox = ann.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4 or not all(_is_number(v) for v in bbox):
            errors.append(f"Annotation {aid}: bbox must contain four finite numbers [x,y,width,height].")
            continue
        x, y, width, height = bbox
        if width <= 0 or height <= 0:
            errors.append(f"Annotation {aid}: bbox width and height must be positive.")
            continue
        im = image_by_id.get(image_id)
        if im:
            iw, ih = im.get("width"), im.get("height")
            if (_is_number(iw) and _is_number(ih)
                    and (x < 0 or y < 0 or x + width > iw or y + height > ih)):
                errors.append(f"Annotation {aid}: bbox outside image bounds.")

    print(f"images={len(data['images'])} annotations={len(data['annotations'])} categories={len(data['categories'])}")
    print("instances_per_category_id=" + json.dumps(dict(counts), sort_keys=True))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--images", type=Path, required=True)
    args = parser.parse_args()
    errors = validate(args.annotations, args.images)
    if errors:
        print("\\n".join("ERROR: " + error for error in errors))
        return 1
    print("COCO basic validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
