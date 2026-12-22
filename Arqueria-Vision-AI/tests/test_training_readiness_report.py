import json
import tempfile
import unittest
from pathlib import Path

from scripts.training_readiness_report import build_report


class TrainingReadinessReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.classes = self.root / "classes.json"
        self.classes.write_text(json.dumps({"classes": [
            {"id": 0, "name": "bow"}, {"id": 1, "name": "string"}]}), encoding="utf-8")
        self.profiles = self.root / "profiles.json"
        self.profiles.write_text(json.dumps({"profiles": {"recurve": {"components": [
            {"class_name": "bow"}, {"class_name": "string"}]}}}), encoding="utf-8")
        self.train = self.root / "train.json"
        self.val = self.root / "val.json"
        self.write_split(self.train, 1, "f-train", "video-train")
        self.write_split(self.val, 2, "f-val", "video-val")

    def tearDown(self):
        self.tmp.cleanup()

    def write_split(self, path, ident, frame, video):
        path.write_text(json.dumps({
            "images": [{"id": ident, "frame_id": frame, "source_video_id": video,
                        "session_id": "session-" + video, "width": 100, "height": 100}],
            "categories": [{"id": 0, "name": "bow"}, {"id": 1, "name": "string"}],
            "annotations": [
                {"id": ident * 10, "image_id": ident, "category_id": 0},
                {"id": ident * 10 + 1, "image_id": ident, "category_id": 1}],
            "info": {"component_checklist": [
                {"frame_id": frame, "profile": "recurve", "class_name": "bow",
                 "status": "visible", "reason": "", "reviewed": True},
                {"frame_id": frame, "profile": "recurve", "class_name": "string",
                 "status": "visible", "reason": "", "reviewed": True}]}
        }), encoding="utf-8")

    def run_report(self):
        return build_report(self.classes, self.profiles,
                            {"train": self.train, "val": self.val}, warn_below=0)

    def test_valid_structural_dataset_is_ready(self):
        report = self.run_report()
        self.assertTrue(report["ready"], report["issues"])
        self.assertEqual(report["summary"]["images"], 2)
        self.assertEqual(report["checklist"]["reviewed_rows"], 4)

    def test_unreviewed_checklist_blocks(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["info"]["component_checklist"][0]["reviewed"] = False
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("checklist_unreviewed", {i["code"] for i in report["issues"]})

    def test_source_video_leakage_blocks(self):
        data = json.loads(self.val.read_text(encoding="utf-8"))
        data["images"][0]["source_video_id"] = "video-train"
        self.val.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("split_leakage", {i["code"] for i in report["issues"]})

    def test_checklist_annotation_mismatch_blocks(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["info"]["component_checklist"][0]["status"] = "occluded"
        data["info"]["component_checklist"][0]["reason"] = "Tapado"
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("checklist_annotation_mismatch", {i["code"] for i in report["issues"]})

    def test_missing_checklist_blocks_by_default(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        del data["info"]["component_checklist"]
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("checklist_missing", {i["code"] for i in report["issues"]})


if __name__ == "__main__":
    unittest.main()
