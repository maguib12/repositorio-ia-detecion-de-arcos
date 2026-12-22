import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_annotation_draft import validate_draft


class AnnotationDraftValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "frame.jpg").write_bytes(b"synthetic")
        self.annotation = self.root / "draft.json"
        self.classes = self.root / "classes.json"
        self.classes.write_text(json.dumps({"classes": [{"id": 0, "name": "bow"}]}), encoding="utf-8")
        self.data = {
            "images": [{"id": 1, "file_name": "frame.jpg", "width": 100, "height": 80, "frame_id": "f1"}],
            "categories": [{"id": 0, "name": "bow"}],
            "annotations": [{"id": 1, "image_id": 1, "category_id": 0,
                             "bbox": [10, 10, 20, 15], "area": 300, "iscrowd": 0}]
        }

    def tearDown(self):
        self.tmp.cleanup()

    def write(self):
        self.annotation.write_text(json.dumps(self.data), encoding="utf-8")

    def test_accepts_valid_draft_and_matching_taxonomy(self):
        self.write()
        self.assertEqual(validate_draft(self.annotation, self.root, self.classes), [])

    def test_rejects_bbox_outside_image(self):
        self.data["annotations"][0]["bbox"] = [90, 10, 20, 15]
        self.write()
        self.assertTrue(any("outside image bounds" in e for e in validate_draft(self.annotation, self.root)))

    def test_rejects_duplicate_annotation_ids(self):
        self.data["annotations"].append(dict(self.data["annotations"][0]))
        self.write()
        self.assertTrue(any("Duplicate annotations id" in e for e in validate_draft(self.annotation, self.root)))

    def test_rejects_unknown_category(self):
        self.data["annotations"][0]["category_id"] = 42
        self.write()
        self.assertTrue(any("category_id" in e and "unknown or invalid" in e for e in validate_draft(self.annotation, self.root)))

    def test_rejects_taxonomy_mismatch(self):
        self.data["categories"][0]["name"] = "unknown"
        self.write()
        self.assertTrue(any("do not exactly match" in e for e in validate_draft(self.annotation, self.root, self.classes)))

    def test_rejects_missing_image(self):
        self.data["images"][0]["file_name"] = "missing.jpg"
        self.write()
        self.assertTrue(any("does not exist" in e for e in validate_draft(self.annotation, self.root)))


if __name__ == "__main__":
    unittest.main()
