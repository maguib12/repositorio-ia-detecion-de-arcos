#!/usr/bin/env python3
"""Fail-closed readiness gate joining manifest rows, COCO files, image files and splits."""
import argparse
import csv
import json
from pathlib import Path

from scripts.validate_coco import validate as validate_coco
from scripts.validate_training_categories import build_mapping
from scripts.validate_manifest import validate_manifest


def readiness_gate(classes_path, root, manifest_path, split_coco, image_root):
    root = Path(root).resolve()
    manifest_path = Path(manifest_path).resolve()
    image_root = Path(image_root).resolve()
    errors = []

    errors.extend(validate_manifest(manifest_path, root, check_files=True))
    if errors:
        return {"ready": False, "errors": errors}

    split_paths = {}
    for split, raw_path in split_coco.items():
        if split not in {"train", "val", "test"}:
            errors.append(f"Unsupported split '{split}'.")
            continue
        path = Path(raw_path)
        path = path.resolve() if path.is_absolute() else (root / path).resolve()
        if root not in path.parents:
            errors.append(f"{split}: COCO file escapes dataset root.")
            continue
        split_paths[split] = path

    if errors:
        return {"ready": False, "errors": errors}

    try:
        mapping = build_mapping(classes_path, list(split_paths.values()))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"ready": False, "errors": [str(exc)]}

    coco_index = {}
    for split, path in split_paths.items():
        coco_errors = validate_coco(path, image_root)
        errors.extend(f"{split}: {message}" for message in coco_errors)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"{split}: cannot read COCO file: {exc}")
            continue
        images = {}
        for image in data.get("images", []):
            if isinstance(image, dict) and isinstance(image.get("id"), int):
                images[image["id"]] = image.get("file_name")
        coco_index[split] = images

    manifest_seen = set()
    rows_by_split = {split: 0 for split in split_paths}
    if not errors:
        with manifest_path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            for line, row in enumerate(reader, start=2):
                split = row["split"].strip().lower()
                if split == "quarantine":
                    continue
                if split not in split_paths:
                    errors.append(f"CSV line {line}: split '{split}' has no matching COCO file.")
                    continue
                status = row["review_status"].strip().lower()
                if status != "approved":
                    errors.append(f"CSV line {line}: {split} frame is not approved (status={status}).")
                    continue
                try:
                    annotation_file = (root / row["annotation_file"]).resolve()
                    image_id = int(row["annotation_image_id"])
                except (ValueError, TypeError):
                    errors.append(f"CSV line {line}: invalid annotation_file or annotation_image_id.")
                    continue
                if annotation_file != split_paths[split]:
                    errors.append(f"CSV line {line}: annotation_file does not match split '{split}'.")
                    continue
                key = (split, image_id)
                if key in manifest_seen:
                    errors.append(f"CSV line {line}: duplicate manifest link for {split} image_id {image_id}.")
                    continue
                manifest_seen.add(key)
                rows_by_split[split] += 1
                coco_name = coco_index.get(split, {}).get(image_id)
                if coco_name is None:
                    errors.append(f"CSV line {line}: image_id {image_id} not found in {split} COCO file.")
                    continue
                manifest_image = (root / row["image_path"]).resolve()
                expected_image = (image_root / coco_name).resolve()
                if manifest_image != expected_image:
                    errors.append(
                        f"CSV line {line}: image_path does not match COCO file_name for image_id {image_id}."
                    )

    for split, images in coco_index.items():
        missing = set(images) - {image_id for s, image_id in manifest_seen if s == split}
        if missing:
            errors.append(f"{split}: {len(missing)} COCO images have no approved manifest row.")

    return {
        "ready": not errors,
        "errors": errors,
        "splits": {split: {"coco_images": len(coco_index.get(split, {})),
                           "approved_manifest_rows": rows_by_split[split]}
                   for split in split_paths},
        "num_classes": mapping["num_classes"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--image-root", type=Path, required=True)
    parser.add_argument("--split-coco", action="append", required=True, metavar="SPLIT=PATH",
                        help="COCO file for train, val or test; repeat once per split.")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()

    split_coco = {}
    for item in args.split_coco:
        if "=" not in item:
            parser.error("--split-coco must use SPLIT=PATH")
        split, path = item.split("=", 1)
        if split in split_coco:
            parser.error(f"duplicate split: {split}")
        split_coco[split] = path

    report = readiness_gate(args.classes, args.root, args.manifest, split_coco, args.image_root)
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
