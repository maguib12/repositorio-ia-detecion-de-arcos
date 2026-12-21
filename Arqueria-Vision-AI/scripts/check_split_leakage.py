#!/usr/bin/env python3
"""Check that a source video/session is not spread across dataset splits."""
import argparse, csv
from collections import defaultdict
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--group-column",default="source_video_id")
    p.add_argument("--split-column",default="split")
    a=p.parse_args()
    groups=defaultdict(set)
    with a.manifest.open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        required={a.group_column,a.split_column}
        if not required.issubset(reader.fieldnames or []):
            raise SystemExit(f"Manifest must contain columns: {sorted(required)}")
        for row in reader:
            group=(row.get(a.group_column) or "").strip()
            split=(row.get(a.split_column) or "").strip()
            if not group or not split: raise SystemExit("Empty group or split value found.")
            groups[group].add(split)
    leaked={k:v for k,v in groups.items() if len(v)>1}
    print(f"groups={len(groups)} leakage_groups={len(leaked)}")
    if leaked:
        for k,v in list(leaked.items())[:20]: print(f"LEAK: {k}: {sorted(v)}")
        return 1
    print("No group leakage detected."); return 0
if __name__=="__main__": raise SystemExit(main())
