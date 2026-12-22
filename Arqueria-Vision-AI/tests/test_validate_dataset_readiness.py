import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_dataset_readiness import readiness_gate


class DatasetReadinessGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.images = self.root / "images"
        self.images.mkdir()
        (self.images / "f1.jpg").write_bytes(b"fixture")
        self.classes = self.root / "classes.json"
        self.classes.write_text(json.dumps({"classes": [
            {"id": 0, "name": "bow"}, {"id": 1, "name": "string"}]}), encoding="utf-8")
        self.coco = self.root / "train.json"
        self.coco.write_text(json.dumps({
            "images": [{"id": 10, "file_name": "f1.jpg", "width": 20, "height": 20}],
            "categories": [{"id": 5, "name": "bow"}, {"id": 6, "name": "string"}],
            "annotations": [{"id": 1, "image_id": 10, "category_id": 5, "bbox": [1, 1, 5, 5]}],
        }), encoding="utf-8")
        self.manifest = self.root / "manifest.csv"
        self.fields = ["frame_id", "source_video_id", "session_id", "archer_id", "frame_index",
                       "timestamp_ms", "image_path", "split", "annotation_file",
                       "annotation_image_id", "review_status", "source_sha256"]
        self.row = {"frame_id": "f1", "source_video_id": "sha256:" + ("a" * 64), "session_id": "s1",
                    "archer_id": "a1", "frame_index": "0", "timestamp_ms": "0",
                    "image_path": "images/f1.jpg", "split": "train", "annotation_file": "train.json",
                    "annotation_image_id": "10", "review_status": "approved",
                    "source_sha256": "a" * 64}
        self.write_manifest([self.row])

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self, rows):
        with self.manifest.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=self.fields)
            writer.writeheader()
            writer.writerows(rows)

    def run_gate(self):
        return readiness_gate(self.classes, self.root, self.manifest,
                              {"train": self.coco}, self.images)

    def test_approved_manifest_and_coco_pass(self):
        report = self.run_gate()
        self.assertTrue(report["ready"], report["errors"])
        self.assertEqual(report["splits"]["train"]["approved_manifest_rows"], 1)

    def test_pending_annotation_blocks_training(self):
        row = dict(self.row, review_status="pending")
        self.write_manifest([row])
        report = self.run_gate()
        self.assertFalse(report["ready"])
        self.assertTrue(any("not approved" in e for e in report["errors"]))

    def test_manifest_image_must_match_coco_filename(self):
        (self.images / "other.jpg").write_bytes(b"fixture")
        row = dict(self.row, image_path="images/other.jpg")
        self.write_manifest([row])
        report = self.run_gate()
        self.assertFalse(report["ready"])
        self.assertTrue(any("does not match COCO file_name" in e for e in report["errors"]))

    def test_every_coco_image_requires_approved_manifest_row(self):
        data = json.loads(self.coco.read_text(encoding="utf-8"))
        data["images"].append({"id": 11, "file_name": "f1.jpg", "width": 20, "height": 20})
        self.coco.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_gate()
        self.assertFalse(report["ready"])
        self.assertTrue(any("no approved manifest row" in e for e in report["errors"]))


if __name__ == "__main__":
    unittest.main()
