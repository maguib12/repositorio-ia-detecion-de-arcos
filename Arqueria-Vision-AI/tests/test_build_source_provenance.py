import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_source_provenance import build_provenance


class SourceProvenanceTests(unittest.TestCase):
    def test_builds_hash_identity_without_exposing_local_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video = root / "private-video.bin"
            mapping = root / "mapping.csv"
            video.write_bytes(b"synthetic video bytes")
            with mapping.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["sequence_id", "video_path"])
                writer.writeheader()
                writer.writerow({"sequence_id": "session-1", "video_path": str(video)})
            payload = build_provenance(mapping)
            entry = payload["videos_by_sequence_id"]["session-1"]
            self.assertEqual(len(entry["source_sha256"]), 64)
            self.assertTrue(entry["source_video_id"].startswith("video_"))
            self.assertNotIn(str(video), json.dumps(payload))

    def test_rejects_duplicate_sequence_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video = root / "video.bin"
            mapping = root / "mapping.csv"
            video.write_bytes(b"video")
            with mapping.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["sequence_id", "video_path"])
                writer.writeheader()
                writer.writerow({"sequence_id": "same", "video_path": str(video)})
                writer.writerow({"sequence_id": "same", "video_path": str(video)})
            with self.assertRaises(ValueError):
                build_provenance(mapping)


if __name__ == "__main__":
    unittest.main()
