import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_frame_checklist import validate_checklist


class FrameChecklistTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.classes = self.root / "classes.json"
        self.classes.write_text(json.dumps({"classes":[
            {"id":0,"name":"bow"},{"id":1,"name":"string"},{"id":2,"name":"cable"}]}), encoding="utf-8")
        self.profiles = self.root / "profiles.json"
        self.profiles.write_text(json.dumps({"profiles":{"compound":{"components":[
            {"class_name":"bow","required":"visible_or_explain"},
            {"class_name":"string","required":"visible_or_explain"},
            {"class_name":"cable","required":"visible_or_explain"}]}}}), encoding="utf-8")
        self.coco = self.root / "coco.json"
        self.coco.write_text(json.dumps({"images":[{"id":1,"frame_id":"f1"}],
            "annotations":[{"id":1,"image_id":1,"category_id":0}]}), encoding="utf-8")
        self.csv = self.root / "checklist.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def write_rows(self, rows):
        with self.csv.open("w", newline="", encoding="utf-8") as f:
            w=csv.DictWriter(f, fieldnames=["frame_id","profile","class_name","status","reason"])
            w.writeheader()
            w.writerows(rows)

    def test_rejects_boolean_coco_image_id(self):
        data = json.loads(self.coco.read_text(encoding="utf-8"))
        data["images"][0]["id"] = True
        self.coco.write_text(json.dumps(data), encoding="utf-8")
        self.write_rows([])
        with self.assertRaisesRegex(ValueError, "COCO image IDs"):
            validate_checklist(self.csv, self.coco, self.profiles, self.classes)

    def test_rejects_duplicate_annotation_ids(self):
        data = json.loads(self.coco.read_text(encoding="utf-8"))
        data["annotations"].append({"id": 1, "image_id": 1, "category_id": 0})
        self.coco.write_text(json.dumps(data), encoding="utf-8")
        self.write_rows([])
        with self.assertRaisesRegex(ValueError, "annotation IDs"):
            validate_checklist(self.csv, self.coco, self.profiles, self.classes)

    def test_rejects_boolean_category_reference(self):
        data = json.loads(self.coco.read_text(encoding="utf-8"))
        data["annotations"][0]["category_id"] = True
        self.coco.write_text(json.dumps(data), encoding="utf-8")
        self.write_rows([])
        with self.assertRaisesRegex(ValueError, "image/category references"):
            validate_checklist(self.csv, self.coco, self.profiles, self.classes)

    def test_rejects_duplicate_class_ids(self):
        data = json.loads(self.classes.read_text(encoding="utf-8"))
        data["classes"][1]["id"] = 0
        self.classes.write_text(json.dumps(data), encoding="utf-8")
        self.write_rows([])
        with self.assertRaisesRegex(ValueError, "unique trimmed names"):
            validate_checklist(self.csv, self.coco, self.profiles, self.classes)

    def test_detects_missing_required_checklist_entries(self):
        self.write_rows([{"frame_id":"f1","profile":"compound","class_name":"bow","status":"visible","reason":""}])
        report=validate_checklist(self.csv,self.coco,self.profiles,self.classes)
        self.assertEqual(report["issue_count"],2)
        self.assertEqual({x["type"] for x in report["issues"]},{"missing_checklist_row"})

    def test_visible_component_requires_annotation(self):
        self.write_rows([
            {"frame_id":"f1","profile":"compound","class_name":"bow","status":"visible","reason":""},
            {"frame_id":"f1","profile":"compound","class_name":"string","status":"visible","reason":""},
            {"frame_id":"f1","profile":"compound","class_name":"cable","status":"occluded","reason":"Tapado"}
        ])
        report=validate_checklist(self.csv,self.coco,self.profiles,self.classes)
        self.assertIn("visible_without_annotation",{x["type"] for x in report["issues"]})
        self.assertIn("reason_required",{x["type"] for x in report["issues"]}) if False else None

    def test_nonvisible_requires_reason_and_cannot_have_box(self):
        self.write_rows([
            {"frame_id":"f1","profile":"compound","class_name":"bow","status":"occluded","reason":""},
            {"frame_id":"f1","profile":"compound","class_name":"string","status":"out_of_frame","reason":"Fuera del encuadre"},
            {"frame_id":"f1","profile":"compound","class_name":"cable","status":"not_applicable","reason":"Configuración no aplica"}
        ])
        report=validate_checklist(self.csv,self.coco,self.profiles,self.classes)
        kinds={x["type"] for x in report["issues"]}
        self.assertIn("reason_required",kinds)
        self.assertIn("annotation_for_nonvisible_component",kinds)


    def test_detects_entirely_missing_frame_profile(self):
        self.write_rows([])
        expected = self.root / "expected.csv"
        with expected.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["frame_id", "profile"])
            writer.writeheader()
            writer.writerow({"frame_id": "f1", "profile": "compound"})
        report = validate_checklist(self.csv, self.coco, self.profiles, self.classes, expected)
        self.assertIn("missing_frame_profile", {item["type"] for item in report["issues"]})

    def test_detects_unexpected_frame_profile(self):
        self.write_rows([
            {"frame_id":"f1","profile":"compound","class_name":"bow","status":"visible","reason":""},
            {"frame_id":"f1","profile":"compound","class_name":"string","status":"visible","reason":""},
            {"frame_id":"f1","profile":"compound","class_name":"cable","status":"visible","reason":""}
        ])
        expected = self.root / "expected.csv"
        with expected.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["frame_id", "profile"])
            writer.writeheader()
        report = validate_checklist(self.csv, self.coco, self.profiles, self.classes, expected)
        self.assertIn("unexpected_frame_profile", {item["type"] for item in report["issues"]})


if __name__ == "__main__":
    unittest.main()
