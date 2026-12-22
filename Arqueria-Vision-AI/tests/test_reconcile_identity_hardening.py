import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.reconcile_manifest_coco import reconcile


class ReconcileIdentityHardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "images").mkdir()
        (self.root / "annotations").mkdir()
        (self.root / "images" / "frame.jpg").write_bytes(b"frame")
        self.manifest = self.root / "manifest.csv"
        self.coco = self.root / "annotations" / "train.json"
        self.row = {"frame_id": "frame-1", "image_path": "images/frame.jpg",
                    "split": "train", "annotation_file": "annotations/train.json",
                    "annotation_image_id": "1"}
        self.write_coco([{"id": 1, "file_name": "images/frame.jpg"}])
        self.write_manifest([self.row])

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self, rows):
        fields = list(self.row)
        with self.manifest.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def write_coco(self, images):
        self.coco.write_text(json.dumps({"images": images, "annotations": [], "categories": []}),
                             encoding="utf-8")

    def test_boolean_coco_image_id_is_rejected(self):
        self.write_coco([{"id": True, "file_name": "images/frame.jpg"}])
        report = reconcile(self.manifest, self.root)
        self.assertGreater(report["unmatched_rows"], 0)
        self.assertIn("invalid image IDs", report["unmatched"][0]["reason"])

    def test_non_integer_coco_image_id_is_rejected(self):
        self.write_coco([{"id": "1", "file_name": "images/frame.jpg"}])
        report = reconcile(self.manifest, self.root)
        self.assertGreater(report["unmatched_rows"], 0)
        self.assertIn("invalid image IDs", report["unmatched"][0]["reason"])

    def test_duplicate_manifest_frame_id_is_reported(self):
        self.write_manifest([self.row, dict(self.row, annotation_image_id="1")])
        report = reconcile(self.manifest, self.root)
        self.assertTrue(any(x["reason"] == "duplicate frame_id in manifest"
                            for x in report["unmatched"]))


if __name__ == "__main__":
    unittest.main()
