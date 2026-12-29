import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.freeze_training_snapshot import build_snapshot


class FreezeTrainingSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "images").mkdir()
        (self.root / "annotations").mkdir()
        (self.root / "images" / "frame.jpg").write_bytes(b"synthetic-image")
        (self.root / "images" / "frame-val.jpg").write_bytes(b"synthetic-val-image")
        self.classes = self.root / "classes.json"
        self.classes.write_text('{"status":"approved","profile":"recurvo","classes":[{"id":0,"name":"bow"}]}', encoding="utf-8")
        self.profiles = self.root / "profiles.json"
        self.profiles.write_text('{"profiles":{"recurve":{"components":[]}}}', encoding="utf-8")
        self.contract = self.root / "contract.json"
        self.contract.write_text('{"contract_version":"draft"}', encoding="utf-8")
        self.coco = self.root / "annotations" / "train.json"
        self.coco.write_text(json.dumps({
            "info": {"profile": "recurve"}, "images": [{"id": 1, "file_name": "../images/frame.jpg", "archery_profile": "recurve"}],
            "annotations": [{"id": 1, "image_id": 1, "category_id": 1}],
            "categories": [{"id": 1, "name": "bow"}]}), encoding="utf-8")
        self.val = self.root / "annotations" / "val.json"
        self.val.write_text(json.dumps({
            "info": {"profile": "recurve"}, "images": [{"id": 2, "file_name": "../images/frame-val.jpg", "archery_profile": "recurve"}],
            "annotations": [{"id": 2, "image_id": 2, "category_id": 1}],
            "categories": [{"id": 1, "name": "bow"}]}), encoding="utf-8")
        self.manifest = self.root / "manifest.csv"
        self.write_manifest([
            ["frame-a", "sha256:" + "a" * 64, "session-a", "archer-a", "images/frame.jpg",
             "train", "annotations/train.json", "1", "approved", "a" * 64, "recurve"],
            ["frame-b", "sha256:" + "b" * 64, "session-b", "archer-b", "images/frame-val.jpg",
             "val", "annotations/val.json", "2", "approved", "b" * 64, "recurve"],
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self, rows):
        fields = ["frame_id", "source_video_id", "session_id", "archer_id",
                  "image_path", "split", "annotation_file", "annotation_image_id",
                  "review_status", "source_sha256", "archery_profile"]
        with self.manifest.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(fields)
            writer.writerows(rows)

    def call(self):
        return build_snapshot(self.root, self.manifest, self.classes, self.profiles,
                              self.contract, {"train": self.coco, "val": self.val})

    def test_freezes_hashes_and_approved_frames(self):
        report = self.call()
        self.assertEqual(report["approved_frames"], 2)
        self.assertEqual(len(report["snapshot_sha256"]), 64)
        self.assertEqual(report["splits"]["train"]["images"], 1)

    def test_unapproved_frame_is_rejected(self):
        rows = list(csv.reader(self.manifest.open(encoding="utf-8")))[1:]
        rows[0][8] = "pending"
        self.write_manifest(rows)
        with self.assertRaisesRegex(ValueError, "not approved"):
            self.call()

    def test_video_leakage_is_rejected(self):
        rows = list(csv.reader(self.manifest.open(encoding="utf-8")))[1:]
        rows[1][1] = "sha256:" + "a" * 64
        rows[1][9] = "a" * 64
        self.write_manifest(rows)
        with self.assertRaisesRegex(ValueError, "Leakage"):
            self.call()

    def test_video_identity_must_match_source_hash(self):
        rows = list(csv.reader(self.manifest.open(encoding="utf-8")))[1:]
        rows[0][1] = "sha256:" + "c" * 64
        self.write_manifest(rows)
        with self.assertRaisesRegex(ValueError, "source_video_id does not match source_sha256"):
            self.call()

    def test_unapproved_taxonomy_cannot_freeze_snapshot(self):
        self.classes.write_text('{"status":"candidate","classes":[{"id":0,"name":"bow"}]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "status approved"):
            self.call()
    def test_non_contiguous_class_ids_cannot_freeze_snapshot(self):
        self.classes.write_text('{"status":"approved","profile":"recurvo","classes":[{"id":0,"name":"bow"},{"id":2,"name":"string"}]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "contiguous from zero"):
            self.call()

    def test_boolean_class_id_cannot_freeze_snapshot(self):
        self.classes.write_text('{"status":"approved","profile":"recurvo","classes":[{"id":true,"name":"bow"}]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "non-boolean integer"):
            self.call()
    def test_manifest_profile_must_match_model_classes(self):
        rows = list(csv.reader(self.manifest.open(encoding="utf-8")))[1:]
        rows[0][10] = "compound"
        self.write_manifest(rows)
        with self.assertRaisesRegex(ValueError, "archery_profile does not match"):
            self.call()

    def test_coco_profile_must_match_model_classes(self):
        data = json.loads(self.val.read_text(encoding="utf-8"))
        data["info"]["profile"] = "compound"
        self.val.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "COCO profile does not match"):
            self.call()

    def test_coco_taxonomy_must_match_model_classes(self):
        data = json.loads(self.val.read_text(encoding="utf-8"))
        data["categories"] = [{"id": 1, "name": "upper_limb"}]
        self.val.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "COCO categories do not exactly match"):
            self.call()
    def test_exact_duplicate_frame_across_splits_is_rejected(self):
        (self.root / "images" / "frame-val.jpg").write_bytes(b"synthetic-image")
        with self.assertRaisesRegex(ValueError, "Exact duplicate frame content crosses splits"):
            self.call()

    def test_missing_image_is_rejected(self):
        rows = list(csv.reader(self.manifest.open(encoding="utf-8")))[1:]
        rows[0][4] = "images/missing.jpg"
        self.write_manifest(rows)
        with self.assertRaisesRegex(ValueError, "does not exist"):
            self.call()


if __name__ == "__main__":
    unittest.main()
