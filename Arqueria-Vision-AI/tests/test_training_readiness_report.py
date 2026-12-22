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
            {"id": 0, "name": "bow", "display_name": "Arco"}, {"id": 1, "name": "string", "display_name": "Cuerda"}]}), encoding="utf-8")
        self.profiles = self.root / "profiles.json"
        self.profiles.write_text(json.dumps({"profiles": {"recurve": {"components": [
            {"class_name": "bow", "required": "visible_or_explain"}, {"class_name": "string", "required": "visible_or_explain"}]}}}), encoding="utf-8")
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
            "info": {"frame_profiles": [{"frame_id": frame, "profile": "recurve"}],
                     "component_checklist": [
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

    def test_profile_rejects_unknown_class(self):
        data = json.loads(self.profiles.read_text(encoding="utf-8"))
        data["profiles"]["recurve"]["components"].append({"class_name": "upper_limb", "required": "optional"})
        self.profiles.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unknown class"):
            self.run_report()

    def test_profile_rejects_duplicate_component(self):
        data = json.loads(self.profiles.read_text(encoding="utf-8"))
        data["profiles"]["recurve"]["components"].append({"class_name": "bow", "required": "optional"})
        self.profiles.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate class"):
            self.run_report()

    def test_profile_rejects_invalid_requirement(self):
        data = json.loads(self.profiles.read_text(encoding="utf-8"))
        data["profiles"]["recurve"]["components"][0]["required"] = "sometimes"
        self.profiles.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "invalid requirement"):
            self.run_report()

    def test_duplicate_coco_category_id_blocks(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["categories"].append({"id": 0, "name": "other"})
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("category_contract_mismatch", {i["code"] for i in report["issues"]})

    def test_duplicate_coco_category_name_blocks(self):
        data = json.loads(self.val.read_text(encoding="utf-8"))
        data["categories"].append({"id": 2, "name": "bow"})
        self.val.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("category_contract_mismatch", {i["code"] for i in report["issues"]})

    def test_negative_class_id_is_rejected(self):
        data = json.loads(self.classes.read_text(encoding="utf-8"))
        data["classes"][0]["id"] = -1
        self.classes.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "non-negative integer IDs"):
            self.run_report()

    def test_non_contiguous_class_ids_are_rejected(self):
        data = json.loads(self.classes.read_text(encoding="utf-8"))
        data["classes"][1]["id"] = 3
        self.classes.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "contiguous and zero-based"):
            self.run_report()

    def test_missing_display_name_is_rejected(self):
        data = json.loads(self.classes.read_text(encoding="utf-8"))
        del data["classes"][0]["display_name"]
        self.classes.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "display_name"):
            self.run_report()

    def test_untrimmed_class_name_is_rejected(self):
        data = json.loads(self.classes.read_text(encoding="utf-8"))
        data["classes"][0]["name"] = " bow "
        self.classes.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "display_name"):
            self.run_report()

    def test_boolean_class_id_is_rejected(self):
        data = json.loads(self.classes.read_text(encoding="utf-8"))
        data["classes"][0]["id"] = True
        self.classes.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "integer IDs"):
            self.run_report()

    def test_boolean_annotation_category_id_blocks(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["annotations"][0]["category_id"] = True
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("invalid_annotation_reference", {i["code"] for i in report["issues"]})

    def test_boolean_annotation_image_id_blocks(self):
        data = json.loads(self.val.read_text(encoding="utf-8"))
        data["annotations"][0]["image_id"] = True
        self.val.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("invalid_annotation_reference", {i["code"] for i in report["issues"]})

    def test_duplicate_annotation_ids_block(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["annotations"][1]["id"] = data["annotations"][0]["id"]
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("duplicate_or_invalid_annotation_ids", {i["code"] for i in report["issues"]})

    def test_boolean_image_id_blocks(self):
        data = json.loads(self.val.read_text(encoding="utf-8"))
        data["images"][0]["id"] = True
        self.val.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertFalse(report["ready"])
        self.assertIn("duplicate_or_invalid_image_ids", {i["code"] for i in report["issues"]})

    def test_missing_authoritative_frame_profile_blocks(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["info"]["frame_profiles"] = []
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertIn("frame_profile_missing", {i["code"] for i in report["issues"]})

    def test_checklist_profile_must_match_authoritative_profile(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["info"]["frame_profiles"] = [{"frame_id": "f-train", "profile": "recurve"}]
        data["info"]["component_checklist"][0]["profile"] = "compound"
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertIn("checklist_profile_mismatch", {i["code"] for i in report["issues"]})

    def test_duplicate_authoritative_frame_profile_blocks(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["info"]["frame_profiles"] = [
            {"frame_id": "f-train", "profile": "recurve"},
            {"frame_id": "f-train", "profile": "recurve"}]
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertIn("frame_profile_duplicate", {i["code"] for i in report["issues"]})

    def test_not_applicable_status_must_match_profile_requirement(self):
        data = json.loads(self.train.read_text(encoding="utf-8"))
        data["info"]["frame_profiles"] = [{"frame_id": "f-train", "profile": "recurve"}]
        data["info"]["component_checklist"][0]["status"] = "not_applicable"
        data["info"]["component_checklist"][0]["reason"] = "No corresponde"
        self.train.write_text(json.dumps(data), encoding="utf-8")
        report = self.run_report()
        self.assertIn("checklist_applicability_mismatch", {i["code"] for i in report["issues"]})


if __name__ == "__main__":
    unittest.main()
