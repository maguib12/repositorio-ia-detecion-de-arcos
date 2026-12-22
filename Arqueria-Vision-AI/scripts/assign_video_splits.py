#!/usr/bin/env python3
"""Assign whole verified source videos to train/val/test without frame leakage.

Input is a Next-converted dataset-manifest.csv whose rows are still quarantine.
Rows without a verified source-video SHA-256 are rejected: they cannot safely
enter a training split. The input is never modified; output is a new CSV.
"""
import argparse
import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path

SPLIT_ORDER = ("train", "val", "test")
TARGET = {"train": 0.70, "val": 0.15, "test": 0.15}


def assign_splits(manifest_path, output_path, profile):
    manifest_path, output_path = Path(manifest_path), Path(output_path)
    with manifest_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"source_video_id", "source_sha256", "split", "archery_profile"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Manifest must contain columns: {sorted(required)}")
        fieldnames = list(reader.fieldnames)
        rows = list(reader)

    if not rows:
        raise ValueError("Manifest has no rows.")
    if "split" not in fieldnames:
        raise ValueError("Manifest has no split column.")

    groups = defaultdict(list)
    for index, row in enumerate(rows, start=2):
        if (row.get("archery_profile") or "").strip() != profile:
            raise ValueError(f"CSV line {index}: modality does not match requested profile {profile}.")
        if (row.get("split") or "").strip().lower() != "quarantine":
            raise ValueError(f"CSV line {index}: input must contain only quarantine rows.")
        video_id = (row.get("source_video_id") or "").strip()
        digest = (row.get("source_sha256") or "").strip().lower()
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"CSV line {index}: missing or invalid verified source_sha256.")
        if not video_id:
            raise ValueError(f"CSV line {index}: source_video_id is missing.")
        if video_id != "sha256:" + digest:
            raise ValueError(f"CSV line {index}: source_video_id does not match source_sha256.")
        groups[video_id].append(index - 2)

    if len(groups) < 3:
        raise ValueError("At least 3 distinct verified source videos are required to create train/val/test.")

    # Stable ordering makes the assignment reproducible for the same group set.
    ordered = sorted(groups, key=lambda key: hashlib.sha256(
        (profile + "|" + key).encode("utf-8")).hexdigest())
    assignments = {}
    counts = Counter()
    for position, group in enumerate(ordered):
        if position < 3:
            split = SPLIT_ORDER[position]
        else:
            total = position
            split = max(SPLIT_ORDER, key=lambda name: (
                TARGET[name] * (total + 1) - counts[name],
                -SPLIT_ORDER.index(name)))
        assignments[group] = split
        counts[split] += 1

    for group, indices in groups.items():
        for index in indices:
            rows[index]["split"] = assignments[group]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return {
        "profile": profile,
        "source_video_groups": len(groups),
        "row_count": len(rows),
        "group_counts": {name: counts[name] for name in SPLIT_ORDER},
        "row_counts": {name: sum(1 for row in rows if row["split"] == name) for name in SPLIT_ORDER},
        "output": str(output_path),
        "method": "deterministic whole-source-video grouping; no frame-level random split",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", choices=("recurvo", "compuesto"), required=True)
    args = parser.parse_args()
    try:
        import json
        print(json.dumps(assign_splits(args.input, args.output, args.profile),
                         ensure_ascii=False, indent=2))
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
