#!/usr/bin/env python3
"""Assign complete source videos and sessions to train/val/test without leakage.

Input rows must be quarantine and carry verified source-video SHA-256. Rows
sharing either a video hash or a session_id are kept in the same split.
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
        required = {"source_video_id", "source_sha256", "session_id", "split", "archery_profile", "review_status"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Manifest must contain columns: {sorted(required)}")
        fieldnames = list(reader.fieldnames)
        rows = list(reader)

    if not rows:
        raise ValueError("Manifest has no rows.")

    parent = list(range(len(rows)))
    def find(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item
    def union(left, right):
        a, b = find(left), find(right)
        if a != b:
            parent[b] = a

    first_by_video, first_by_session = {}, {}
    for index, row in enumerate(rows):
        line = index + 2
        if (row.get("archery_profile") or "").strip() != profile:
            raise ValueError(f"CSV line {line}: modality does not match requested profile {profile}.")
        if (row.get("split") or "").strip().lower() != "quarantine":
            raise ValueError(f"CSV line {line}: input must contain only quarantine rows.")
        if (row.get("review_status") or "").strip().lower() != "approved":
            raise ValueError(f"CSV line {line}: only human-approved annotations can be assigned to training splits.")
        session_id = (row.get("session_id") or "").strip()
        if not session_id:
            raise ValueError(f"CSV line {line}: session_id is required to prevent session leakage.")
        video_id = (row.get("source_video_id") or "").strip()
        digest = (row.get("source_sha256") or "").strip().lower()
        if not video_id:
            raise ValueError(f"CSV line {line}: source_video_id is missing.")
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"CSV line {line}: missing or invalid verified source_sha256.")
        if video_id != "sha256:" + digest:
            raise ValueError(f"CSV line {line}: source_video_id does not match source_sha256.")
        if video_id in first_by_video:
            union(index, first_by_video[video_id])
        else:
            first_by_video[video_id] = index
        if session_id in first_by_session:
            union(index, first_by_session[session_id])
        else:
            first_by_session[session_id] = index

    grouped_rows = defaultdict(list)
    for index in range(len(rows)):
        grouped_rows[find(index)].append(index)
    if len(grouped_rows) < 3:
        raise ValueError("At least 3 independent video/session groups are required to create train/val/test.")

    def group_key(indices):
        identities = sorted({
            (rows[i].get("source_video_id") or "").strip()
            + "|" + (rows[i].get("session_id") or "").strip()
            for i in indices
        })
        return hashlib.sha256((profile + "|" + "|".join(identities)).encode("utf-8")).hexdigest()

    ordered_groups = sorted(grouped_rows, key=lambda root: group_key(grouped_rows[root]))
    assignments, counts = {}, Counter()
    for position, root in enumerate(ordered_groups):
        if position < 3:
            split = SPLIT_ORDER[position]
        else:
            total = position
            split = max(SPLIT_ORDER, key=lambda name: (
                TARGET[name] * (total + 1) - counts[name],
                -SPLIT_ORDER.index(name)))
        assignments[root] = split
        counts[split] += 1

    for root, indices in grouped_rows.items():
        for index in indices:
            rows[index]["split"] = assignments[root]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return {
        "profile": profile,
        "independent_video_session_groups": len(grouped_rows),
        "row_count": len(rows),
        "group_counts": {name: counts[name] for name in SPLIT_ORDER},
        "row_counts": {name: sum(1 for row in rows if row["split"] == name) for name in SPLIT_ORDER},
        "output": str(output_path),
        "method": "deterministic connected grouping by source video and session; no frame-level random split",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", choices=("recurve", "compound"), required=True)
    args = parser.parse_args()
    try:
        import json
        print(json.dumps(assign_splits(args.input, args.output, args.profile), ensure_ascii=False, indent=2))
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
