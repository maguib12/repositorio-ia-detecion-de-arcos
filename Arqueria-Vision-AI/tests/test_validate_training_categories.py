import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_training_categories import build_mapping


class TrainingCategoryMappingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.classes = self.root / "classes.json"
        self.coco = self.root / "instances.json"
        self.classes.write_text(json.dumps({"classes": [
            {"id": 0, "name": "bow"},
            {"id": 1, "name": "string"},
        ]}), encoding="utf-8")
        self.coco.write_text(json.dumps({
            "categories": [{"id": 7, "name": "bow"}, {"id": 42, "name": "string"}],
            "annotations": [{"id": 1, "category_id": 42}],
        }), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_maps_nonconsecutive_coco_ids_by_category_order(self):
        result = build_mapping(self.classes, [self.coco])
        mapping = result["files"][str(self.coco)]["category_id_to_label"]
        self.assertEqual(mapping, {"7": 0, "42": 1})

    def test_rejects_category_order_mismatch(self):
        data = json.loads(self.coco.read_text(encoding="utf-8"))
        data["categories"].reverse()
        self.coco.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "order/names"):
            build_mapping(self.classes, [self.coco])

    def test_rejects_unknown_annotation_category(self):
        data = json.loads(self.coco.read_text(encoding="utf-8"))
        data["annotations"][0]["category_id"] = 999
        self.coco.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unknown category_id"):
            build_mapping(self.classes, [self.coco])

    def test_rejects_non_contiguous_class_ids(self):
        data = json.loads(self.classes.read_text(encoding="utf-8"))
        data["classes"][1]["id"] = 3
        self.classes.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "contiguous"):
            build_mapping(self.classes, [self.coco])


    def test_next_v2_modality_taxonomies_are_exact_and_contiguous(self):
        root = Path(__file__).resolve().parents[1] / "configs"
        expected = {
            "classes.recurvo.next-v2.json": ["string", "upperLimb", "lowerLimb", "riser", "grip", "arrow", "arrowRest", "nockingPoint", "stabilizer", "longStabilizer", "sideStabilizer", "sight", "clicker", "plunger", "fingerTab", "stringServing"],
            "classes.compuesto.next-v2.json": ["string", "upperLimb", "lowerLimb", "riser", "grip", "arrow", "arrowRest", "nockingPoint", "stabilizer", "longStabilizer", "sideStabilizer", "upperCable", "lowerCable", "upperCam", "lowerCam", "sight", "peepSight", "dLoop", "releaseAid", "cableGuard", "cableSlide", "idlerWheel", "limbBolt", "stringServing"],
        }
        for filename, names in expected.items():
            config = json.loads((root / filename).read_text(encoding="utf-8"))
            rows = config["classes"]
            self.assertEqual([row["id"] for row in rows], list(range(len(names))))
            self.assertEqual([row["name"] for row in rows], names)
            self.assertEqual(config["status"], "candidate_pending_real_package_validation")
if __name__ == "__main__":
    unittest.main()
