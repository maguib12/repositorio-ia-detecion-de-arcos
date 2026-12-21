import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.audit_dataset import audit, write_report


class DatasetAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "classes.json").write_text(json.dumps({
            "classes": [{"id": 0, "name": "bow", "display_name": "Arco"},
                        {"id": 1, "name": "string", "display_name": "Cuerda"},
                        {"id": 2, "name": "arrow", "display_name": "Flecha"}]}), encoding="utf-8")
        self.coco = self.root / "instances.json"
        self.coco.write_text(json.dumps({
            "images": [{"id": 10, "file_name": "a.jpg"}, {"id": 11, "file_name": "b.jpg"}],
            "categories": [{"id": 5, "name": "bow"}, {"id": 6, "name": "string"}],
            "annotations": [{"id": 1, "image_id": 10, "category_id": 5, "bbox": [0, 0, 1, 1]},
                            {"id": 2, "image_id": 10, "category_id": 6, "bbox": [0, 0, 1, 1]}]}), encoding="utf-8")
        self.manifest = self.root / "manifest.csv"
        with self.manifest.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["annotation_file", "annotation_image_id"])
            writer.writeheader()
            writer.writerow({"annotation_file": "instances.json", "annotation_image_id": "10"})
            writer.writerow({"annotation_file": "instances.json", "annotation_image_id": "999"})

    def tearDown(self):
        self.tmp.cleanup()

    def test_counts_zero_class_empty_image_and_manifest_links(self):
        report = audit(self.root / "classes.json", [self.coco], self.root, self.manifest)
        by_name = {row["class_name"]: row for row in report["classes"]}
        self.assertEqual(by_name["bow"]["instances"], 1)
        self.assertEqual(by_name["string"]["images_with_class"], 1)
        self.assertEqual(by_name["arrow"]["instances"], 0)
        self.assertEqual(report["empty_image_count"], 1)
        self.assertEqual(report["manifest_links"]["matched"], 1)
        self.assertEqual(len(report["manifest_links"]["unmatched"]), 1)
        self.assertTrue(any("arrow" in issue for issue in report["issues"]))

    def test_writes_json_and_csv(self):
        report = audit(self.root / "classes.json", [self.coco], self.root)
        out_json, out_csv = self.root / "report.json", self.root / "report.csv"
        write_report(report, out_json, out_csv)
        self.assertEqual(json.loads(out_json.read_text(encoding="utf-8"))["summary"]["total_instances"], 2)
        self.assertEqual(len(list(csv.DictReader(out_csv.open(encoding="utf-8")))), 3)


if __name__ == "__main__":
    unittest.main()
