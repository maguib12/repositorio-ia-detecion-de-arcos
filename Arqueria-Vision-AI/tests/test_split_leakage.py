import csv
import tempfile
import unittest
from pathlib import Path

from scripts.check_split_leakage import audit_manifest


class SplitLeakageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "manifest.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def write_rows(self, rows):
        with self.path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["source_video_id", "session_id", "split"])
            writer.writeheader()
            writer.writerows(rows)

    def test_clean_grouped_splits(self):
        self.write_rows([
            {"source_video_id": "video-a", "session_id": "session-a", "split": "train"},
            {"source_video_id": "video-b", "session_id": "session-b", "split": "val"},
        ])
        findings = audit_manifest(self.path)
        self.assertEqual(len(findings["source_video_id"]["groups"]), 2)
        self.assertEqual(findings["source_video_id"]["leaked"], {})
        self.assertEqual(findings["session_id"]["leaked"], {})

    def test_detects_video_in_multiple_splits(self):
        self.write_rows([
            {"source_video_id": "video-a", "session_id": "session-a", "split": "train"},
            {"source_video_id": "video-a", "session_id": "session-b", "split": "test"},
        ])
        findings = audit_manifest(self.path)
        self.assertEqual(findings["source_video_id"]["leaked"], {"video-a": {"train", "test"}})

    def test_rejects_empty_values(self):
        self.write_rows([{"source_video_id": "", "session_id": "session-a", "split": "train"}])
        with self.assertRaisesRegex(ValueError, "Empty source_video_id"):
            audit_manifest(self.path)

    def test_rejects_missing_columns(self):
        self.path.write_text("video,partition\\na,train\\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Manifest must contain columns"):
            audit_manifest(self.path)


if __name__ == "__main__":
    unittest.main()
