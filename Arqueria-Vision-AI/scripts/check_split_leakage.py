#!/usr/bin/env python3
"""Check that a source video/session is not spread across dataset splits."""
import argparse
import csv
from collections import defaultdict
from pathlib import Path


def audit_manifest(manifest_path, group_column="source_video_id", split_column="split"):
    groups = defaultdict(set)
    with Path(manifest_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {group_column, split_column}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Manifest must contain columns: {sorted(required)}")
        for line_number, row in enumerate(reader, start=2):
            group = (row.get(group_column) or "").strip()
            split = (row.get(split_column) or "").strip()
            if not group or not split:
                raise ValueError(f"Empty group or split value at CSV line {line_number}.")
            groups[group].add(split)
    leaked = {group: splits for group, splits in groups.items() if len(splits) > 1}
    return groups, leaked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--group-column", default="source_video_id")
    parser.add_argument("--split-column", default="split")
    args = parser.parse_args()
    try:
        groups, leaked = audit_manifest(args.manifest, args.group_column, args.split_column)
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 2
    print(f"groups={len(groups)} leakage_groups={len(leaked)}")
    for group, splits in list(leaked.items())[:20]:
        print(f"LEAK: {group}: {sorted(splits)}")
    if leaked:
        return 1
    print("No group leakage detected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
