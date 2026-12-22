#!/usr/bin/env python3
"""Validate per-frame component visibility checklist against COCO annotations."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def validate_checklist(checklist_path, coco_path, profiles_path, classes_path, expected_frame_profiles_path=None):
    checklist_path, coco_path, profiles_path, classes_path = map(Path, (checklist_path, coco_path, profiles_path, classes_path))
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))["profiles"]
    classes_data = json.loads(classes_path.read_text(encoding="utf-8"))
    class_rows = classes_data.get("classes")
    if not isinstance(class_rows, list) or not class_rows:
        raise ValueError("classes.json must contain a non-empty classes list")
    classes, class_ids = {}, set()
    for item in class_rows:
        if not isinstance(item, dict):
            raise ValueError("class entries must be objects")
        name, ident = item.get("name"), item.get("id")
        if (not isinstance(name, str) or not name or name != name.strip()
                or isinstance(ident, bool) or not isinstance(ident, int) or ident < 0
                or name in classes or ident in class_ids):
            raise ValueError("classes.json requires unique trimmed names and unique non-negative integer IDs")
        classes[name] = ident
        class_ids.add(ident)
    if class_ids != set(range(len(class_ids))):
        raise ValueError("classes.json class IDs must be contiguous and zero-based")
    coco = json.loads(coco_path.read_text(encoding="utf-8"))
    coco_images, coco_annotations = coco.get("images"), coco.get("annotations")
    if not isinstance(coco_images, list) or not isinstance(coco_annotations, list):
        raise ValueError("COCO images and annotations must be lists")
    image_ids = {image.get("frame_id"): image.get("id") for image in coco_images if isinstance(image, dict)}
    if len(image_ids) != len(coco_images) or any(not isinstance(frame, str) or not frame.strip() for frame in image_ids):
        raise ValueError("COCO images must have unique, non-empty frame_id values")
    valid_image_ids = set()
    for image in coco_images:
        ident = image.get("id")
        if isinstance(ident, bool) or not isinstance(ident, int) or ident in valid_image_ids:
            raise ValueError("COCO image IDs must be unique integers (booleans are invalid)")
        valid_image_ids.add(ident)
    counts = Counter()
    annotation_ids = set()
    for ann in coco_annotations:
        if not isinstance(ann, dict):
            raise ValueError("COCO annotations must contain objects")
        ident, image_id, category_id = ann.get("id"), ann.get("image_id"), ann.get("category_id")
        if (isinstance(ident, bool) or not isinstance(ident, int) or ident in annotation_ids
                or isinstance(image_id, bool) or not isinstance(image_id, int) or image_id not in valid_image_ids
                or isinstance(category_id, bool) or not isinstance(category_id, int) or category_id not in set(classes.values())):
            raise ValueError("COCO annotation IDs and image/category references must be valid unique integers")
        annotation_ids.add(ident)
        counts[(image_id, category_id)] += 1
    issues, seen = [], set()
    rows = []
    with checklist_path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = {"frame_id", "profile", "class_name", "status", "reason"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("checklist CSV requires frame_id,profile,class_name,status,reason")
        for line, row in enumerate(reader, start=2):
            frame, profile, name = (row[k].strip() for k in ("frame_id", "profile", "class_name"))
            status, reason = row["status"].strip().lower(), row["reason"].strip()
            key = (frame, profile, name)
            if key in seen:
                issues.append({"line": line, "type": "duplicate_row", "key": key})
                continue
            seen.add(key)
            if frame not in image_ids:
                issues.append({"line": line, "type": "unknown_frame", "frame_id": frame})
                continue
            if profile not in profiles:
                issues.append({"line": line, "type": "unknown_profile", "profile": profile})
                continue
            component_map = {c["class_name"]: c for c in profiles[profile]["components"]}
            if name not in component_map or name not in classes:
                issues.append({"line": line, "type": "unknown_component", "class_name": name})
                continue
            if status not in {"visible", "occluded", "out_of_frame", "not_applicable"}:
                issues.append({"line": line, "type": "invalid_status", "status": status})
                continue
            if status != "visible" and not reason:
                issues.append({"line": line, "type": "reason_required", "frame_id": frame, "class_name": name})
            count = counts[(image_ids[frame], classes[name])]
            if status == "visible" and count == 0:
                issues.append({"line": line, "type": "visible_without_annotation", "frame_id": frame, "class_name": name})
            if status != "visible" and count:
                issues.append({"line": line, "type": "annotation_for_nonvisible_component", "frame_id": frame, "class_name": name, "annotation_count": count})
            if component_map[name]["required"] == "not_applicable" and status != "not_applicable":
                issues.append({"line": line, "type": "profile_component_should_be_not_applicable", "frame_id": frame, "class_name": name})
            rows.append({"frame_id": frame, "profile": profile, "class_name": name, "status": status})
    for row in rows:
        expected = {c["class_name"] for c in profiles[row["profile"]]["components"]}
        actual = {name for frame, profile, name in seen if frame == row["frame_id"] and profile == row["profile"]}
        for missing in sorted(expected - actual):
            issues.append({"type": "missing_checklist_row", "frame_id": row["frame_id"], "profile": row["profile"], "class_name": missing})

    expected_pairs = set()
    if expected_frame_profiles_path is not None:
        with Path(expected_frame_profiles_path).open(newline="", encoding="utf-8-sig") as stream:
            expected_reader = csv.DictReader(stream)
            if not expected_reader.fieldnames or not {"frame_id", "profile"}.issubset(expected_reader.fieldnames):
                raise ValueError("expected frame profiles CSV requires frame_id,profile")
            for line, row in enumerate(expected_reader, start=2):
                frame, profile = row["frame_id"].strip(), row["profile"].strip()
                if not frame or not profile:
                    issues.append({"line": line, "type": "expected_frame_profile_empty"})
                    continue
                pair = (frame, profile)
                if pair in expected_pairs:
                    issues.append({"line": line, "type": "duplicate_expected_frame_profile", "frame_id": frame, "profile": profile})
                    continue
                expected_pairs.add(pair)
                if frame not in image_ids:
                    issues.append({"line": line, "type": "expected_unknown_frame", "frame_id": frame})
                if profile not in profiles:
                    issues.append({"line": line, "type": "expected_unknown_profile", "profile": profile})

        actual_pairs = {(r["frame_id"], r["profile"]) for r in rows}
        for frame, profile in sorted(expected_pairs - actual_pairs):
            issues.append({"type": "missing_frame_profile", "frame_id": frame, "profile": profile})
        for frame, profile in sorted(actual_pairs - expected_pairs):
            issues.append({"type": "unexpected_frame_profile", "frame_id": frame, "profile": profile})

    return {"frame_count": len({r["frame_id"] for r in rows}), "checklist_rows": len(rows),
            "issue_count": len(issues), "issues": issues,
            "status_counts": dict(Counter(r["status"] for r in rows)),
            "note": "A valid checklist verifies recorded visibility and annotation consistency, not visual correctness."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checklist", type=Path, required=True)
    parser.add_argument("--coco", type=Path, required=True)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--expected-frame-profiles", type=Path,
                        help="Optional CSV defining every expected frame_id,profile pair.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = validate_checklist(args.checklist, args.coco, args.profiles, args.classes,
                                    args.expected_frame_profiles)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(f"frames={report['frame_count']} issues={report['issue_count']} report={args.output}")
    return 1 if report["issue_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
