import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.apply_annotation_review import apply_review


class ApplyAnnotationReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.coco = self.root / "instances.json"
        self.review = self.root / "review.csv"
        self.data = {
            "info": {"description": "synthetic"},
            "images": [{"id": 1, "file_name": "frame.jpg", "width": 100, "height": 80},
                       {"id": 2, "file_name": "empty.jpg", "width": 100, "height": 80}],
            "categories": [{"id": 0, "name": "bow"}],
            "annotations": [
                {"id": 10, "image_id": 1, "category_id": 0, "bbox": [1, 2, 3, 4]},
                {"id": 11, "image_id": 1, "category_id": 0, "bbox": [2, 3, 4, 5]},
                {"id": 12, "image_id": 1, "category_id": 0, "bbox": [3, 4, 5, 6]},
                {"id": 13, "image_id": 1, "category_id": 0, "bbox": [4, 5, 6, 7]},
            ],
        }
        self.coco.write_text(json.dumps(self.data), encoding="utf-8")
        with self.review.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["annotation_id", "image_id", "file_name", "category", "status"])
            writer.writeheader()
            for aid, status in [(10, "correcta"), (11, "corregir"), (12, "descartar")]:
                writer.writerow({"annotation_id": aid, "image_id": 1, "file_name": "frame.jpg", "category": "bow", "status": status})

    def tearDown(self):
        self.tmp.cleanup()

    def outputs(self):
        return [self.root / "clean.json", self.root / "pending.csv", self.root / "summary.json"]

    def test_only_correct_annotations_are_included_and_unreviewed_are_pending(self):
        clean, pending, summary = self.outputs()
        result = apply_review(self.coco, self.review, clean, pending, summary)
        output = json.loads(clean.read_text(encoding="utf-8"))
        self.assertEqual([a["id"] for a in output["annotations"]], [10])
        self.assertEqual(len(output["images"]), 2)
        self.assertEqual(result["counts_by_status"]["pendiente"], 1)
        with pending.open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["annotation_id"] for r in rows], ["11", "12", "13"])
        self.assertEqual(self.coco.read_text(encoding="utf-8"), json.dumps(self.data))

    def test_rejects_duplicate_csv_ids(self):
        with self.review.open("a", encoding="utf-8", newline="") as stream:
            stream.write('10,1,frame.jpg,bow,correcta\n')
        with self.assertRaisesRegex(ValueError, "duplicate annotation_id"):
            apply_review(self.coco, self.review, *self.outputs())

    def test_rejects_csv_ids_missing_from_coco(self):
        with self.review.open("a", encoding="utf-8", newline="") as stream:
            stream.write('999,1,frame.jpg,bow,correcta\n')
        with self.assertRaisesRegex(ValueError, "absent from COCO"):
            apply_review(self.coco, self.review, *self.outputs())

    def test_rejects_duplicate_coco_annotation_ids(self):
        duplicate = dict(self.data)
        duplicate["annotations"] = self.data["annotations"] + [dict(self.data["annotations"][0])]
        self.coco.write_text(json.dumps(duplicate), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate annotation id in COCO"):
            apply_review(self.coco, self.review, *self.outputs())

    def test_prevents_overwriting_source(self):
        with self.assertRaisesRegex(ValueError, "cannot overwrite"):
            apply_review(self.coco, self.review, self.coco, *self.outputs()[1:])


if __name__ == "__main__":
    unittest.main()
