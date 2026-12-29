#!/usr/bin/env python3
"""Find exact and perceptual duplicate frame candidates across train/val/test."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import cv2

try:
    from .audit_frame_quality import difference_hash, hamming_distance
except ImportError:  # Direct execution as a script
    from audit_frame_quality import difference_hash, hamming_distance


def audit_split_duplicates(manifest_path, dataset_root, distance_threshold=4):
    if not isinstance(distance_threshold, int) or not 0 <= distance_threshold <= 64:
        raise ValueError("distance_threshold must be an integer between 0 and 64")
    root = Path(dataset_root).resolve()
    rows = []
    seen_frame_ids = set()
    required = {"frame_id", "image_path", "split"}
    with Path(manifest_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Manifest must contain columns: {sorted(required)}")
        for line, row in enumerate(reader, start=2):
            split = (row.get("split") or "").strip().lower()
            if split not in {"train", "val", "test"}:
                continue
            frame_id = (row.get("frame_id") or "").strip()
            raw_image_path = (row.get("image_path") or "").strip()
            if not frame_id or frame_id in seen_frame_ids:
                raise ValueError(f"CSV line {line}: frame_id must be non-empty and unique")
            seen_frame_ids.add(frame_id)
            if not raw_image_path:
                raise ValueError(f"CSV line {line}: image_path must not be empty")
            raw_path = Path(raw_image_path)
            if raw_path.is_absolute():
                raise ValueError(f"CSV line {line}: image_path must be a relative path")
            path = (root / raw_path).resolve()
            if root not in path.parents or not path.is_file():
                raise ValueError(f"CSV line {line}: image is missing or escapes dataset root")
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if image is None or image.size == 0:
                raise ValueError(f"CSV line {line}: image cannot be decoded")
            rows.append({
                "line": line,
                "frame_id": frame_id,
                "image_path": str(raw_path),
                "split": split,
                "source_video_id": (row.get("source_video_id") or "").strip(),
                "session_id": (row.get("session_id") or "").strip(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "dhash": difference_hash(image),
            })

    exact_index = defaultdict(list)
    for item in rows:
        exact_index[item["sha256"]].append(item)
    exact_pairs = []
    for digest, items in exact_index.items():
        for i, left in enumerate(items):
            for right in items[i + 1:]:
                if left["split"] != right["split"]:
                    exact_pairs.append(_pair(left, right, 0, "exact_sha256"))

    perceptual_pairs = []
    for i, left in enumerate(rows):
        for right in rows[i + 1:]:
            if left["split"] == right["split"]:
                continue
            # Exact matches are reported once in the stronger exact-hash section.
            if left["sha256"] == right["sha256"]:
                continue
            distance = hamming_distance(left["dhash"], right["dhash"])
            if distance <= distance_threshold:
                perceptual_pairs.append(_pair(left, right, distance, "perceptual_candidate"))

    return {
        "schema_version": "1.0.0",
        "frames_scanned": len(rows),
        "exact_cross_split_pairs": len(exact_pairs),
        "perceptual_cross_split_candidates": len(perceptual_pairs),
        "distance_threshold": distance_threshold,
        "exact_pairs": exact_pairs,
        "perceptual_candidates": perceptual_pairs,
        "limitations": [
            "Perceptual hash matches are candidates for manual review, not proof of duplicate content.",
            "This report compares only frames assigned to train, val and test.",
            "It does not move, delete or reassign any frame.",
            "Run check_split_leakage.py separately to detect shared source videos or sessions across splits."
        ]
    }


def _pair(left, right, distance, kind):
    return {
        "kind": kind,
        "frame_id_a": left["frame_id"],
        "frame_id_b": right["frame_id"],
        "image_path_a": left["image_path"],
        "image_path_b": right["image_path"],
        "split_a": left["split"],
        "split_b": right["split"],
        "source_video_id_a": left["source_video_id"],
        "source_video_id_b": right["source_video_id"],
        "session_id_a": left["session_id"],
        "session_id_b": right["session_id"],
        "hamming_distance": distance
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--distance-threshold", type=int, default=4)
    parser.add_argument("--json-out", type=Path, required=True)
    args = parser.parse_args()
    if not 0 <= args.distance_threshold <= 64:
        parser.error("--distance-threshold must be between 0 and 64")
    try:
        report = audit_split_duplicates(args.manifest, args.dataset_root, args.distance_threshold)
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        parser.error(str(exc))
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    print(json.dumps({key: report[key] for key in
                      ("frames_scanned", "exact_cross_split_pairs",
                       "perceptual_cross_split_candidates")}, ensure_ascii=False))
    return 1 if report["exact_cross_split_pairs"] or report["perceptual_cross_split_candidates"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
