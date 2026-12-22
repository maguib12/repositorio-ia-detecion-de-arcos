#!/usr/bin/env python3
"""Audit candidate frame sharpness, exposure and perceptual near-duplicates."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np


def difference_hash(gray):
    resized = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = resized[:, 1:] > resized[:, :-1]
    value = 0
    for bit in bits.flatten():
        value = (value << 1) | int(bit)
    return value


def hamming_distance(left, right):
    return (int(left) ^ int(right)).bit_count()


def image_metrics(image, blur_threshold=80.0, dark_threshold=25.0,
                  bright_threshold=230.0, clipped_fraction=0.20):
    if image is None or image.size == 0:
        raise ValueError("Image is empty or could not be decoded")
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    mean_brightness = float(np.mean(gray))
    dark_fraction = float(np.mean(gray <= dark_threshold))
    bright_fraction = float(np.mean(gray >= bright_threshold))
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    flags = []
    if sharpness < blur_threshold:
        flags.append("possible_blur")
    if mean_brightness < dark_threshold or dark_fraction >= clipped_fraction:
        flags.append("underexposed")
    if mean_brightness > bright_threshold or bright_fraction >= clipped_fraction:
        flags.append("overexposed")
    return {
        "width": int(gray.shape[1]), "height": int(gray.shape[0]),
        "mean_brightness": round(mean_brightness, 3),
        "dark_pixel_fraction": round(dark_fraction, 5),
        "bright_pixel_fraction": round(bright_fraction, 5),
        "laplacian_variance": round(sharpness, 3),
        "dhash": f"{difference_hash(gray):016x}",
        "flags": flags,
    }


def audit_manifest(manifest_path, dataset_root, blur_threshold=80.0,
                   near_duplicate_distance=4):
    manifest_path = Path(manifest_path)
    root = Path(dataset_root).resolve()
    results = []
    with manifest_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"frame_id", "image_path", "split", "review_status"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Manifest must contain columns: {sorted(required)}")
        for line, row in enumerate(reader, start=2):
            if row["split"].strip().lower() != "quarantine":
                continue
            raw_path = Path(row["image_path"])
            if raw_path.is_absolute():
                raise ValueError(f"CSV line {line}: image_path must be relative")
            path = (root / raw_path).resolve()
            if root not in path.parents or not path.is_file():
                raise ValueError(f"CSV line {line}: image is missing or escapes dataset root")
            image = cv2.imread(str(path), cv2.IMREAD_COLOR)
            metrics = image_metrics(image, blur_threshold=blur_threshold)
            results.append({
                "frame_id": row["frame_id"], "image_path": row["image_path"],
                "source_video_id": row.get("source_video_id", ""),
                "session_id": row.get("session_id", ""),
                "review_status": row["review_status"], **metrics,
            })

    # Exact hashes are definitive duplicates; dHash is only a candidate signal.
    groups = []
    for i, current in enumerate(results):
        current_hash = int(current["dhash"], 16)
        for previous in results[:i]:
            distance = hamming_distance(current_hash, int(previous["dhash"], 16))
            if distance <= near_duplicate_distance:
                groups.append({
                    "frame_id_a": previous["frame_id"],
                    "frame_id_b": current["frame_id"],
                    "hamming_distance": distance,
                    "kind": "perceptual_candidate",
                })
    for result in results:
        result["quality_status"] = "review_required" if result["flags"] else "no_basic_quality_flags"
        result["flags"].append("visual_review_required")
    return {
        "frames_audited": len(results),
        "near_duplicate_pairs": len(groups),
        "thresholds": {
            "blur_laplacian_variance": blur_threshold,
            "near_duplicate_dhash_hamming": near_duplicate_distance,
            "dark_pixel": 25, "bright_pixel": 230, "clipped_fraction": 0.20,
        },
        "frames": results,
        "near_duplicate_candidates": groups,
        "limitations": [
            "Thresholds are initial heuristics and must be calibrated on representative archery footage.",
            "Perceptual hash pairs are review candidates, not proof of duplicate content.",
            "This audit does not detect whether the bow or its components are fully inside the frame.",
            "No frame is deleted, approved or moved to a training split automatically.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--blur-threshold", type=float, default=80.0)
    parser.add_argument("--near-duplicate-distance", type=int, default=4)
    parser.add_argument("--json-out", type=Path, required=True)
    args = parser.parse_args()
    if args.blur_threshold < 0:
        parser.error("--blur-threshold must be non-negative")
    if not 0 <= args.near_duplicate_distance <= 64:
        parser.error("--near-duplicate-distance must be between 0 and 64")
    report = audit_manifest(args.manifest, args.dataset_root, args.blur_threshold,
                            args.near_duplicate_distance)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "frames"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
