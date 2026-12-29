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
            "frame_id": "f001", "source_video_id": "sha256:" + "a" * 64, "session_id": "sess-a",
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
        self.assertTrue(any("Leakage: source_video_id" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_detects_session_leakage(self):
        second = dict(self.row, frame_id="f002", source_video_id="sha256:" + "b" * 64, source_sha256="b" * 64, split="test")
        self.write([self.row, second])
        self.assertTrue(any("session_id 'sess-a'" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_rejects_pending_annotations_in_training_split(self):
        self.write([dict(self.row, review_status="pending")])
        self.assertTrue(any("only human-approved annotations" in error
                            for error in validate_manifest(self.csv_path, self.root)))

    def test_rejects_rejected_annotations_in_validation_split(self):
        self.write([dict(self.row, split="val", review_status="rejected")])
        self.assertTrue(any("only human-approved annotations" in error
                            for error in validate_manifest(self.csv_path, self.root)))
    def test_rejects_duplicate_frame_id(self):
        self.write([self.row, self.row])
        self.assertTrue(any("duplicate frame_id" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_rejects_path_traversal(self):
        self.write([dict(self.row, image_path="../secret.jpg")])
        self.assertTrue(any("escapes dataset root" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_rejects_video_id_that_does_not_match_source_hash(self):
        row = dict(self.row, source_video_id="sha256:" + "b" * 64)
        self.write([row])
        self.assertTrue(any("source_video_id" in e and "must equal" in e
                            for e in validate_manifest(self.csv_path, self.root)))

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

    def test_quarantine_row_can_wait_for_verified_video_provenance(self):
        row = dict(self.row, split="quarantine", source_video_id="", source_sha256="",
                   annotation_file="", annotation_image_id="", review_status="approved")
        self.write([row])
        self.assertEqual(validate_manifest(self.csv_path, self.root), [])

    def test_rejects_invalid_frame_digest_when_present(self):
        row = dict(self.row, frame_sha256="invalid")
        self.write([row], fields=list(self.row) + ["frame_sha256"])
        self.assertTrue(any("frame_sha256" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_detects_same_source_hash_with_different_video_ids(self):
        second = dict(self.row, frame_id="f002", source_video_id="sha256:" + "b" * 64, image_path="images/f002.jpg")
        self.write([self.row, second])
        self.assertTrue(any("Duplicate source video" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_detects_video_id_with_multiple_source_hashes(self):
        second = dict(self.row, frame_id="f002", frame_index="11", source_sha256="b" * 64,
                      image_path="images/f002.jpg")
        self.write([self.row, second])
        self.assertTrue(any("maps to multiple source_sha256" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_detects_duplicate_video_frame_index(self):
        second = dict(self.row, frame_id="f002", image_path="images/f002.jpg")
        self.write([self.row, second])
        self.assertTrue(any("duplicate source_video_id/frame_index" in e for e in validate_manifest(self.csv_path, self.root)))

    def test_detects_image_path_reused_by_different_frames(self):
        second = dict(self.row, frame_id="f002", frame_index="11")
        self.write([self.row, second])
        self.assertTrue(any("assigned to multiple frame IDs" in e for e in validate_manifest(self.csv_path, self.root)))


if __name__ == "__main__":
    unittest.main()
