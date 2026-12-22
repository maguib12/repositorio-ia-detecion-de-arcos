#!/usr/bin/env python3
"""Build a conservative, consolidated report before archery detector training."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_report(classes_path, profiles_path, split_coco, warn_below=5,
                 require_checklist=True):
    classes_data = load_json(classes_path)
    profiles_data = load_json(profiles_path)
    classes = classes_data.get("classes", [])
    profiles = profiles_data.get("profiles", {})
    if not isinstance(classes, list) or not classes:
        raise ValueError("classes.json must contain a non-empty classes list")
    expected = {}
    class_names = set()
    for row in classes:
        if not isinstance(row, dict):
            raise ValueError("each configured class must be an object")
        ident, name = row.get("id"), row.get("name")
        display_name = row.get("display_name")
        if (isinstance(ident, bool) or not isinstance(ident, int) or ident < 0
                or not isinstance(name, str) or not name.strip() or name != name.strip()
                or not isinstance(display_name, str) or not display_name.strip()):
            raise ValueError("classes.json must define non-negative integer IDs and trimmed, non-empty name/display_name values")
        if ident in expected or name in class_names:
            raise ValueError("classes.json must define unique integer IDs and names")
        expected[ident] = name
        class_names.add(name)
    if set(expected) != set(range(len(expected))):
        raise ValueError("classes.json class IDs must be contiguous and zero-based")
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("component profiles must contain a non-empty profiles object")
    for profile_name, profile in profiles.items():
        if not isinstance(profile_name, str) or not profile_name.strip() or not isinstance(profile, dict):
            raise ValueError("each component profile must be a named object")
        components = profile.get("components")
        if not isinstance(components, list) or not components:
            raise ValueError(f"profile '{profile_name}' must contain a non-empty components list")
        seen_components = set()
        for component in components:
            if not isinstance(component, dict):
                raise ValueError(f"profile '{profile_name}' contains an invalid component")
            class_name = component.get("class_name")
            if not isinstance(class_name, str) or class_name not in class_names:
                raise ValueError(f"profile '{profile_name}' references unknown class '{class_name}'")
            if class_name in seen_components:
                raise ValueError(f"profile '{profile_name}' contains duplicate class '{class_name}'")
            seen_components.add(class_name)
            if component.get("required") not in {"visible_or_explain", "optional", "not_applicable"}:
                raise ValueError(f"profile '{profile_name}' has invalid requirement for '{class_name}'")
    if not {"train", "val"}.issubset(split_coco):
        raise ValueError("Both train and val COCO splits are required")

    issues = []
    totals = Counter()
    images_by_class = defaultdict(set)
    split_summary = {}
    checklist_summary = {"frames": 0, "rows": 0, "reviewed_rows": 0, "unreviewed_rows": 0}
    provenance = defaultdict(set)
    checklist_profiles = Counter()
    total_images = 0
    total_annotations = 0

    for split, raw_path in split_coco.items():
        if split not in {"train", "val", "test"}:
            issues.append({"level": "BLOCKER", "code": "unsupported_split", "message": f"Unsupported split: {split}"})
            continue
        data = load_json(raw_path)
        images, annotations, categories = data.get("images"), data.get("annotations"), data.get("categories")
        if not all(isinstance(x, list) for x in (images, annotations, categories)):
            raise ValueError(f"{split}: COCO requires images, annotations and categories lists")
        cat_map = {}
        cat_names = set()
        invalid_categories = False
        for category in categories:
            if not isinstance(category, dict):
                invalid_categories = True
                continue
            ident, name = category.get("id"), category.get("name")
            if (isinstance(ident, bool) or not isinstance(ident, int)
                    or not isinstance(name, str) or not name.strip()
                    or ident in cat_map or name.strip() in cat_names):
                invalid_categories = True
                continue
            cat_map[ident] = name.strip()
            cat_names.add(name.strip())
        if invalid_categories or cat_map != expected:
            issues.append({"level": "BLOCKER", "code": "category_contract_mismatch",
                           "message": f"{split}: COCO categories contain invalid/duplicate entries or differ from classes.json"})
        image_ids = set()
        invalid_image_ids = False
        for image in images:
            ident = image.get("id") if isinstance(image, dict) else None
            if isinstance(ident, bool) or not isinstance(ident, int) or ident in image_ids:
                invalid_image_ids = True
            else:
                image_ids.add(ident)
        if invalid_image_ids or len(image_ids) != len(images):
            issues.append({"level": "BLOCKER", "code": "duplicate_or_invalid_image_ids",
                           "message": f"{split}: image IDs must be unique integers (booleans are invalid)"})
        total_images += len(images)
        total_annotations += len(annotations)
        counts = Counter()
        annotation_ids = set()
        for image in images:
            if not isinstance(image, dict):
                continue
            ident = image.get("id")
            for field in ("source_video_id", "session_id"):
                value = str(image.get(field) or "").strip()
                if value:
                    provenance[(field, value)].add(split)
        for ann in annotations:
            if not isinstance(ann, dict):
                issues.append({"level": "BLOCKER", "code": "invalid_annotation", "message": f"{split}: annotation is not an object"})
                continue
            annotation_id = ann.get("id")
            category_id = ann.get("category_id")
            image_id = ann.get("image_id")
            if (isinstance(annotation_id, bool) or not isinstance(annotation_id, int)
                    or annotation_id in annotation_ids):
                issues.append({"level": "BLOCKER", "code": "duplicate_or_invalid_annotation_ids",
                               "message": f"{split}: annotation IDs must be unique integers; invalid/duplicate ID {annotation_id}"})
            else:
                annotation_ids.add(annotation_id)
            if (isinstance(category_id, bool) or not isinstance(category_id, int)
                    or isinstance(image_id, bool) or not isinstance(image_id, int)
                    or category_id not in cat_map or image_id not in image_ids):
                issues.append({"level": "BLOCKER", "code": "invalid_annotation_reference",
                               "message": f"{split}: annotation {annotation_id} has invalid category/image reference"})
                continue
            name = cat_map[category_id]
            if name not in expected.values():
                issues.append({"level": "BLOCKER", "code": "invalid_annotation_reference",
                               "message": f"{split}: annotation {annotation_id} has unknown category"})
                continue
            counts[name] += 1
            images_by_class[name].add((split, ann.get("image_id")))
        for name, count in counts.items():
            totals[name] += count
        checklist = data.get("info", {}).get("component_checklist") if isinstance(data.get("info"), dict) else None
        if checklist is None:
            if require_checklist:
                issues.append({"level": "BLOCKER", "code": "checklist_missing",
                               "message": f"{split}: info.component_checklist is missing"})
        elif not isinstance(checklist, list):
            issues.append({"level": "BLOCKER", "code": "checklist_invalid",
                           "message": f"{split}: info.component_checklist must be a list"})
        else:
            image_frame = {}
            invalid_frames = False
            for im in images:
                if not isinstance(im, dict):
                    invalid_frames = True
                    continue
                frame = im.get("frame_id")
                if not isinstance(frame, str) or not frame.strip() or frame in image_frame:
                    invalid_frames = True
                    continue
                image_frame[frame] = im.get("id")
            if invalid_frames:
                issues.append({"level": "BLOCKER", "code": "frame_id_invalid_or_duplicate",
                               "message": f"{split}: images must have unique non-empty frame_id strings"})
            frame_profiles = data.get("info", {}).get("frame_profiles")
            authoritative = {}
            if not isinstance(frame_profiles, list):
                issues.append({"level": "BLOCKER", "code": "frame_profiles_missing_or_invalid",
                               "message": f"{split}: info.frame_profiles must be a list with one profile per image"})
            else:
                for entry in frame_profiles:
                    if not isinstance(entry, dict):
                        issues.append({"level": "BLOCKER", "code": "frame_profile_entry_invalid",
                                       "message": f"{split}: frame_profiles entries must be objects"})
                        continue
                    frame, profile = entry.get("frame_id"), entry.get("profile")
                    if (not isinstance(frame, str) or not frame.strip() or frame not in image_frame
                            or not isinstance(profile, str) or profile not in profiles):
                        issues.append({"level": "BLOCKER", "code": "frame_profile_reference_invalid",
                                       "message": f"{split}: invalid frame/profile assignment {entry}"})
                        continue
                    if frame in authoritative:
                        issues.append({"level": "BLOCKER", "code": "frame_profile_duplicate",
                                       "message": f"{split}: frame {frame} has more than one profile assignment"})
                        continue
                    authoritative[frame] = profile
                for frame in image_frame:
                    if frame not in authoritative:
                        issues.append({"level": "BLOCKER", "code": "frame_profile_missing",
                                       "message": f"{split}: frame {frame} has no authoritative profile"})
            seen = set()
            for row in checklist:
                if not isinstance(row, dict):
                    issues.append({"level": "BLOCKER", "code": "checklist_row_invalid", "message": f"{split}: checklist row is not an object"})
                    continue
                key = (row.get("frame_id"), row.get("profile"), row.get("class_name"))
                if key in seen:
                    issues.append({"level": "BLOCKER", "code": "checklist_duplicate", "message": f"{split}: duplicate checklist row {key}"})
                    continue
                seen.add(key)
                frame_id, profile, name = key
                if frame_id in authoritative and authoritative[frame_id] != profile:
                    issues.append({"level": "BLOCKER", "code": "checklist_profile_mismatch",
                                   "message": f"{split}: checklist profile {profile} disagrees with frame profile {authoritative[frame_id]} for {frame_id}"})
                    continue
                if frame_id not in image_frame or profile not in profiles:
                    issues.append({"level": "BLOCKER", "code": "checklist_reference_invalid", "message": f"{split}: invalid frame/profile in checklist row {key}"})
                    continue
                component_names = {c.get("class_name") for c in profiles[profile].get("components", [])}
                if name not in component_names or name not in expected.values():
                    issues.append({"level": "BLOCKER", "code": "checklist_component_invalid", "message": f"{split}: invalid component {name} for {profile}"})
                    continue
                status = row.get("status")
                if status not in {"visible", "occluded", "out_of_frame", "not_applicable"}:
                    issues.append({"level": "BLOCKER", "code": "checklist_status_invalid", "message": f"{split}: invalid status for {key}"})
                    continue
                if row.get("reviewed") is not True:
                    checklist_summary["unreviewed_rows"] += 1
                    issues.append({"level": "BLOCKER", "code": "checklist_unreviewed", "message": f"{split}: checklist row not visually confirmed: {key}"})
                else:
                    checklist_summary["reviewed_rows"] += 1
                if status != "visible" and not str(row.get("reason") or "").strip():
                    issues.append({"level": "BLOCKER", "code": "checklist_reason_missing", "message": f"{split}: non-visible component lacks reason: {key}"})
                requirement = next(c.get("required") for c in profiles[profile].get("components", []) if c.get("class_name") == name)
                if (requirement == "not_applicable") != (status == "not_applicable"):
                    issues.append({"level": "BLOCKER", "code": "checklist_applicability_mismatch",
                                   "message": f"{split}: status {status} conflicts with profile requirement {requirement}: {key}"})
                count = sum(1 for ann in annotations if isinstance(ann, dict)
                            and ann.get("image_id") == image_frame[frame_id]
                            and ann.get("category_id") == next((cid for cid, n in expected.items() if n == name), None))
                if (status == "visible" and count == 0) or (status != "visible" and count > 0):
                    issues.append({"level": "BLOCKER", "code": "checklist_annotation_mismatch",
                                   "message": f"{split}: checklist and annotations disagree: {key}"})
                checklist_profiles[profile] += 1
            # Every image must have a complete checklist for its authoritative profile.
            for frame_id, profile in authoritative.items():
                expected_names = {c.get("class_name") for c in profiles[profile].get("components", [])}
                actual_names = {r.get("class_name") for r in checklist
                                if isinstance(r, dict) and r.get("frame_id") == frame_id and r.get("profile") == profile}
                for missing in sorted(expected_names - actual_names):
                    issues.append({"level": "BLOCKER", "code": "checklist_incomplete",
                                   "message": f"{split}: {frame_id}/{profile} missing {missing}"})
            pairs = {(r.get("frame_id"), r.get("profile")) for r in checklist
                     if isinstance(r, dict)
                     and r.get("frame_id") in authoritative
                     and r.get("profile") in profiles
                     and authoritative[r.get("frame_id")] == r.get("profile")}
            for frame_id, profile in pairs:
                expected_names = {c.get("class_name") for c in profiles[profile].get("components", [])}
                actual_names = {r.get("class_name") for r in checklist
                                if isinstance(r, dict) and r.get("frame_id") == frame_id and r.get("profile") == profile}
                for missing in sorted(expected_names - actual_names):
                    issues.append({"level": "BLOCKER", "code": "checklist_incomplete",
                                   "message": f"{split}: {frame_id}/{profile} missing {missing}"})
            checklist_summary["rows"] += len(checklist)
            checklist_summary["frames"] += len({r.get("frame_id") for r in checklist if isinstance(r, dict)})
        split_summary[split] = {"images": len(images), "annotations": len(annotations),
                                "class_instances": {name: counts.get(name, 0) for name in expected.values()}}

    for (field, value), splits in provenance.items():
        if len(splits) > 1:
            issues.append({"level": "BLOCKER", "code": "split_leakage",
                           "message": f"{field} '{value}' occurs in {sorted(splits)}"})
    class_summary = []
    for name in expected.values():
        count = totals[name]
        class_summary.append({"name": name, "instances": count, "images_with_class": len(images_by_class[name])})
        if count == 0:
            issues.append({"level": "BLOCKER", "code": "class_absent",
                           "message": f"Configured class '{name}' has no instances in supplied splits"})
        elif count < warn_below:
            issues.append({"level": "WARNING", "code": "class_low_support",
                           "message": f"Class '{name}' has only {count} instances; review support before training"})
    if total_images == 0 or total_annotations == 0:
        issues.append({"level": "BLOCKER", "code": "empty_dataset", "message": "No images or annotations available for training"})
    if not any(i["level"] == "BLOCKER" for i in issues):
        issues.append({"level": "INFO", "code": "visual_quality_not_proven",
                       "message": "Automated checks cannot establish label correctness, representativeness or statistical sufficiency; perform expert visual review."})
    blockers = sum(i["level"] == "BLOCKER" for i in issues)
    warnings = sum(i["level"] == "WARNING" for i in issues)
    return {"schema_version": "1.0.0", "status": "BLOCKED" if blockers else ("READY_WITH_WARNINGS" if warnings else "READY"),
            "ready": blockers == 0, "summary": {"images": total_images, "annotations": total_annotations,
            "configured_classes": len(expected), "blockers": blockers, "warnings": warnings},
            "splits": split_summary, "classes": class_summary,
            "checklist": checklist_summary, "checklist_rows_by_profile": dict(checklist_profiles),
            "issues": issues, "limitations": [
                "READY means structural gates passed; it is not a guarantee of model quality or enough data.",
                "Low class counts are warnings, not universal statistical thresholds.",
                "Image sharpness, exposure, duplicate-frame review and visual label correctness require separate review.",
                "Split leakage is checked from source_video_id and session_id fields embedded in COCO images; missing provenance is not inferred.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--split-coco", action="append", required=True, metavar="SPLIT=PATH")
    parser.add_argument("--warn-below", type=int, default=5,
                        help="Warn when a class has fewer instances; 0 disables low-support warnings.")
    parser.add_argument("--allow-missing-checklist", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    if args.warn_below < 0:
        parser.error("--warn-below must be non-negative")
    splits = {}
    for item in args.split_coco:
        if "=" not in item:
            parser.error("--split-coco must use SPLIT=PATH")
        split, path = item.split("=", 1)
        if split in splits:
            parser.error(f"duplicate split: {split}")
        splits[split] = Path(path)
    try:
        report = build_report(args.classes, args.profiles, splits, args.warn_below,
                              not args.allow_missing_checklist)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
