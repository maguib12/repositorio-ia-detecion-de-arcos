import json
import tempfile
import unittest
from pathlib import Path

from scripts.audit_annotation_quality import audit_annotations, intersection_over_union


class AnnotationQualityAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "draft.json"
        self.data = {
            "images": [{"id": 1, "width": 100, "height": 100},
                       {"id": 2, "width": 100, "height": 100}],
            "categories": [{"id": 0, "name": "bow"}, {"id": 1, "name": "string"}],
            "annotations": [
                {"id": 1, "image_id": 1, "category_id": 0, "bbox": [10, 10, 40, 40]},
                {"id": 2, "image_id": 1, "category_id": 0, "bbox": [10, 10, 40, 40]},
                {"id": 3, "image_id": 1, "category_id": 1, "bbox": [70, 70, 2, 2]}
            ]
        }
        self.path.write_text(json.dumps(self.data), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_iou(self):
        self.assertAlmostEqual(intersection_over_union([0, 0, 10, 10], [5, 5, 10, 10]), 25 / 175)

    def test_reports_unannotated_frames_and_class_counts(self):
        report = audit_annotations(self.path)
        self.assertEqual(report["unannotated_image_ids"], [2])
        self.assertEqual(report["class_summary"][0]["annotation_count"], 2)

    def test_flags_tiny_boxes_and_duplicate_overlap(self):
        report = audit_annotations(self.path)
        kinds = {w["type"] for w in report["warnings"]}
        self.assertIn("very_small_box", kinds)
        self.assertIn("high_overlap_same_class", kinds)

    def test_cross_class_overlap_is_distinguished(self):
        self.data["annotations"][2]["bbox"] = [10, 10, 40, 40]
        self.path.write_text(json.dumps(self.data), encoding="utf-8")
        report = audit_annotations(self.path)
        self.assertIn("high_overlap_different_classes", {w["type"] for w in report["warnings"]})


if __name__ == "__main__":
    unittest.main()
