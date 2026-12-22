#!/usr/bin/env python3
"""Audit annotation coverage and geometry in a COCO draft; never changes input."""
import argparse
import json
import math
from collections import Counter
from pathlib import Path


def intersection_over_union(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    left, top = max(ax, bx), max(ay, by)
    right, bottom = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0.0, right - left) * max(0.0, bottom - top)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0 else 0.0


def audit_annotations(path, min_area_fraction=0.0005, overlap_threshold=0.9):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    images = data.get("images", [])
    annotations = data.get("annotations", [])
    categories = data.get("categories", [])
    category_names = {c.get("id"): c.get("name", str(c.get("id"))) for c in categories}
    image_by_id = {im.get("id"): im for im in images}
    counts = Counter()
    by_image = {}
    warnings = []
    for ann in annotations:
        image_id = ann.get("image_id")
        category_id = ann.get("category_id")
        counts[category_id] += 1
        by_image.setdefault(image_id, []).append(ann)
        image = image_by_id.get(image_id)
        bbox = ann.get("bbox")
        if not image or not isinstance(bbox, list) or len(bbox) != 4:
            continue
        width, height = image.get("width", 0), image.get("height", 0)
        if width and height and all(isinstance(v, (int, float)) and math.isfinite(v) for v in bbox):
            fraction = bbox[2] * bbox[3] / (width * height)
            if fraction < min_area_fraction:
                warnings.append({"type": "very_small_box", "annotation_id": ann.get("id"),
                                 "image_id": image_id, "category": category_names.get(category_id),
                                 "area_fraction": round(fraction, 8)})
    for image_id, rows in by_image.items():
        for i, first in enumerate(rows):
            for second in rows[i + 1:]:
                a, b = first.get("bbox"), second.get("bbox")
                if not (isinstance(a, list) and isinstance(b, list) and len(a) == len(b) == 4):
                    continue
                if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in a + b):
                    continue
                iou = intersection_over_union(a, b)
                if iou >= overlap_threshold:
                    same = first.get("category_id") == second.get("category_id")
                    warnings.append({"type": "high_overlap_same_class" if same else "high_overlap_different_classes",
                                     "image_id": image_id, "annotation_ids": [first.get("id"), second.get("id")],
                                     "categories": [category_names.get(first.get("category_id")),
                                                    category_names.get(second.get("category_id"))],
                                     "iou": round(iou, 5)})
    annotated = set(by_image)
    unannotated = [im.get("id") for im in images if im.get("id") not in annotated]
    class_summary = [{"category_id": c.get("id"), "name": c.get("name"),
                      "annotation_count": counts.get(c.get("id"), 0)} for c in categories]
    return {
        "image_count": len(images), "annotation_count": len(annotations),
        "annotated_image_count": len(annotated), "unannotated_image_count": len(unannotated),
        "unannotated_image_ids": unannotated, "class_summary": class_summary,
        "warnings": warnings,
        "warning_counts": dict(Counter(w["type"] for w in warnings)),
        "thresholds": {"min_area_fraction": min_area_fraction, "overlap_iou": overlap_threshold},
        "limitations": ["Geometric warnings are review cues, not proof of incorrect labels.",
                        "Missing expected components cannot be inferred without an explicit per-frame checklist."]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--min-area-fraction", type=float, default=0.0005)
    parser.add_argument("--overlap-iou", type=float, default=0.9)
    args = parser.parse_args()
    if not 0 <= args.min_area_fraction < 1 or not 0 < args.overlap_iou <= 1:
        parser.error("thresholds must be within valid ranges")
    try:
        report = audit_annotations(args.annotations, args.min_area_fraction, args.overlap_iou)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(f"images={report['image_count']} annotations={report['annotation_count']} warnings={len(report['warnings'])}")
    print(f"report={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
