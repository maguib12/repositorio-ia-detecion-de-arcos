#!/usr/bin/env python3
"""Extract deterministic candidate frames from a video into quarantine for human review."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

FIELDS = ["frame_id", "source_video_id", "session_id", "archer_id", "frame_index",
          "timestamp_ms", "image_path", "split", "annotation_file", "annotation_image_id",
          "review_status", "source_sha256", "frame_sha256"]


def sha256_file(path, chunk_size=1024 * 1024):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sampling_stride(source_fps, sample_fps):
    if source_fps <= 0 or sample_fps <= 0:
        raise ValueError("source_fps and sample_fps must be positive")
    return max(1, round(source_fps / sample_fps))


def frame_identifier(source_video_id, frame_index):
    return f"{source_video_id}_f{frame_index:09d}"


def existing_hashes_for_video(rows, source_video_id):
    """Return frame hashes only for this exact source video."""
    return {
        row.get("frame_sha256", "").strip().lower()
        for row in rows
        if row.get("source_video_id", "").strip() == source_video_id
        and row.get("frame_sha256", "").strip()
    }


def load_existing_manifest(path):
    if not path.exists():
        return [], set(), set()
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not set(FIELDS[:-1]).issubset(reader.fieldnames):
            raise ValueError(f"Existing manifest has incompatible columns: {path}")
        rows = list(reader)
    ids = {row["frame_id"] for row in rows}
    return rows, ids, set()


def extract(video_path, dataset_root, session_id, archer_id, sample_fps=1.0,
            max_frames=None, image_subdir="images/candidates", manifest_name="dataset-manifest.csv"):
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("OpenCV is required. Install with: pip install opencv-python-headless") from exc

    video_path = Path(video_path).resolve()
    root = Path(dataset_root).resolve()
    if not video_path.is_file():
        raise FileNotFoundError(video_path)
    if not session_id.strip() or not archer_id.strip():
        raise ValueError("session_id and archer_id pseudonym are required")
    out_dir = (root / image_subdir).resolve()
    manifest_path = (root / manifest_name).resolve()
    if root not in out_dir.parents or root not in manifest_path.parents:
        raise ValueError("Output paths must remain inside dataset root")
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    source_hash = sha256_file(video_path)
    video_id = "video_" + source_hash
    existing_rows, existing_ids, _ = load_existing_manifest(manifest_path)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        cap.release()
        raise RuntimeError(f"Cannot open video: {video_path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    stride = sampling_stride(fps, sample_fps)
    rows = []
    # Deduplicate repeated frames within one source video only. Identical frames
    # from different videos must retain separate provenance records for leakage audits.
    seen_hashes = existing_hashes_for_video(existing_rows, video_id)
    decoded = 0
    saved = 0
    duplicates = 0
    try:
        frame_index = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            decoded += 1
            if frame_index % stride == 0:
                ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
                if not ok:
                    raise RuntimeError(f"Could not encode frame {frame_index}")
                payload = encoded.tobytes()
                frame_hash = hashlib.sha256(payload).hexdigest()
                if frame_hash in seen_hashes:
                    duplicates += 1
                else:
                    frame_id = frame_identifier(video_id, frame_index)
                    if frame_id in existing_ids:
                        raise ValueError(f"Frame ID already exists: {frame_id}")
                    filename = frame_id + ".jpg"
                    destination = out_dir / filename
                    if destination.exists():
                        raise FileExistsError(f"Refusing to overwrite {destination}")
                    destination.write_bytes(payload)
                    relative_image = destination.relative_to(root).as_posix()
                    rows.append({
                        "frame_id": frame_id, "source_video_id": video_id,
                        "session_id": session_id.strip(), "archer_id": archer_id.strip(),
                        "frame_index": str(frame_index),
                        "timestamp_ms": str(round(frame_index * 1000.0 / fps)),
                        "image_path": relative_image, "split": "quarantine",
                        "annotation_file": "", "annotation_image_id": "",
                        "review_status": "pending", "source_sha256": source_hash,
                        "frame_sha256": frame_hash,
                    })
                    seen_hashes.add(frame_hash)
                    existing_ids.add(frame_id)
                    saved += 1
                    if max_frames is not None and saved >= max_frames:
                        break
            frame_index += 1
    finally:
        cap.release()

    all_rows = existing_rows + rows
    with manifest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(all_rows)
    return {
        "source_video_id": video_id, "source_sha256": source_hash,
        "source_fps": fps, "sample_fps_requested": sample_fps,
        "sampling_stride_frames": stride, "source_frame_count_reported": total_frames,
        "decoded_frames": decoded, "saved_frames": saved,
        "duplicate_frames_skipped": duplicates, "manifest": str(manifest_path),
        "image_directory": str(out_dir),
        "notice": "All extracted rows are quarantine/pending. They are not trainable until annotated, reviewed and explicitly assigned to a split."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--session-id", required=True, help="Pseudonymous stable session ID.")
    parser.add_argument("--archer-id", required=True, help="Pseudonymous archer ID; no real names.")
    parser.add_argument("--sample-fps", type=float, default=1.0)
    parser.add_argument("--max-frames", type=int)
    args = parser.parse_args()
    if args.max_frames is not None and args.max_frames < 1:
        parser.error("--max-frames must be positive")
    try:
        report = extract(args.video, args.dataset_root, args.session_id, args.archer_id,
                         args.sample_fps, args.max_frames)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
