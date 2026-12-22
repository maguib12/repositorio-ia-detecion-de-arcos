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
    classes = {item["name"]: item["id"] for item in classes_data["classes"]}
    coco = json.loads(coco_path.read_text(encoding="utf-8"))
    image_ids = {image.get("frame_id"): image.get("id") for image in coco.get("images", [])}
    if None in image_ids or len(image_ids) != len(coco.get("images", [])):
        raise ValueError("COCO images must have unique, non-empty frame_id values")
    counts = Counter((ann.get("image_id"), ann.get("category_id")) for ann in coco.get("annotations", []))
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
    parser.add_argument("--expected-frame-profiles", type=Path,\n                        help="Optional CSV defining every expected frame_id,profile pair.")\n    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = validate_checklist(args.checklist, args.coco, args.profiles, args.classes,\n                                    args.expected_frame_profiles)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(f"frames={report['frame_count']} issues={report['issue_count']} report={args.output}")
    return 1 if report["issue_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
