import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_coco import validate


class ValidateCocoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.images = self.root / "images"
        self.images.mkdir()
        (self.images / "frame.jpg").write_bytes(b"test placeholder")
        self.annotations = self.root / "instances.json"

    def tearDown(self):
        self.tmp.cleanup()

    def write_dataset(self, **overrides):
        data = {
            "images": [{"id": 1, "file_name": "frame.jpg", "width": 100, "height": 80}],
            "annotations": [{"id": 1, "image_id": 1, "category_id": 0, "bbox": [10, 10, 20, 20]}],
            "categories": [{"id": 0, "name": "bow"}],
        }
        data.update(overrides)
        self.annotations.write_text(json.dumps(data), encoding="utf-8")

    def test_valid_dataset(self):
        self.write_dataset()
        self.assertEqual(validate(self.annotations, self.images), [])

    def test_unknown_category(self):
        self.write_dataset(annotations=[{"id": 1, "image_id": 1, "category_id": 99, "bbox": [1, 1, 5, 5]}])
        self.assertTrue(any("unknown category_id" in e for e in validate(self.annotations, self.images)))

    def test_bbox_outside_image(self):
        self.write_dataset(annotations=[{"id": 1, "image_id": 1, "category_id": 0, "bbox": [90, 70, 20, 20]}])
        self.assertTrue(any("outside image bounds" in e for e in validate(self.annotations, self.images)))

    def test_missing_image(self):
        self.write_dataset(images=[{"id": 1, "file_name": "missing.jpg", "width": 100, "height": 80}])
        self.assertTrue(any("image files missing" in e for e in validate(self.annotations, self.images)))

    def test_rejects_non_finite_bbox(self):
        self.write_dataset(annotations=[{"id": 1, "image_id": 1, "category_id": 0, "bbox": [1, 1, float("nan"), 2]}])
        self.assertTrue(any("finite numbers" in e for e in validate(self.annotations, self.images)))

    def test_rejects_path_traversal(self):
        self.write_dataset(images=[{"id": 1, "file_name": "../outside.jpg", "width": 100, "height": 80}])
        self.assertTrue(any("escapes image root" in e for e in validate(self.annotations, self.images)))

    def test_rejects_duplicate_annotation_ids(self):
        self.write_dataset(annotations=[
            {"id": 1, "image_id": 1, "category_id": 0, "bbox": [1, 1, 5, 5]},
            {"id": 1, "image_id": 1, "category_id": 0, "bbox": [2, 2, 5, 5]},
        ])
        self.assertTrue(any("Duplicate annotation IDs" in e for e in validate(self.annotations, self.images)))


if __name__ == "__main__":
    unittest.main()
