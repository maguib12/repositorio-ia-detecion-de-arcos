import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.reconcile_manifest_coco import reconcile


class ReconcileManifestCocoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "images").mkdir()
        (self.root / "annotations").mkdir()
        (self.root / "images" / "frame-001.jpg").write_bytes(b"frame")
        self.manifest = self.root / "manifest.csv"
        self.coco = self.root / "annotations" / "train.json"
        self.row = {
            "frame_id": "frame-001", "image_path": "images/frame-001.jpg",
            "split": "train", "annotation_file": "annotations/train.json",
            "annotation_image_id": "10", "frame_sha256": ""
        }
        self.write_coco()
        self.write_manifest([self.row])

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self, rows):
        fields = list(self.row)
        with self.manifest.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def write_coco(self, images=None):
        data = {"images": images if images is not None else [
                    {"id": 10, "file_name": "images/frame-001.jpg", "width": 640, "height": 480}],
                "annotations": [], "categories": []}
        self.coco.write_text(json.dumps(data), encoding="utf-8")

    def test_matches_manifest_frame_to_coco_image(self):
        report = reconcile(self.manifest, self.root)
        self.assertEqual(report["matched_rows"], 1)
        self.assertEqual(report["unmatched_rows"], 0)
        self.assertEqual(report["orphan_coco_images"], 0)

    def test_rejects_wrong_coco_file_name(self):
        self.write_coco([{"id": 10, "file_name": "images/other.jpg", "width": 640, "height": 480}])
        report = reconcile(self.manifest, self.root)
        self.assertTrue(any("does not resolve to manifest image_path" in x["reason"]
                            for x in report["unmatched"]))

    def test_rejects_missing_coco_image_id(self):
        self.write_coco([])
        report = reconcile(self.manifest, self.root)
        self.assertTrue(any("not found in COCO images" in x["reason"] for x in report["unmatched"]))

    def test_reports_orphan_coco_image(self):
        self.write_coco([
            {"id": 10, "file_name": "images/frame-001.jpg", "width": 640, "height": 480},
            {"id": 11, "file_name": "images/other.jpg", "width": 640, "height": 480}
        ])
        report = reconcile(self.manifest, self.root)
        self.assertEqual(report["orphan_coco_images"], 1)
        self.assertEqual(report["orphan_images"][0]["annotation_image_id"], 11)

    def test_quarantine_can_omit_annotation_reference(self):
        row = dict(self.row, split="quarantine", annotation_file="", annotation_image_id="")
        self.write_manifest([row])
        report = reconcile(self.manifest, self.root)
        self.assertEqual(report["unmatched_rows"], 0)
        self.assertEqual(report["matched_rows"], 0)

    def test_rejects_duplicate_coco_image_ids(self):
        self.write_coco([
            {"id": 10, "file_name": "images/frame-001.jpg", "width": 640, "height": 480},
            {"id": 10, "file_name": "images/frame-001.jpg", "width": 640, "height": 480}
        ])
        report = reconcile(self.manifest, self.root)
        self.assertTrue(any("duplicated" in x["reason"] for x in report["unmatched"]))


if __name__ == "__main__":
    unittest.main()
