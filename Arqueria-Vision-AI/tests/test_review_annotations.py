import json
import tempfile
import unittest
from pathlib import Path

from scripts.review_annotations import build_review


class AnnotationReviewTests(unittest.TestCase):
    def test_builds_gallery_and_detects_suspicious_bbox(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "images").mkdir()
            (root / "images" / "frame.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="80"></svg>', encoding="utf-8")
            coco = root / "instances.json"
            coco.write_text(json.dumps({
                "images": [{"id": 1, "file_name": "frame.svg", "width": 100, "height": 80}],
                "categories": [{"id": 0, "name": "bow"}],
                "annotations": [{"id": 7, "image_id": 1, "category_id": 0, "bbox": [-2, 3, 120, 10]}]
            }), encoding="utf-8")
            out = root / "reports" / "review.html"
            images, boxes = build_review(coco, root / "images", out)
            self.assertEqual((images, boxes), (1, 1))
            page = out.read_text(encoding="utf-8")
            self.assertIn("caja fuera de los límites de imagen", page)
            self.assertIn("Exportar revisión CSV", page)
            self.assertIn("annotation-review.csv", page)

    def test_rejects_image_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            coco = root / "instances.json"
            coco.write_text(json.dumps({
                "images": [{"id": 1, "file_name": "../outside.png", "width": 10, "height": 10}],
                "categories": [], "annotations": []
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                build_review(coco, root / "images", root / "review.html")


if __name__ == "__main__":
    unittest.main()
