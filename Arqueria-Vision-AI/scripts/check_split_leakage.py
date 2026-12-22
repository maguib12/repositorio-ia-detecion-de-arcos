#!/usr/bin/env python3
"""Check that source videos and sessions never cross dataset splits."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def audit_manifest(manifest_path, group_column=None, split_column="split"):
    """Audit both provenance group columns by default; return keyed findings."""
    with Path(manifest_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        columns = [group_column] if group_column else ["source_video_id", "session_id"]
        required = set(columns + [split_column])
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError(f"Manifest must contain columns: {sorted(required)}")
        groups_by_column = {column: defaultdict(set) for column in columns}
        for line_number, row in enumerate(reader, start=2):
            split = (row.get(split_column) or "").strip()
            if not split:
                raise ValueError(f"Empty split value at CSV line {line_number}.")
            for column in columns:
                group = (row.get(column) or "").strip()
                if not group:
                    raise ValueError(f"Empty {column} value at CSV line {line_number}.")
                groups_by_column[column][group].add(split)
    findings = {}
    for column, groups in groups_by_column.items():
        findings[column] = {
            "groups": groups,
            "leaked": {group: splits for group, splits in groups.items() if len(splits) > 1},
        }
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--group-column", help="Optional single group column; default audits video and session.")
    parser.add_argument("--split-column", default="split")
    parser.add_argument("--json-out", type=Path, help="Optional JSON report path.")
    args = parser.parse_args()
    try:
        findings = audit_manifest(args.manifest, args.group_column, args.split_column)
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 2
    leaked_total = 0
    report = {"schema_version": "1.0.0", "groups": {}, "leaked_groups": {},
              "total_leaked_groups": 0}
    for column, result in findings.items():
        leaked = result["leaked"]
        leaked_total += len(leaked)
        report["groups"][column] = len(result["groups"])
        report["leaked_groups"][column] = {group: sorted(splits) for group, splits in leaked.items()}
        print(f"{column}: groups={len(result['groups'])} leakage_groups={len(leaked)}")
        for group, splits in list(leaked.items())[:20]:
            print(f"LEAK {column}: {group}: {sorted(splits)}")
    report["total_leaked_groups"] = leaked_total
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    if leaked_total:
        return 1
    print("No source-video or session leakage detected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
