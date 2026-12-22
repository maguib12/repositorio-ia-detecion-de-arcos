#!/usr/bin/env python3
"""Validate an exported archery COCO annotation draft without modifying it."""
import argparse
import json
import math
from pathlib import Path


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_draft(annotation_path, image_root, classes_path=None, check_files=True):
    errors = []
    try:
        data = json.loads(Path(annotation_path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [f"Cannot read annotation JSON: {exc}"]
    if not isinstance(data, dict):
        return ["COCO draft must be a JSON object."]
    for key in ("images", "annotations", "categories"):
        if not isinstance(data.get(key), list):
            errors.append(f"Missing or invalid '{key}' list.")
    if errors:
        return errors

    def index_rows(key):
        ids, by_id = set(), {}
        for pos, row in enumerate(data[key]):
            if not isinstance(row, dict):
                errors.append(f"{key}[{pos}] must be an object.")
                continue
            ident = row.get("id")
            if not isinstance(ident, int) or isinstance(ident, bool):
                errors.append(f"{key}[{pos}] has an invalid integer id.")
            elif ident in ids:
                errors.append(f"Duplicate {key} id: {ident}.")
            else:
                ids.add(ident)
                by_id[ident] = row
        return by_id

    images = index_rows("images")
    categories = index_rows("categories")
    annotations = index_rows("annotations")

    frame_ids = set()
    root = Path(image_root).resolve()
    for ident, image in images.items():
        frame_id = image.get("frame_id")
        if not isinstance(frame_id, str) or not frame_id.strip():
            errors.append(f"Image {ident} has no frame_id provenance.")
        elif frame_id in frame_ids:
            errors.append(f"Duplicate frame_id provenance: {frame_id}.")
        else:
            frame_ids.add(frame_id)
        name = image.get("file_name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"Image {ident} has no valid file_name.")
        else:
            candidate = (root / name).resolve()
            if candidate == root or root not in candidate.parents:
                errors.append(f"Image {ident}: file_name escapes image root.")
            elif check_files and not candidate.is_file():
                errors.append(f"Image {ident}: image file does not exist: {name}.")
        width, height = image.get("width"), image.get("height")
        if (not isinstance(width, int) or isinstance(width, bool) or width <= 0
                or not isinstance(height, int) or isinstance(height, bool) or height <= 0):
            errors.append(f"Image {ident}: width and height must be positive integers.")

    category_names = set()
    for ident, category in categories.items():
        name = category.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append(f"Category {ident} has no valid name.")
        elif name in category_names:
            errors.append(f"Duplicate category name: {name}.")
        else:
            category_names.add(name)

    if classes_path:
        try:
            expected_data = json.loads(Path(classes_path).read_text(encoding="utf-8"))
            expected_rows = expected_data["classes"]
            expected = {row["id"]: row["name"] for row in expected_rows}
            actual = {ident: row.get("name") for ident, row in categories.items()}
            if actual != expected:
                errors.append("COCO categories do not exactly match the configured class IDs and names.")
        except (OSError, UnicodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
            errors.append(f"Cannot validate configured classes: {exc}")

    for ident, ann in annotations.items():
        image_id, category_id = ann.get("image_id"), ann.get("category_id")
        if not isinstance(image_id, int) or isinstance(image_id, bool) or image_id not in images:
            errors.append(f"Annotation {ident}: unknown or invalid image_id {image_id}.")
            continue
        if (not isinstance(category_id, int) or isinstance(category_id, bool)
                or category_id not in categories):
            errors.append(f"Annotation {ident}: unknown or invalid category_id {category_id}.")
        bbox = ann.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4 or not all(finite_number(v) for v in bbox):
            errors.append(f"Annotation {ident}: bbox must contain four finite numbers [x,y,width,height].")
            continue
        x, y, width, height = bbox
        if x < 0 or y < 0 or width <= 0 or height <= 0:
            errors.append(f"Annotation {ident}: bbox coordinates must be non-negative with positive dimensions.")
            continue
        image = images[image_id]
        iw, ih = image.get("width"), image.get("height")
        if (isinstance(iw, int) and isinstance(ih, int)
                and (x + width > iw + 1e-6 or y + height > ih + 1e-6)):
            errors.append(f"Annotation {ident}: bbox outside image bounds.")
        area = ann.get("area")
        if not finite_number(area) or area <= 0 or not math.isclose(area, width * height, rel_tol=1e-5, abs_tol=1e-3):
            errors.append(f"Annotation {ident}: area must equal bbox width multiplied by height.")
        crowd = ann.get("iscrowd")
        if crowd not in (0, 1) or isinstance(crowd, bool):
            errors.append(f"Annotation {ident}: iscrowd must be integer 0 or 1.")

    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--images", type=Path, required=True, help="Dataset image root.")
    parser.add_argument("--classes", type=Path, help="Optional classes.json to enforce exact taxonomy.")
    parser.add_argument("--skip-file-check", action="store_true")
    args = parser.parse_args()
    errors = validate_draft(args.annotations, args.images, args.classes, not args.skip_file_check)
    if errors:
        print("\n".join("ERROR: " + error for error in errors))
        return 1
    print("Annotation draft validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
