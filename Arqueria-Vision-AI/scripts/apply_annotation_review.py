#!/usr/bin/env python3
"""Apply a human annotation-review CSV to a COCO dataset without changing its source."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

STATUSES = {"pendiente", "correcta", "corregir", "descartar"}
CSV_FIELDS = {"annotation_id", "image_id", "file_name", "category", "status"}


def load_review(path):
    decisions = {}
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not CSV_FIELDS.issubset(reader.fieldnames):
            raise ValueError("review CSV must contain: " + ", ".join(sorted(CSV_FIELDS)))
        for line, row in enumerate(reader, start=2):
            raw_id = (row.get("annotation_id") or "").strip()
            if not raw_id:
                raise ValueError(f"empty annotation_id at CSV line {line}")
            if raw_id in decisions:
                raise ValueError(f"duplicate annotation_id in review CSV: {raw_id}")
            status = (row.get("status") or "").strip().lower()
            if status not in STATUSES:
                raise ValueError(f"unknown status {status!r} at CSV line {line}")
            decisions[raw_id] = {
                "status": status,
                "image_id": (row.get("image_id") or "").strip(),
                "file_name": (row.get("file_name") or "").strip(),
                "category": (row.get("category") or "").strip(),
                "line": line,
            }
    return decisions


def apply_review(coco_path, review_csv, clean_output, pending_output, summary_output):
    source = Path(coco_path).resolve()
    outputs = [Path(p).resolve() for p in (clean_output, pending_output, summary_output)]
    if len(set(outputs)) != len(outputs):
        raise ValueError("output paths must be different")
    if source in outputs:
        raise ValueError("an output path cannot overwrite the source COCO file")

    data = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not all(isinstance(data.get(k), list) for k in ("images", "annotations", "categories")):
        raise ValueError("COCO requires images, annotations, and categories lists")

    ann_by_id = {}
    for ann in data["annotations"]:
        if "id" not in ann:
            raise ValueError("every COCO annotation must have an id")
        key = str(ann["id"])
        if key in ann_by_id:
            raise ValueError(f"duplicate annotation id in COCO: {key}")
        ann_by_id[key] = ann

    decisions = load_review(review_csv)
    unknown = sorted(set(decisions) - set(ann_by_id))
    if unknown:
        raise ValueError("review CSV references annotation IDs absent from COCO: " + ", ".join(unknown))

    image_by_id = {str(im.get("id")): im for im in data["images"]}
    category_by_id = {str(cat.get("id")): cat for cat in data["categories"]}
    clean, pending = [], []
    counts = Counter()
    for ann in data["annotations"]:
        key = str(ann["id"])
        decision = decisions.get(key)
        status = decision["status"] if decision else "pendiente"
        counts[status] += 1
        if decision:
            image = image_by_id.get(str(ann.get("image_id")), {})
            category = category_by_id.get(str(ann.get("category_id")), {})
            if decision["image_id"] and decision["image_id"] != str(ann.get("image_id")):
                raise ValueError(f"image_id mismatch for annotation {key}")
            if decision["file_name"] and decision["file_name"] != str(image.get("file_name", "")):
                raise ValueError(f"file_name mismatch for annotation {key}")
            if decision["category"] and decision["category"] != str(category.get("name", "")):
                raise ValueError(f"category mismatch for annotation {key}")
        if status == "correcta":
            clean.append(ann)
        else:
            image = image_by_id.get(str(ann.get("image_id")), {})
            category = category_by_id.get(str(ann.get("category_id")), {})
            pending.append({
                "annotation_id": ann["id"], "image_id": ann.get("image_id"),
                "file_name": image.get("file_name", ""), "category": category.get("name", ""),
                "status": status,
            })

    cleaned = dict(data)
    cleaned["annotations"] = clean
    summary = {
        "source": str(source),
        "total_annotations": len(data["annotations"]),
        "included_correct": len(clean),
        "excluded": len(pending),
        "counts_by_status": {status: counts.get(status, 0) for status in sorted(STATUSES)},
        "images_preserved": len(data["images"]),
        "categories_preserved": len(data["categories"]),
        "policy": "Only status 'correcta' is included; all other statuses are excluded.",
    }
    for path in outputs:
        path.parent.mkdir(parents=True, exist_ok=True)
    outputs[0].write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with outputs[1].open("w", encoding="utf-8", newline="") as stream:
        fields = ["annotation_id", "image_id", "file_name", "category", "status"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(pending)
    outputs[2].write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coco", type=Path, required=True)
    parser.add_argument("--review-csv", type=Path, required=True)
    parser.add_argument("--clean-output", type=Path, default=Path("reports/clean-coco.json"))
    parser.add_argument("--pending-output", type=Path, default=Path("reports/review-pending.csv"))
    parser.add_argument("--summary-output", type=Path, default=Path("reports/review-summary.json"))
    args = parser.parse_args()
    try:
        summary = apply_review(args.coco, args.review_csv, args.clean_output, args.pending_output, args.summary_output)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
