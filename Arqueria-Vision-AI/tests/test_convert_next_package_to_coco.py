import base64
import json
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.convert_next_package_to_coco import convert_package, _session_pseudonym


class NextPackageConversionTests(unittest.TestCase):
    def test_converts_boxes_to_pixel_coco_and_keeps_keypoints_auxiliary(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "private-athlete-session-export.json", root / "draft.zip"
            package = {
                "format": "arqueria-vision-equipment-annotations",
                "formatVersion": 2,
                "bow": "recurvo",
                "partition": "quarantine",
                "splitUnit": "external-video-session",
                "classes": ["string", "upperLimb", "lowerLimb", "riser", "grip", "arrow",
                            "arrowRest", "nockingPoint", "stabilizer", "longStabilizer",
                            "sideStabilizer", "sight", "clicker", "plunger", "fingerTab", "stringServing"],
                "assets": [{"id": "img1", "dataUrl": "data:image/jpeg;base64," +
                            base64.b64encode(b"\xff\xd8\xff\xd9").decode()}],
                "annotations": [{
                    "id": "ann1", "bow": "recurvo", "athleteId": "athlete-1",
                    "sequenceId": "session-1", "frameIndex": 3, "timestampMs": 125,
                    "view": "frontal",
                    "image": {"assetId": "img1", "assetIncluded": True, "width": 100, "height": 80},
                    "review": {"status": "approved"},
                    "objects": [{
                        "id": "obj1", "class": "string",
                        "box": {"x1": 0.1, "y1": 0.2, "x2": 0.8, "y2": 0.9},
                        "keypoints": [
                            {"name": "top", "x": 0.2, "y": 0.2, "visibility": "visible"},
                            {"name": "bottom", "x": 0.7, "y": 0.8, "visibility": "visible"}
                        ]
                    }]
                }],
                "manifest": {"assetCount": 1, "annotationCount": 1},
                "missingAssets": []
            }
            package["annotations"][0]["sourceVideo"] = {"id": "sha256:" + "c" * 64,
                "sha256": "c" * 64, "mimeType": "video/mp4", "size": 2048, "durationMs": 9000}
            second = json.loads(json.dumps(package["annotations"][0]))
            second["id"] = "ann2"
            second["objects"][0]["id"] = "obj2"
            package["annotations"].append(second)
            source.write_text(json.dumps(package), encoding="utf-8")
            report = convert_package(source, output)
            self.assertEqual(report["status"], "draft_not_training_ready")
            with zipfile.ZipFile(output) as archive:
                coco = json.loads(archive.read("annotations/instances_draft.json"))
                keypoints = json.loads(archive.read("annotations/keypoints_auxiliary.json"))
                self.assertEqual(coco["annotations"][0]["bbox"], [10.0, 16.0, 70.0, 56.0])
                self.assertEqual(coco["annotations"][0]["category_id"], 1)
                classes = json.loads(archive.read("classes.json"))
                self.assertEqual(classes["profile"], "recurve")
                self.assertEqual(len(coco["images"]), 1)
                self.assertEqual(len(coco["annotations"]), 2)
                self.assertEqual(coco["images"][0]["frame_sha256"], hashlib.sha256(b"\xff\xd8\xff\xd9").hexdigest())
                self.assertEqual(len(keypoints), 2)
                self.assertTrue(coco["images"][0]["frame_id"].startswith("frame_"))
                self.assertTrue(coco["annotations"][0]["attributes"]["source_annotation_id"].startswith("annotation_"))
                self.assertTrue(coco["annotations"][0]["attributes"]["source_object_id"].startswith("object_"))
                self.assertTrue(keypoints[0]["source_annotation_id"].startswith("annotation_"))
                self.assertTrue(keypoints[0]["source_object_id"].startswith("object_"))
                self.assertEqual(coco["images"][0]["source_video_id"], "sha256:" + "c" * 64)
                self.assertEqual(coco["images"][0]["source_sha256"], "c" * 64)
                self.assertTrue(coco["images"][0]["archer_id"].startswith("archer_"))
                self.assertTrue(coco["images"][0]["session_id"].startswith("session_"))
                self.assertNotEqual(coco["images"][0]["archer_id"], "athlete-1")
                self.assertNotEqual(coco["images"][0]["session_id"], "session-1")
                manifest = archive.read("dataset-manifest.csv").decode("utf-8")
                self.assertIn("sha256:" + "c" * 64 + ",session_", manifest)
                self.assertIn("," + coco["images"][0]["session_id"] + ",", manifest)
                self.assertIn(",archer_", manifest)
                self.assertNotIn("athlete-1", manifest)
                self.assertNotIn("session-1", manifest)
                self.assertNotIn("ann1", manifest)
                self.assertNotIn("obj1", manifest)
                self.assertIn("annotation_file,annotation_image_id", manifest)
                self.assertIn("annotations/instances_draft.json,1,approved,", manifest)
                self.assertIn(",recurve,front", manifest)
                self.assertEqual(len(manifest.strip().splitlines()), 2)
                self.assertIn("images/recurvo_frame_000001.jpg", archive.namelist())
                exported_bytes = b"".join(archive.read(name) for name in archive.namelist() if not name.startswith("images/"))
                for private_id in (b"athlete-1", b"session-1", b"ann1", b"ann2", b"obj1", b"obj2",
                                   b"private-athlete-session-export.json"):
                    self.assertNotIn(private_id, exported_bytes)


    def test_session_pseudonym_is_stable_and_scoped_to_athlete(self):
        first = _session_pseudonym("athlete-1", "session-1")
        repeated = _session_pseudonym("athlete-1", "session-1")
        other_athlete = _session_pseudonym("athlete-2", "session-1")
        other_session = _session_pseudonym("athlete-1", "session-2")
        self.assertEqual(first, repeated)
        self.assertNotEqual(first, other_athlete)
        self.assertNotEqual(first, other_session)
        self.assertTrue(first.startswith("session_"))
        self.assertNotIn("athlete-1", first)
        self.assertNotIn("session-1", first)
    def test_rejects_reused_asset_with_inconsistent_dimensions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "package.json", root / "draft.zip"
            package = {
                "format": "arqueria-vision-equipment-annotations",
                "formatVersion": 2, "bow": "recurvo", "partition": "quarantine",
                "splitUnit": "external-video-session",
                "classes": ["string", "upperLimb", "lowerLimb", "riser", "grip", "arrow",
                            "arrowRest", "nockingPoint", "stabilizer", "longStabilizer",
                            "sideStabilizer", "sight", "clicker", "plunger", "fingerTab", "stringServing"],
                "assets": [{"id": "img1", "dataUrl": "data:image/jpeg;base64," +
                            base64.b64encode(b"\xff\xd8\xff\xd9").decode()}],
                "annotations": [{
                    "id": "ann1", "bow": "recurvo", "athleteId": "athlete-1",
                    "sequenceId": "session-1", "frameIndex": 3, "timestampMs": 125,
                    "view": "frontal",
                    "image": {"assetId": "img1", "assetIncluded": True, "width": 100, "height": 80},
                    "review": {"status": "approved"},
                    "objects": [{"id": "obj1", "class": "string",
                        "box": {"x1": 0.1, "y1": 0.2, "x2": 0.8, "y2": 0.9},
                        "keypoints": [
                            {"name": "top", "x": 0.2, "y": 0.2, "visibility": "visible"},
                            {"name": "bottom", "x": 0.7, "y": 0.8, "visibility": "visible"}]}]
                }, {
                    "id": "ann2", "bow": "recurvo", "athleteId": "athlete-1",
                    "sequenceId": "session-1", "frameIndex": 3, "timestampMs": 125,
                    "view": "frontal",
                    "image": {"assetId": "img1", "assetIncluded": True, "width": 200, "height": 80},
                    "review": {"status": "approved"}, "objects": [{"id": "obj2", "class": "string",
                        "box": {"x1": 0.1, "y1": 0.2, "x2": 0.8, "y2": 0.9},
                        "keypoints": [
                            {"name": "top", "x": 0.2, "y": 0.2, "visibility": "visible"},
                            {"name": "bottom", "x": 0.7, "y": 0.8, "visibility": "visible"}]}]
                }],
                "manifest": {"assetCount": 1, "annotationCount": 2}, "missingAssets": []
            }
            source.write_text(json.dumps(package), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Inconsistent image dimensions"):
                convert_package(source, output)
            self.assertFalse(output.exists())

    def test_rejects_unvalidated_package(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "bad.json", root / "out.zip"
            source.write_text(json.dumps({"format": "wrong"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                convert_package(source, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
