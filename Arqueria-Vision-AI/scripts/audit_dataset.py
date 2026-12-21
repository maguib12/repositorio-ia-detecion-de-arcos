#!/usr/bin/env python3
"""Audit COCO categories, class coverage, empty images, and manifest links."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


def load_json(path):
    with Path(path).open(encoding="utf-8") as handle:
        return json.load(handle)


def load_classes(path):
    data = load_json(path)
    rows = data.get("classes") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("classes config must contain a 'classes' list")
    result = {}
    ids = set()
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise ValueError("each class must be an object with a string name")
        name, ident = row["name"].strip(), row.get("id")
        if not name or not isinstance(ident, int) or isinstance(ident, bool):
            raise ValueError("each class needs a non-empty name and integer id")
        if name in result or ident in ids:
            raise ValueError("duplicate class name or id in classes config")
        result[name] = {"id": ident, "display_name": row.get("display_name", name)}
        ids.add(ident)
    return result


def audit(classes_path, coco_paths, root, manifest_path=None):
    root = Path(root).resolve()
    classes = load_classes(classes_path)
    class_by_name = {name: info for name, info in classes.items()}
    totals = Counter()
    image_totals = Counter()
    empty_images = []
    coco_categories = {}
    coco_image_ids = {}
    issues = []
    coco_files = {}

    for coco_arg in coco_paths:
        coco_path = Path(coco_arg)
        if not coco_path.is_absolute():
            coco_path = root / coco_path
        coco_path = coco_path.resolve()
        data = load_json(coco_path)
        if not all(isinstance(data.get(k), list) for k in ("images", "annotations", "categories")):
            raise ValueError(f"{coco_path}: COCO requires images, annotations, and categories lists")
        rel = str(coco_path.relative_to(root)) if root in coco_path.parents else str(coco_path)
        coco_files[rel] = {"images": len(data["images"]), "annotations": len(data["annotations"])}
        id_to_name = {}
        for cat in data["categories"]:
            if not isinstance(cat, dict) or not isinstance(cat.get("id"), int) or not isinstance(cat.get("name"), str):
                issues.append(f"{rel}: invalid category row")
                continue
            id_to_name[cat["id"]] = cat["name"]
            coco_categories.setdefault(cat["name"], set()).add(cat["id"])
            if cat["name"] not in class_by_name:
                issues.append(f"{rel}: COCO category '{cat['name']}' is not in classes.json")
        for name in classes:
            if name not in id_to_name.values():
                # Report per file; zero-count classes remain explicit in output.
                pass

        counts = Counter()
        images_with_class = defaultdict(set)
        image_ids = {im.get("id") for im in data["images"] if isinstance(im, dict)}
        coco_image_ids[rel] = image_ids
        for ann in data["annotations"]:
            if not isinstance(ann, dict):
                issues.append(f"{rel}: annotation row is not an object")
                continue
            name = id_to_name.get(ann.get("category_id"))
            if name is None:
                issues.append(f"{rel}: annotation {ann.get('id')} references unknown category_id {ann.get('category_id')}")
                continue
            if ann.get("image_id") not in image_ids:
                issues.append(f"{rel}: annotation {ann.get('id')} references unknown image_id {ann.get('image_id')}")
            counts[name] += 1
            images_with_class[name].add(ann.get("image_id"))
        for name in classes:
            totals[name] += counts[name]
            image_totals[name] += len(images_with_class[name])
        annotated_ids = {ann.get("image_id") for ann in data["annotations"] if isinstance(ann, dict)}
        for im in data["images"]:
            if isinstance(im, dict) and im.get("id") not in annotated_ids:
                empty_images.append({"annotation_file": rel, "image_id": im.get("id"),
                                     "file_name": im.get("file_name")})

    for name in classes:
        if name not in coco_categories:
            issues.append(f"Class '{name}' from classes.json is absent from all COCO files")

    manifest_links = {"rows": 0, "matched": 0, "unmatched": []}
    if manifest_path:
        with Path(manifest_path).open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            required = {"annotation_file", "annotation_image_id"}
            if not reader.fieldnames or not required.issubset(reader.fieldnames):
                raise ValueError("manifest requires annotation_file and annotation_image_id columns")
            for line, row in enumerate(reader, start=2):
                manifest_links["rows"] += 1
                raw = row.get("annotation_file", "").strip()
                try:
                    p = Path(raw)
                    resolved = (root / p).resolve() if not p.is_absolute() else p.resolve()
                    rel = str(resolved.relative_to(root))
                    image_id = int(row.get("annotation_image_id", ""))
                except (ValueError, OSError):
                    manifest_links["unmatched"].append({"line": line, "reason": "invalid path or annotation_image_id"})
                    continue
                if rel not in coco_image_ids or image_id not in coco_image_ids[rel]:
                    manifest_links["unmatched"].append({"line": line, "annotation_file": rel,
                                                        "annotation_image_id": image_id})
                else:
                    manifest_links["matched"] += 1

    rows = []
    for name, info in classes.items():
        rows.append({"class_id": info["id"], "class_name": name,
                     "display_name": info["display_name"], "instances": totals[name],
                     "images_with_class": image_totals[name]})
    return {"schema_version": "1.0.0", "classes": rows, "coco_files": coco_files,
            "empty_images": empty_images, "empty_image_count": len(empty_images),
            "manifest_links": manifest_links, "issues": issues,
            "summary": {"configured_classes": len(classes),
                        "classes_with_zero_instances": sum(1 for n in classes if totals[n] == 0),
                        "total_instances": sum(totals.values())}}


def write_report(report, json_out, csv_out):
    Path(json_out).parent.mkdir(parents=True, exist_ok=True)
    Path(csv_out).parent.mkdir(parents=True, exist_ok=True)
    Path(json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with Path(csv_out).open("w", newline="", encoding="utf-8") as handle:
        fields = ["class_id", "class_name", "display_name", "instances", "images_with_class"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(report["classes"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--coco", type=Path, nargs="+", required=True)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--json-out", type=Path, default=Path("reports/dataset-audit.json"))
    parser.add_argument("--csv-out", type=Path, default=Path("reports/class-coverage.csv"))
    args = parser.parse_args()
    try:
        report = audit(args.classes, args.coco, args.root, args.manifest)
        write_report(report, args.json_out, args.csv_out)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report["summary"], ensure_ascii=False))
    print(f"empty_images={report['empty_image_count']} issues={len(report['issues'])}")
    print(f"JSON report: {args.json_out}; CSV report: {args.csv_out}")
    return 1 if report["issues"] or report["manifest_links"]["unmatched"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
