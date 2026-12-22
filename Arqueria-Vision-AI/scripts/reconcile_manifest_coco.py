#!/usr/bin/env python3
"""Reconcile manifest frame provenance with COCO image records."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath


def _safe_resolve(root, raw):
    value = Path(raw)
    if value.is_absolute():
        return None
    resolved = (root / value).resolve()
    if resolved != root and root not in resolved.parents:
        return None
    return resolved


def reconcile(manifest_path, dataset_root, images_root=None, check_files=False):
    root = Path(dataset_root).resolve()
    image_root = Path(images_root).resolve() if images_root else root
    issues = []
    matched = []
    unmatched = []
    orphan_images = []
    loaded = {}
    rows = []

    with Path(manifest_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"frame_id", "image_path", "split", "annotation_file",
                    "annotation_image_id"}
        if not reader.fieldnames:
            raise ValueError("Manifest is empty or has no header")
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(f"Manifest missing columns: {sorted(missing)}")
        for line, row in enumerate(reader, start=2):
            row["_line"] = line
            rows.append(row)

    # A frame must have one manifest identity; duplicate rows make provenance ambiguous.
    frame_lines = {}
    for row in rows:
        frame_id = row.get("frame_id", "").strip()
        if frame_id:
            frame_lines.setdefault(frame_id, []).append(row["_line"])
    duplicate_frames = {frame: lines for frame, lines in frame_lines.items() if len(lines) > 1}
    for frame_id, lines in duplicate_frames.items():
        for line in lines:
            unmatched.append({"line": line, "frame_id": frame_id,
                              "reason": "duplicate frame_id in manifest"})

    # Load each referenced COCO file once. Quarantine rows may legitimately be unannotated.
    for row in rows:
        split = row.get("split", "").strip().lower()
        raw_file = row.get("annotation_file", "").strip()
        raw_id = row.get("annotation_image_id", "").strip()
        if split == "quarantine" and not raw_file and not raw_id:
            continue
        if not raw_file or not raw_id:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "reason": "missing annotation_file or annotation_image_id"})
            continue
        try:
            image_id = int(raw_id)
        except ValueError:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "reason": "annotation_image_id is not an integer"})
            continue
        coco_path = _safe_resolve(root, raw_file)
        if coco_path is None:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "reason": "annotation_file is absolute or escapes dataset root"})
            continue
        key = str(coco_path)
        if key not in loaded:
            try:
                data = json.loads(coco_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                loaded[key] = {"error": str(exc), "images": {}}
            else:
                images = data.get("images") if isinstance(data, dict) else None
                if not isinstance(images, list):
                    loaded[key] = {"error": "COCO document has no images list", "images": {}}
                else:
                    by_id = {}
                    duplicate_ids = set()
                    invalid_image_ids = []
                    for item in images:
                        if not isinstance(item, dict):
                            invalid_image_ids.append({"reason": "COCO image entry is not an object"})
                            continue
                        ident = item.get("id")
                        if isinstance(ident, bool) or not isinstance(ident, int):
                            invalid_image_ids.append({"id": ident, "reason": "COCO image id must be an integer; booleans are invalid"})
                            continue
                        if ident in by_id:
                            duplicate_ids.add(ident)
                        by_id[ident] = item
                    loaded[key] = {"error": None, "images": by_id,
                                   "duplicate_ids": sorted(duplicate_ids),
                                   "invalid_image_ids": invalid_image_ids,
                                   "all_images": images}
        coco = loaded[key]
        if coco["error"]:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "annotation_file": raw_file, "reason": "cannot load COCO: " + coco["error"]})
            continue
        if coco.get("invalid_image_ids"):
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "annotation_file": raw_file,
                              "reason": "COCO contains invalid image IDs: " +
                              "; ".join(item["reason"] for item in coco["invalid_image_ids"][:5])})
            continue
        if image_id in coco.get("duplicate_ids", []):
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "annotation_file": raw_file, "annotation_image_id": image_id,
                              "reason": "COCO image id is duplicated"})
            continue
        image = coco["images"].get(image_id)
        if image is None:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "annotation_file": raw_file, "annotation_image_id": image_id,
                              "reason": "annotation_image_id not found in COCO images"})
            continue

        manifest_image = _safe_resolve(root, row.get("image_path", "").strip())
        coco_name = image.get("file_name")
        coco_image = _safe_resolve(image_root, coco_name) if isinstance(coco_name, str) else None
        if manifest_image is None or coco_image is None:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "reason": "manifest image_path or COCO file_name is unsafe/invalid"})
            continue
        if manifest_image != coco_image:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "annotation_file": raw_file, "annotation_image_id": image_id,
                              "manifest_image_path": row.get("image_path", ""),
                              "coco_file_name": coco_name,
                              "reason": "COCO image file_name does not resolve to manifest image_path"})
            continue
        if check_files and not manifest_image.is_file():
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "reason": "manifest image file does not exist"})
            continue

        expected_hash = row.get("frame_sha256", "").strip().lower()
        coco_hash = str(image.get("sha256", image.get("frame_sha256", ""))).strip().lower()
        if expected_hash and coco_hash and expected_hash != coco_hash:
            unmatched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                              "reason": "manifest and COCO frame SHA-256 differ"})
            continue
        matched.append({"line": row["_line"], "frame_id": row.get("frame_id", ""),
                        "annotation_file": raw_file, "annotation_image_id": image_id,
                        "split": row.get("split", "").strip().lower()})

    # Every COCO image must be represented by a manifest row referencing that exact file and ID.
    referenced = set()
    for row in rows:
        raw_file = row.get("annotation_file", "").strip()
        raw_id = row.get("annotation_image_id", "").strip()
        if not raw_file or not raw_id:
            continue
        try:
            resolved = _safe_resolve(root, raw_file)
            if resolved is not None:
                referenced.add((str(resolved), int(raw_id)))
        except ValueError:
            pass
    for key, coco in loaded.items():
        if coco.get("error"):
            continue
        for image in coco.get("all_images", []):
            if (not isinstance(image, dict) or isinstance(image.get("id"), bool)
                    or not isinstance(image.get("id"), int)):
                continue
            if (key, image["id"]) not in referenced:
                orphan_images.append({"annotation_file": str(Path(key).relative_to(root))
                                      if root in Path(key).parents else key,
                                      "annotation_image_id": image["id"],
                                      "file_name": image.get("file_name", "")})

    counts = Counter(item["split"] for item in matched)
    return {
        "schema_version": "1.0.0",
        "manifest_rows": len(rows),
        "matched_rows": len(matched),
        "unmatched_rows": len(unmatched),
        "orphan_coco_images": len(orphan_images),
        "matched_by_split": dict(sorted(counts.items())),
        "matched": matched,
        "unmatched": unmatched,
        "orphan_images": orphan_images,
        "limitations": [
            "A matching path and image ID do not prove visual annotation correctness.",
            "Hash comparison is performed only when both manifest and COCO image metadata provide a frame SHA-256.",
            "Quarantine rows may omit annotation references."
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--images-root", type=Path)
    parser.add_argument("--check-files", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    try:
        report = reconcile(args.manifest, args.root, args.images_root, args.check_files)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(output + "\\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in
                      ("manifest_rows", "matched_rows", "unmatched_rows", "orphan_coco_images",
                       "matched_by_split")}, ensure_ascii=False))
    if report["unmatched_rows"] or report["orphan_coco_images"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
