#!/usr/bin/env python3
"""Convert a validated Arqueria Vision Next v2 JSON package into a draft COCO ZIP.

The output is deliberately marked as a draft: source-video provenance and final
video/session-level splits are not supplied by the Next v2 package contract.
"""
import argparse
import base64
import csv
import io
import json
import hashlib
import re
import zipfile
from pathlib import Path

try:
    from scripts.validate_next_package import validate_package
except ImportError:
    from validate_next_package import validate_package


def _pseudonym(value, namespace):
    """Create a stable, namespaced pseudonym; this is not anonymization."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing {namespace} identifier; cannot pseudonymize it.")
    digest = hashlib.sha256((namespace + ":" + value).encode("utf-8")).hexdigest()
    return namespace + "_" + digest[:24]


def _session_pseudonym(athlete_id, sequence_id):
    """Keep each athlete's session namespace distinct without exposing local IDs."""
    if not isinstance(athlete_id, str) or not athlete_id.strip():
        raise ValueError("Missing athlete identifier; cannot pseudonymize session.")
    if not isinstance(sequence_id, str) or not sequence_id.strip():
        raise ValueError("Missing sequence identifier; cannot pseudonymize session.")
    identity = json.dumps([athlete_id, sequence_id], ensure_ascii=False, separators=(",", ":"))
    return _pseudonym(identity, "session")


def convert_package(input_path, output_path):
    input_path = Path(input_path)
    output_path = Path(output_path)
    report = validate_package(input_path)
    if not report.get("ready_for_conversion"):
        raise ValueError("Package validation failed: " + "; ".join(report.get("errors", [])))

    package = json.loads(input_path.read_text(encoding="utf-8"))
    bow = package["bow"]
    profile_name = {"recurvo": "recurve", "compuesto": "compound"}[bow]
    view_names = {"frontal": "front", "lateral-left": "left_side", "lateral-right": "right_side", "superior": "top"}
    classes = package["classes"]
    category_ids = {name: index + 1 for index, name in enumerate(classes)}
    asset_by_id = {asset["id"]: asset for asset in package["assets"]}

    images, annotations, auxiliary = [], [], []
    image_ids = {}
    written_assets = {}
    asset_metadata = {}
    asset_dimensions = {}
    for ann_index, ann in enumerate(package["annotations"], start=1):
        asset_id = ann["image"]["assetId"]
        dimensions = (ann["image"]["width"], ann["image"]["height"])
        previous_dimensions = asset_dimensions.get(asset_id)
        if previous_dimensions is not None and previous_dimensions != dimensions:
            raise ValueError(f"Inconsistent image dimensions for reused asset {asset_id}: {previous_dimensions} vs {dimensions}")
        asset_dimensions[asset_id] = dimensions
        if asset_id not in image_ids:
            image_id = len(image_ids) + 1
            image_ids[asset_id] = image_id
            asset = asset_by_id[asset_id]
            match = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/]+={0,2})", asset["dataUrl"])
            raw = base64.b64decode(match.group(2), validate=True)
            extension = {"jpeg": "jpg", "png": "png", "webp": "webp"}[match.group(1)]
            filename = f"images/{bow}_frame_{image_id:06d}.{extension}"
            written_assets[filename] = raw
            asset_metadata[asset_id] = {"image_path": filename, "frame_sha256": hashlib.sha256(raw).hexdigest()}
            images.append({
                "id": image_id,
                "file_name": filename,
                "frame_sha256": hashlib.sha256(raw).hexdigest(),
                "width": ann["image"]["width"],
                "height": ann["image"]["height"],
                "frame_id": _pseudonym(ann["id"], "frame"),
                "source_video_id": ann.get("sourceVideo", {}).get("id") if isinstance(ann.get("sourceVideo"), dict) else None,
                "source_sha256": ann.get("sourceVideo", {}).get("sha256") if isinstance(ann.get("sourceVideo"), dict) else None,
                "session_id": _session_pseudonym(ann["athleteId"], ann["sequenceId"]),
                "archer_id": _pseudonym(ann["athleteId"], "archer"),
                "timestamp_ms": ann["timestampMs"],
                "archery_profile": profile_name,
                "camera_view": view_names[ann["view"]],
            })
        image_id = image_ids[asset_id]
        width, height = ann["image"]["width"], ann["image"]["height"]
        for obj_index, obj in enumerate(ann["objects"], start=1):
            box = obj["box"]
            x, y = box["x1"] * width, box["y1"] * height
            box_width = (box["x2"] - box["x1"]) * width
            box_height = (box["y2"] - box["y1"]) * height
            annotations.append({
                "id": len(annotations) + 1,
                "image_id": image_id,
                "category_id": category_ids[obj["class"]],
                "bbox": [round(x, 4), round(y, 4), round(box_width, 4), round(box_height, 4)],
                "area": round(box_width * box_height, 4),
                "iscrowd": 0,
                "attributes": {"source_annotation_id": _pseudonym(ann["id"], "annotation"),
                              "source_object_id": _pseudonym(obj["id"], "object")},
            })
            auxiliary.append({
                "image_id": image_id,
                "annotation_id": len(annotations),
                "source_annotation_id": _pseudonym(ann["id"], "annotation"),
                "source_object_id": _pseudonym(obj["id"], "object"),
                "class_name": obj["class"],
                "keypoints_normalized": obj["keypoints"],
            })

    coco = {
        "info": {
            "description": "Arqueria Vision Next v2 conversion - DRAFT",
            "version": "draft-1",
            "status": "draft_not_training_ready",
            "profile": profile_name,
        },
        "licenses": [],
        "images": images,
        "annotations": annotations,
        "categories": [{"id": category_ids[name], "name": name, "supercategory": "archery_equipment"} for name in classes],
    }
    manifest_rows = []
    manifest_by_asset = {}
    for ann in package["annotations"]:
        asset_id = ann["image"]["assetId"]
        source = ann.get("sourceVideo") or {}
        identity = (ann["athleteId"], ann["sequenceId"], ann["frameIndex"], ann["timestampMs"], ann["view"], source.get("id", ""), source.get("sha256", ""))
        previous = manifest_by_asset.get(asset_id)
        if previous is not None:
            if previous != identity:
                raise ValueError(f"Inconsistent frame metadata for reused image asset {asset_id}")
            continue
        manifest_by_asset[asset_id] = identity
        manifest_rows.append({
            "frame_id": _pseudonym(ann["id"], "frame"),
            "image_path": asset_metadata[ann["image"]["assetId"]]["image_path"],
            "frame_sha256": asset_metadata[ann["image"]["assetId"]]["frame_sha256"],
            "source_video_id": source.get("id", ""),
            "session_id": _session_pseudonym(ann["athleteId"], ann["sequenceId"]),
            "archer_id": _pseudonym(ann["athleteId"], "archer"),
            "frame_index": ann["frameIndex"],
            "timestamp_ms": ann["timestampMs"],
            "split": "quarantine",
            "review_status": "approved",
            "source_sha256": source.get("sha256", ""),
            "annotation_file": "annotations/instances_draft.json",
            "annotation_image_id": image_ids[ann["image"]["assetId"]],
            "archery_profile": profile_name,
            "camera_view": view_names[ann["view"]],
        })
    csv_buffer = io.StringIO()
    fields = ["frame_id", "source_video_id", "session_id", "archer_id", "frame_index", "timestamp_ms", "image_path", "split", "annotation_file", "annotation_image_id", "review_status", "source_sha256", "frame_sha256", "archery_profile", "camera_view"]
    writer = csv.DictWriter(csv_buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(manifest_rows)

    conversion_report = {
        "status": "draft_not_training_ready",
        "profile": profile_name,
        "source_package": "next-v2-package.json",
        "image_count": len(images),
        "annotation_count": len(annotations),
        "category_count": len(classes),
        "keypoint_records": len(auxiliary),
        "source_video_count": report.get("source_video_count", 0),
        "missing_source_video_count": report.get("missing_source_video_count", len(package["annotations"])),
        "provenance": "verified source-video SHA-256 and stable IDs are preserved when present; missing provenance is left blank and never fabricated",
        "split": "quarantine; must be reassigned by source video/session before training",
        "warnings": report.get("warnings", []),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, raw in written_assets.items():
            archive.writestr(name, raw)
        archive.writestr("annotations/instances_draft.json", json.dumps(coco, ensure_ascii=False, indent=2))
        archive.writestr("annotations/keypoints_auxiliary.json", json.dumps(auxiliary, ensure_ascii=False, indent=2))
        archive.writestr("dataset-manifest.csv", csv_buffer.getvalue())
        archive.writestr("classes.json", json.dumps({"profile": profile_name, "categories": coco["categories"]}, ensure_ascii=False, indent=2))
        archive.writestr("conversion-report.json", json.dumps(conversion_report, ensure_ascii=False, indent=2))
    return conversion_report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Next v2 package JSON")
    parser.add_argument("--output", required=True, help="Output COCO draft ZIP")
    args = parser.parse_args()
    report = convert_package(args.input, args.output)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
