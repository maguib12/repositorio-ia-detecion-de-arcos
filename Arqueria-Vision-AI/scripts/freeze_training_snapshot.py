#!/usr/bin/env python3
"""Freeze an approved, reproducible dataset snapshot with SHA-256 provenance."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


SPLITS = {"train", "val", "test"}
REQUIRED = {"frame_id", "source_video_id", "session_id", "archer_id",
            "image_path", "split", "annotation_file", "annotation_image_id",
            "review_status", "source_sha256", "archery_profile"}


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside(root, relative, label):
    candidate = Path(relative)
    if candidate.is_absolute():
        raise ValueError(f"{label} must be a relative path: {relative}")
    resolved = (root / candidate).resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"{label} escapes dataset root: {relative}")
    if not resolved.is_file():
        raise ValueError(f"{label} does not exist: {relative}")
    return resolved


def build_snapshot(root, manifest, classes, profiles, export_contract, split_coco):
    root = Path(root).resolve()
    manifest = _inside(root, str(Path(manifest).resolve().relative_to(root)), "manifest") if Path(manifest).is_absolute() else _inside(root, manifest, "manifest")
    config_paths = {}
    for label, raw in (("classes", classes), ("profiles", profiles),
                       ("export_contract", export_contract)):
        path = Path(raw)
        path = path.resolve() if path.is_absolute() else (root / path).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError(f"{label} file is missing or outside dataset root: {raw}")
        config_paths[label] = path

    coco_paths = {}
    coco_data = {}
    for split, raw in split_coco.items():
        if split not in SPLITS:
            raise ValueError(f"Unsupported split: {split}")
        path = Path(raw)
        path = path.resolve() if path.is_absolute() else (root / path).resolve()
        if root not in path.parents or not path.is_file():
            raise ValueError(f"{split} COCO file is missing or outside dataset root: {raw}")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not all(isinstance(data.get(k), list) for k in ("images", "annotations", "categories")):
            raise ValueError(f"{split}: invalid COCO structure")
        coco_paths[split] = path
        coco_data[split] = data
    if not {"train", "val"}.issubset(coco_paths):
        raise ValueError("train and val COCO files are required")

    try:
        class_config = json.loads(config_paths["classes"].read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid classes configuration: {exc}") from exc
    if not isinstance(class_config, dict) or class_config.get("status") != "approved":
        raise ValueError("Model classes configuration must have status approved before snapshot freeze.")
    profile_map = {"recurvo": "recurve", "compuesto": "compound"}
    configured_profile = class_config.get("profile")
    expected_profile = profile_map.get(configured_profile)
    if expected_profile is None:
        raise ValueError("Model classes configuration must declare profile recurvo or compuesto.")
    configured_classes = class_config.get("classes")
    if not isinstance(configured_classes, list) or not configured_classes:
        raise ValueError("Classes configuration must contain a non-empty classes list.")
    expected_categories = []
    configured_ids, configured_names = [], []
    for item in configured_classes:
        if (not isinstance(item, dict) or not isinstance(item.get("id"), int)
                or isinstance(item.get("id"), bool) or not isinstance(item.get("name"), str)
                or not item["name"].strip()):
            raise ValueError("Each configured class must contain a non-boolean integer id and a non-empty name.")
        configured_ids.append(item["id"])
        configured_names.append(item["name"].strip())
        expected_categories.append({"id": item["id"] + 1, "name": item["name"].strip()})
    if configured_ids != list(range(len(configured_classes))):
        raise ValueError("Configured class IDs must be contiguous from zero and follow list order.")
    if len(set(configured_names)) != len(configured_names):
        raise ValueError("Configured class names must be unique.")

    coco_index = {}
    manifest_image_ids = {split: set() for split in coco_paths}
    for split, data in coco_data.items():
        coco_profile = data.get("info", {}).get("profile") if isinstance(data.get("info"), dict) else None
        if coco_profile != expected_profile:
            raise ValueError(f"{split}: COCO profile does not match approved classes configuration ({expected_profile}).")
        for image in data["images"]:
            if image.get("archery_profile") != expected_profile:
                raise ValueError(f"{split}: image profile does not match approved classes configuration ({expected_profile}).")
        actual_categories = data["categories"]
        normalized_categories = [
            {"id": item.get("id"), "name": item.get("name")}
            for item in actual_categories if isinstance(item, dict)
        ]
        if len(normalized_categories) != len(actual_categories) or normalized_categories != expected_categories:
            raise ValueError(
                f"{split}: COCO categories do not exactly match the supplied model classes configuration; "
                "use an approved modality-specific classes file with contiguous Next class mapping."
            )
        images = {}
        for image in data["images"]:
            ident = image.get("id")
            if not isinstance(ident, int) or ident in images:
                raise ValueError(f"{split}: duplicate or invalid COCO image id")
            images[ident] = image
        coco_index[split] = images

    rows = []
    frame_ids, image_paths, group_splits = set(), {}, {}
    video_hashes, hash_videos = {}, {}
    frame_hash_splits = {}
    with manifest.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not REQUIRED.issubset(reader.fieldnames):
            raise ValueError(f"Manifest missing columns: {sorted(REQUIRED - set(reader.fieldnames or []))}")
        for line, row in enumerate(reader, start=2):
            split = row["split"].strip().lower()
            if split == "quarantine":
                continue
            if split not in SPLITS or split not in coco_paths:
                raise ValueError(f"CSV line {line}: split '{split}' has no supplied COCO file")
            if row["archery_profile"].strip().lower() != expected_profile:
                raise ValueError(f"CSV line {line}: archery_profile does not match approved classes configuration ({expected_profile})")
            if row["review_status"].strip().lower() != "approved":
                raise ValueError(f"CSV line {line}: frame {row['frame_id']} is not approved")
            frame_id = row["frame_id"].strip()
            if not frame_id or frame_id in frame_ids:
                raise ValueError(f"CSV line {line}: empty or duplicate frame_id '{frame_id}'")
            frame_ids.add(frame_id)
            for group_field in ("source_video_id", "session_id"):
                group = row[group_field].strip()
                if not group:
                    raise ValueError(f"CSV line {line}: {group_field} is required")
                key = (group_field, group)
                old_split = group_splits.setdefault(key, split)
                if old_split != split:
                    raise ValueError(f"Leakage: {group_field} '{group}' occurs in {old_split} and {split}")
            video, source_hash = row["source_video_id"].strip(), row["source_sha256"].strip().lower()
            if len(source_hash) != 64 or any(ch not in "0123456789abcdef" for ch in source_hash):
                raise ValueError(f"CSV line {line}: invalid source_sha256")
            if video != f"sha256:{source_hash}":
                raise ValueError(f"CSV line {line}: source_video_id does not match source_sha256")
            if video in video_hashes and video_hashes[video] != source_hash:
                raise ValueError(f"CSV line {line}: source_video_id maps to multiple source hashes")
            if source_hash in hash_videos and hash_videos[source_hash] != video:
                raise ValueError(f"CSV line {line}: source hash maps to multiple video IDs")
            video_hashes[video], hash_videos[source_hash] = source_hash, video

            image_path = _inside(root, row["image_path"].strip(), "image_path")
            rel_image = image_path.relative_to(root).as_posix()
            if rel_image in image_paths and image_paths[rel_image] != frame_id:
                raise ValueError(f"CSV line {line}: image path reused by different frame IDs")
            image_paths[rel_image] = frame_id
            annotation_path = Path(row["annotation_file"].strip())
            annotation_path = annotation_path.resolve() if annotation_path.is_absolute() else (root / annotation_path).resolve()
            if annotation_path != coco_paths[split]:
                raise ValueError(f"CSV line {line}: annotation_file does not match {split} COCO path")
            try:
                image_id = int(row["annotation_image_id"])
            except ValueError as exc:
                raise ValueError(f"CSV line {line}: invalid annotation_image_id") from exc
            if image_id in manifest_image_ids[split]:
                raise ValueError(f"CSV line {line}: duplicate manifest reference to {split} image_id {image_id}")
            manifest_image_ids[split].add(image_id)
            image = coco_index[split].get(image_id)
            if image is None:
                raise ValueError(f"CSV line {line}: COCO image_id {image_id} not found")
            coco_image = (image_path.parent / image["file_name"]).resolve()
            if image_path != coco_image:
                raise ValueError(f"CSV line {line}: manifest image_path differs from COCO file_name")
            frame_digest = sha256_file(image_path)
            previous_split = frame_hash_splits.setdefault(frame_digest, split)
            if previous_split != split:
                raise ValueError(
                    f"Exact duplicate frame content crosses splits: SHA-256 {frame_digest} "
                    f"appears in {previous_split} and {split}"
                )
            rows.append({
                "frame_id": frame_id, "split": split, "source_video_id": video,
                "session_id": row["session_id"].strip(), "frame_sha256": frame_digest,
            })

    for split, images in coco_index.items():
        if manifest_image_ids[split] != set(images):
            missing = sorted(set(images) - manifest_image_ids[split])
            extra = sorted(manifest_image_ids[split] - set(images))
            raise ValueError(f"{split}: manifest/COCO image coverage mismatch; missing={missing}, extra={extra}")

    config_hashes = {name: sha256_file(path) for name, path in config_paths.items()}
    split_summary = {}
    for split, data in coco_data.items():
        split_summary[split] = {
            "coco_path": coco_paths[split].relative_to(root).as_posix(),
            "coco_sha256": sha256_file(coco_paths[split]),
            "images": len(data["images"]), "annotations": len(data["annotations"]),
            "categories": len(data["categories"]),
        }
    rows.sort(key=lambda row: (row["split"], row["frame_id"]))
    payload = {
        "schema_version": "1.0.0",
        "manifest_path": manifest.relative_to(root).as_posix(),
        "manifest_sha256": sha256_file(manifest),
        "configs": config_hashes,
        "splits": split_summary,
        "approved_frames": len(rows),
        "unique_source_videos": len(video_hashes),
        "unique_sessions": len({row["session_id"] for row in rows}),
        "frames": rows,
        "limitations": [
            "This snapshot records file identity and approval state; it does not independently verify visual annotation correctness.",
            "The source video hashes are recorded from the manifest; original video files are not required or copied.",
            "The snapshot is reproducible only while referenced files remain unchanged and available.",
        ],
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload["snapshot_sha256"] = hashlib.sha256(canonical).hexdigest()
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--classes", type=Path, required=True)
    parser.add_argument("--profiles", type=Path, required=True)
    parser.add_argument("--export-contract", type=Path, required=True)
    parser.add_argument("--split-coco", action="append", required=True, metavar="SPLIT=PATH")
    parser.add_argument("--json-out", type=Path, required=True)
    args = parser.parse_args()
    splits = {}
    for item in args.split_coco:
        if "=" not in item:
            parser.error("--split-coco must use SPLIT=PATH")
        split, path = item.split("=", 1)
        if split in splits:
            parser.error(f"duplicate split: {split}")
        splits[split] = path
    try:
        report = build_snapshot(args.root, args.manifest, args.classes, args.profiles,
                                args.export_contract, splits)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"snapshot_sha256": report["snapshot_sha256"],
                      "approved_frames": report["approved_frames"],
                      "splits": report["splits"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
