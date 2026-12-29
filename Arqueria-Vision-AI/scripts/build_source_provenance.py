#!/usr/bin/env python3
"""Create privacy-preserving source-video provenance from a local mapping CSV.

CSV columns: sequence_id,video_path. Video bytes remain on the local machine.
The output contains only a stable hash-derived ID and SHA-256, never the path.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_provenance(mapping_csv):
    result = {}
    with Path(mapping_csv).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"sequence_id", "video_path"}
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            raise ValueError("CSV must contain sequence_id and video_path columns.")
        for row_number, row in enumerate(reader, start=2):
            sequence_id = (row.get("sequence_id") or "").strip()
            video_path = (row.get("video_path") or "").strip()
            if not sequence_id or not video_path:
                raise ValueError(f"Row {row_number}: sequence_id and video_path are required.")
            if sequence_id in result:
                raise ValueError(f"Duplicate sequence_id: {sequence_id}")
            source = Path(video_path).expanduser()
            if not source.is_file():
                raise ValueError(f"Row {row_number}: video file not found.")
            digest = sha256_file(source)
            result[sequence_id] = {
                "source_video_id": "video_" + digest[:16],
                "source_sha256": digest,
            }
    if not result:
        raise ValueError("Mapping CSV contains no video rows.")
    return {"schema_version": "1.0.0", "videos_by_sequence_id": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mapping-csv", required=True, help="Private CSV with sequence_id,video_path")
    parser.add_argument("--output", required=True, help="Private provenance JSON output")
    args = parser.parse_args()
    payload = build_provenance(args.mapping_csv)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": "success", "video_count": len(payload["videos_by_sequence_id"]), "output": output.name}))
    

if __name__ == "__main__":
    main()
