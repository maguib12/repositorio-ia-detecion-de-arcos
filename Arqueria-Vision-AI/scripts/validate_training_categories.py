#!/usr/bin/env python3
"""Validate COCO category order against the proposed RT-DETRv2 class index order."""
import argparse
import json
from pathlib import Path


def load_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def build_mapping(classes_path, coco_paths):
    config = load_json(classes_path)
    classes = config.get("classes") if isinstance(config, dict) else None
    if not isinstance(classes, list) or not classes:
        raise ValueError("classes config must contain a non-empty classes list")

    expected_names = []
    expected_ids = []
    for row in classes:
        if not isinstance(row, dict):
            raise ValueError("each configured class must be an object")
        name, ident = row.get("name"), row.get("id")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("each configured class needs a non-empty name")
        if not isinstance(ident, int) or isinstance(ident, bool):
            raise ValueError("each configured class needs an integer id")
        expected_names.append(name.strip())
        expected_ids.append(ident)

    if expected_ids != list(range(len(classes))):
        raise ValueError("classes.json IDs must be contiguous from zero and follow list order")
    if len(set(expected_names)) != len(expected_names):
        raise ValueError("classes.json contains duplicate class names")

    result = {}
    for coco_path in coco_paths:
        data = load_json(coco_path)
        categories = data.get("categories") if isinstance(data, dict) else None
        if not isinstance(categories, list):
            raise ValueError(f"{coco_path}: COCO categories must be a list")
        names, ids = [], []
        for category in categories:
            if not isinstance(category, dict):
                raise ValueError(f"{coco_path}: category entries must be objects")
            name, ident = category.get("name"), category.get("id")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{coco_path}: category needs a non-empty name")
            if not isinstance(ident, int) or isinstance(ident, bool) or ident < 0:
                raise ValueError(f"{coco_path}: category needs a non-negative integer id")
            names.append(name.strip())
            ids.append(ident)
        if len(set(ids)) != len(ids) or len(set(names)) != len(names):
            raise ValueError(f"{coco_path}: duplicate category IDs or names")
        if names != expected_names:
            raise ValueError(
                f"{coco_path}: category order/names must exactly match classes.json; "
                f"expected {expected_names}, got {names}"
            )
        known = set(ids)
        for ann in data.get("annotations", []):
            if ann.get("category_id") not in known:
                raise ValueError(
                    f"{coco_path}: annotation {ann.get('id')} references unknown category_id "
                    f"{ann.get('category_id')}"
                )
        result[str(coco_path)] = {
            "category_id_to_label": {str(cat_id): index for index, cat_id in enumerate(ids)},
            "label_to_class": {str(index): name for index, name in enumerate(names)},
        }
    return {"num_classes": len(expected_names), "files": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--coco", type=Path, nargs="+", required=True)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    try:
        report = build_mapping(args.classes, args.coco)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
