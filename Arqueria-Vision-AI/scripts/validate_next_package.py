#!/usr/bin/env python3
"""Validate an Arqueria Vision Next v2 training package without converting it."""
import argparse
import base64
import binascii
import json
import re
from pathlib import Path

FORMAT = "arqueria-vision-equipment-annotations"
CLASSES = {
    "recurvo": ["string", "upperLimb", "lowerLimb", "riser", "grip", "arrow",
                "arrowRest", "nockingPoint", "stabilizer", "longStabilizer",
                "sideStabilizer", "sight", "clicker", "plunger", "fingerTab",
                "stringServing"],
    "compuesto": ["string", "upperLimb", "lowerLimb", "riser", "grip", "arrow",
                  "arrowRest", "nockingPoint", "stabilizer", "longStabilizer",
                  "sideStabilizer", "upperCable", "lowerCable", "upperCam",
                  "lowerCam", "sight", "peepSight", "dLoop", "releaseAid",
                  "cableGuard", "cableSlide", "idlerWheel", "limbBolt",
                  "stringServing"],
}
DATA_URL = re.compile(r"^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/]+={0,2})$")


def validate_package(path):
    errors, warnings = [], []
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {"ready_for_conversion": False, "errors": [f"Cannot read package: {exc}"]}
    if not isinstance(data, dict):
        return {"ready_for_conversion": False, "errors": ["Package must be a JSON object."]}
    if data.get("format") != FORMAT or data.get("formatVersion") != 2:
        errors.append("Unsupported package format/version; expected arqueria-vision-equipment-annotations v2.")
    bow = data.get("bow")
    if bow not in CLASSES:
        errors.append("Invalid bow modality.")
    expected = CLASSES.get(bow, [])
    if data.get("classes") != expected:
        errors.append("Package classes do not exactly match the Next v2 taxonomy for this modality.")
    if data.get("partition") != "quarantine":
        errors.append("Next v2 packages must remain in quarantine; training splits are assigned by the external pipeline.")
    if data.get("splitUnit") != "external-video-session":
        errors.append("Unexpected splitUnit; expected external-video-session.")
    annotations, assets = data.get("annotations"), data.get("assets")
    if not isinstance(annotations, list):
        errors.append("annotations must be a list.")
        annotations = []
    if not isinstance(assets, list):
        errors.append("assets must be a list.")
        assets = []
    asset_by_id = {}
    for index, asset in enumerate(assets):
        if not isinstance(asset, dict):
            errors.append(f"assets[{index}] must be an object.")
            continue
        ident = asset.get("id")
        if not isinstance(ident, str) or not ident:
            errors.append(f"assets[{index}] has no valid id.")
            continue
        if ident in asset_by_id:
            errors.append(f"Duplicate asset id: {ident}.")
            continue
        asset_by_id[ident] = asset
        match = DATA_URL.fullmatch(asset.get("dataUrl", "")) if isinstance(asset.get("dataUrl"), str) else None
        if not match:
            errors.append(f"Asset {ident} has an unsupported or malformed image data URL.")
            continue
        try:
            raw = base64.b64decode(match.group(2), validate=True)
            signatures = {
                "jpeg": raw.startswith(b"\xff\xd8\xff"),
                "png": raw.startswith(b"\x89PNG\r\n\x1a\n"),
                "webp": len(raw) >= 12 and raw.startswith(b"RIFF") and raw[8:12] == b"WEBP",
            }
            if not raw or not signatures.get(match.group(1), False):
                errors.append(f"Asset {ident} bytes do not match declared image format.")
        except (ValueError, binascii.Error):
            errors.append(f"Asset {ident} contains invalid Base64.")
    annotation_ids = set()
    source_by_sequence = {}
    missing_source_count = 0
    for index, ann in enumerate(annotations):
        prefix = f"annotations[{index}]"
        if not isinstance(ann, dict):
            errors.append(f"{prefix} must be an object.")
            continue
        ident = ann.get("id")
        if not isinstance(ident, str) or not ident or ident in annotation_ids:
            errors.append(f"{prefix} has a missing or duplicate annotation id.")
        annotation_ids.add(ident)
        if ann.get("bow") != bow:
            errors.append(f"{prefix} modality differs from package modality.")
        source = ann.get("sourceVideo")
        if source is None:
            missing_source_count += 1
        elif not isinstance(source, dict):
            errors.append(f"{prefix} sourceVideo must be an object or null.")
        else:
            source_hash = source.get("sha256")
            source_id = source.get("id")
            if not isinstance(source_hash, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", source_hash):
                errors.append(f"{prefix} sourceVideo.sha256 must be a 64-character SHA-256 hex digest.")
            elif source_id != "sha256:" + source_hash.lower():
                errors.append(f"{prefix} sourceVideo.id must match sourceVideo.sha256.")
            else:
                source_key = (ann.get("sequenceId"), ann.get("athleteId"))
                previous_source = source_by_sequence.get(source_key)
                if previous_source is not None and previous_source != source_hash.lower():
                    errors.append(f"{prefix} source-video hash conflicts with another annotation in the same sequence.")
                source_by_sequence[source_key] = source_hash.lower()
            for field in ("size", "durationMs"):
                value = source.get(field)
                if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0):
                    errors.append(f"{prefix} sourceVideo.{field} must be a non-negative number or null.")
            mime = source.get("mimeType")
            if mime is not None and (not isinstance(mime, str) or not mime.startswith("video/")):
                errors.append(f"{prefix} sourceVideo.mimeType must be a video MIME type or null.")
        review = ann.get("review")
        if not isinstance(review, dict) or review.get("status") != "approved":
            errors.append(f"{prefix} is not human-approved.")
        image = ann.get("image") if isinstance(ann.get("image"), dict) else {}
        asset_id = image.get("assetId")
        if image.get("assetIncluded") is not True or asset_id not in asset_by_id:
            errors.append(f"{prefix} has no resolvable image asset.")
        for field in ("width", "height"):
            value = image.get(field)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                errors.append(f"{prefix} image {field} must be a positive integer.")
        if not isinstance(ann.get("athleteId"), str) or not ann["athleteId"].strip():
            errors.append(f"{prefix} has no athleteId.")
        if not isinstance(ann.get("sequenceId"), str) or not ann["sequenceId"].strip():
            errors.append(f"{prefix} has no sequenceId.")
        if not isinstance(ann.get("frameIndex"), int) or isinstance(ann.get("frameIndex"), bool) or ann["frameIndex"] < 0:
            errors.append(f"{prefix} has invalid frameIndex.")
        if not isinstance(ann.get("timestampMs"), (int, float)) or isinstance(ann.get("timestampMs"), bool) or ann["timestampMs"] < 0:
            errors.append(f"{prefix} has invalid timestampMs.")
        if ann.get("view") not in {"lateral-left", "lateral-right", "frontal", "superior"}:
            errors.append(f"{prefix} has unsupported view.")
        objects = ann.get("objects")
        if not isinstance(objects, list) or not objects:
            errors.append(f"{prefix} must contain at least one equipment object.")
            continue
        object_ids = set()
        for obj_index, obj in enumerate(objects):
            op = f"{prefix}.objects[{obj_index}]"
            if not isinstance(obj, dict):
                errors.append(f"{op} must be an object.")
                continue
            oid = obj.get("id")
            if not isinstance(oid, str) or not oid or oid in object_ids:
                errors.append(f"{op} has a missing or duplicate id.")
            object_ids.add(oid)
            if obj.get("class") not in expected:
                errors.append(f"{op} has class not allowed for {bow}: {obj.get('class')}.")
            box = obj.get("box")
            if not isinstance(box, dict) or not all(isinstance(box.get(k), (int, float)) and not isinstance(box.get(k), bool) for k in ("x1", "y1", "x2", "y2")):
                errors.append(f"{op} has invalid normalized box.")
            elif not (0 <= box["x1"] < box["x2"] <= 1 and 0 <= box["y1"] < box["y2"] <= 1):
                errors.append(f"{op} box is outside normalized image bounds.")
            points = obj.get("keypoints")
            if not isinstance(points, list) or len(points) < 2:
                errors.append(f"{op} requires at least two keypoints.")
            else:
                names = set()
                for point in points:
                    if not isinstance(point, dict) or not isinstance(point.get("name"), str) or not point["name"].strip():
                        errors.append(f"{op} has invalid keypoint name.")
                        continue
                    if point["name"] in names:
                        errors.append(f"{op} has duplicate keypoint name {point['name']}.")
                    names.add(point["name"])
                    x, y = point.get("x"), point.get("y")
                    if (not isinstance(x, (int, float)) or isinstance(x, bool) or
                        not isinstance(y, (int, float)) or isinstance(y, bool) or
                        not 0 <= x <= 1 or not 0 <= y <= 1 or
                        point.get("visibility") not in {"visible", "occluded", "not-visible"}):
                        errors.append(f"{op} has invalid normalized keypoint.")
    missing = data.get("missingAssets", [])
    if missing:
        errors.append(f"Package declares {len(missing)} missing image asset(s).")
    if not annotations:
        errors.append("Package contains no approved annotations.")
    manifest = data.get("manifest")
    if not isinstance(manifest, dict):
        warnings.append("manifest is missing or is not an object.")
    else:
        if manifest.get("assetCount") != len(asset_by_id):
            warnings.append("manifest.assetCount does not match unique assets.")
        if manifest.get("annotationCount") != len(annotations):
            warnings.append("manifest.annotationCount does not match annotations.")
    if missing_source_count:
        warnings.append(f"{missing_source_count} annotation(s) have no verified source-video provenance; those records must remain quarantined.")
    if missing_source_count:
        warnings.append(f"{missing_source_count} annotation(s) have no verified source-video SHA-256 provenance; keep those records quarantined.")
    warnings.extend([
        "Legacy partition is not accepted as the final training split; reassign by source/session.",
        "A successful package check does not validate visual label correctness or COCO conversion.",
    ])
    return {"ready_for_conversion": not errors, "modality": bow,
            "annotation_count": len(annotations), "asset_count": len(asset_by_id),
            "source_video_count": len(source_by_sequence),
            "missing_source_video_count": missing_source_count,
            "errors": errors, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    report = validate_package(args.package)
    output = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output, encoding="utf-8")
    print(output, end="")
    return 0 if report["ready_for_conversion"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
