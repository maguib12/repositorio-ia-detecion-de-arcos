import csv
import tempfile
import unittest
from pathlib import Path

from scripts.validate_manifest import validate_manifest


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.csv_path = self.root / "manifest.csv"
        self.row = {
            "frame_id": "f001", "source_video_id": "vid-a", "session_id": "sess-a",
            "archer_id": "archer-01", "frame_index": "10", "timestamp_ms": "333",
            "image_path": "images/f001.jpg", "split": "train",
            "annotation_file": "annotations/train.json", "annotation_image_id": "1",
            "review_status": "approved", "source_sha256": "a" * 64,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rows, fields=None):
        fields = fields or list(self.row)
        with self.csv_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_valid_manifest(self):
        self.write([self.row])
        self.assertEqual(validate_manifest(self.csv_path, self.root), [])

    def test_detects_video_leakage(self):
        second = dict(self.row, frame_id="f002", split="val")
        self.write([self.row, second])
        self.assertTrue(any("source_video_id 'vid-a'" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_detects_session_leakage(self):
        second = dict(self.row, frame_id="f002", source_video_id="vid-b", split="test")
        self.write([self.row, second])
        self.assertTrue(any("session_id 'sess-a'" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_rejects_duplicate_frame_id(self):
        self.write([self.row, self.row])
        self.assertTrue(any("duplicate frame_id" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_rejects_path_traversal(self):
        self.write([dict(self.row, image_path="../secret.jpg")])
        self.assertTrue(any("escapes dataset root" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_rejects_invalid_digest(self):
        self.write([dict(self.row, source_sha256="not-a-hash")])
        self.assertTrue(any("64-character SHA-256" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_check_files(self):
        self.write([self.row])
        errors = validate_manifest(self.csv_path, self.root, check_files=True)
        self.assertTrue(any("file does not exist" in e for e in errors))

    def test_quarantine_row_can_wait_for_annotation(self):
        row = dict(self.row, split="quarantine", annotation_file="", annotation_image_id="",
                   review_status="pending")
        self.write([row])
        self.assertEqual(validate_manifest(self.csv_path, self.root), [])

    def test_rejects_invalid_frame_digest_when_present(self):
        row = dict(self.row, frame_sha256="invalid")
        self.write([row], fields=list(self.row) + ["frame_sha256"])
        self.assertTrue(any("frame_sha256" in e for e in validate_manifest(self.csv_path, self.root)))


if __name__ == "__main__":
    unittest.main()
