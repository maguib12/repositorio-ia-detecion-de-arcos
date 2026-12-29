#!/usr/bin/env python3
"""Validate the dataset master CSV manifest and prevent group leakage."""
import argparse
import csv
import hashlib
import re
from collections import defaultdict
from pathlib import Path

REQUIRED = {
    "frame_id", "source_video_id", "session_id", "archer_id", "frame_index",
    "timestamp_ms", "image_path", "split", "annotation_file",
    "annotation_image_id", "review_status", "source_sha256",
}
SPLITS = {"train", "val", "test", "quarantine"}
STATUSES = {"pending", "reviewed", "approved", "rejected"}


def validate_manifest(manifest_path, dataset_root, check_files=False):
    errors = []
    root = Path(dataset_root).resolve()
    frame_ids = set()
    video_splits = defaultdict(set)
    session_splits = defaultdict(set)
    video_to_hashes = defaultdict(set)
    hash_to_videos = defaultdict(set)
    frame_keys = {}
    image_paths = {}
    rows_seen = 0

    try:
        handle = Path(manifest_path).open(newline="", encoding="utf-8-sig")
    except OSError as exc:
        return [f"Cannot open manifest: {exc}"]

    with handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            return ["Manifest is empty or has no header."]
        missing = REQUIRED - set(reader.fieldnames)
        if missing:
            return [f"Missing required columns: {sorted(missing)}"]

        for line, row in enumerate(reader, start=2):
            rows_seen += 1
            def fail(message):
                errors.append(f"CSV line {line}: {message}")

            split_value = row.get("split", "").strip().lower()
            for col in REQUIRED:
                if split_value == "quarantine" and col in {"source_video_id", "source_sha256", "annotation_file", "annotation_image_id"}:
                    continue
                if row.get(col) is None or not row[col].strip():
                    fail(f"empty required value in '{col}'.")

            frame_id = row.get("frame_id", "").strip()
            if frame_id:
                if frame_id in frame_ids:
                    fail(f"duplicate frame_id '{frame_id}'.")
                frame_ids.add(frame_id)

            split = row.get("split", "").strip().lower()
            if split and split not in SPLITS:
                fail(f"invalid split '{split}'.")
            video = row.get("source_video_id", "").strip()
            session = row.get("session_id", "").strip()
            source_digest = row.get("source_sha256", "").strip().lower()
            if video and re.fullmatch(r"[0-9a-f]{64}", source_digest):
                video_to_hashes[video].add(source_digest)
                hash_to_videos[source_digest].add(video)
            frame_index_value = row.get("frame_index", "").strip()
            if video and frame_index_value.isdigit():
                identity = (video, int(frame_index_value))
                previous = frame_keys.get(identity)
                if previous is not None and previous != frame_id:
                    fail(f"duplicate source_video_id/frame_index identity {identity}.")
                elif previous is None:
                    frame_keys[identity] = frame_id
            image_value = row.get("image_path", "").strip()
            if image_value:
                previous = image_paths.get(image_value)
                if previous is not None and previous != frame_id:
                    fail(f"image_path '{image_value}' is assigned to multiple frame IDs.")
                elif previous is None:
                    image_paths[image_value] = frame_id
            if split in {"train", "val", "test"}:
                if video:
                    video_splits[video].add(split)
                if session:
                    session_splits[session].add(split)

            status = row.get("review_status", "").strip().lower()
            if status and status not in STATUSES:
                fail(f"invalid review_status '{status}'.")
            if split in {"train", "val", "test"} and status != "approved":
                fail("frame is not approved; only human-approved annotations may appear in train/val/test splits.")

            for col in ("frame_index", "timestamp_ms", "annotation_image_id"):
                value = row.get(col, "").strip()
                if value:
                    try:
                        parsed = int(value)
                        if parsed < 0:
                            fail(f"'{col}' must be non-negative.")
                    except ValueError:
                        fail(f"'{col}' must be an integer.")

            digest = row.get("source_sha256", "").strip().lower()
            if digest and not re.fullmatch(r"[0-9a-f]{64}", digest):
                fail("'source_sha256' must be a 64-character SHA-256 hex digest.")
            elif video and digest and video != f"sha256:{digest}":
                fail("'source_video_id' must equal 'sha256:' plus the source_sha256 digest.")
            frame_digest = row.get("frame_sha256", "").strip().lower()
            if frame_digest and not re.fullmatch(r"[0-9a-f]{64}", frame_digest):
                fail("'frame_sha256' must be a 64-character SHA-256 hex digest.")

            for col in ("image_path", "annotation_file"):
                value = row.get(col, "").strip()
                if not value:
                    continue
                path = Path(value)
                if path.is_absolute():
                    fail(f"'{col}' must be a relative path.")
                    continue
                resolved = (root / path).resolve()
                if resolved != root and root not in resolved.parents:
                    fail(f"'{col}' escapes dataset root.")
                elif check_files and not resolved.is_file():
                    fail(f"'{col}' file does not exist: {value}")

    for video, hashes in video_to_hashes.items():
        if len(hashes) > 1:
            errors.append(f"Provenance mismatch: source_video_id '{video}' maps to multiple source_sha256 values.")
    for digest, videos in hash_to_videos.items():
        if len(videos) > 1:
            errors.append(f"Duplicate source video: source_sha256 '{digest}' maps to multiple source_video_id values {sorted(videos)}.")

    for label, groups in (("source_video_id", video_splits), ("session_id", session_splits)):
        for group, splits in groups.items():
            if len(splits) > 1:
                errors.append(f"Leakage: {label} '{group}' appears in splits {sorted(splits)}.")

    if rows_seen == 0:
        errors.append("Manifest has a header but no data rows.")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--check-files", action="store_true")
    args = parser.parse_args()
    errors = validate_manifest(args.manifest, args.root, args.check_files)
    if errors:
        print("\n".join("ERROR: " + error for error in errors))
        return 1
    print("Manifest validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
