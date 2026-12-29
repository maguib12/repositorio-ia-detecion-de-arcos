import base64
import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_next_package import validate_package


class NextPackageValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "package.json"
        self.data = {
            "format": "arqueria-vision-equipment-annotations", "formatVersion": 2,
            "bow": "recurvo", "partition": "quarantine", "splitUnit": "external-video-session",
            "classes": ["string", "upperLimb", "lowerLimb", "riser", "grip", "arrow",
                        "arrowRest", "nockingPoint", "stabilizer", "longStabilizer",
                        "sideStabilizer", "sight", "clicker", "plunger", "fingerTab", "stringServing"],
            "assets": [{"id": "img1", "dataUrl": "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xd9").decode()}],
            "annotations": [{
                "id": "ann1", "bow": "recurvo", "athleteId": "a1", "sequenceId": "s1",
                "frameIndex": 0, "timestampMs": 0, "view": "frontal",
                "image": {"assetId": "img1", "assetIncluded": True, "width": 100, "height": 80},
                "review": {"status": "approved"},
                "objects": [{"id": "o1", "class": "string", "box": {"x1": .1, "y1": .2, "x2": .8, "y2": .9},
                             "keypoints": [{"name": "top", "x": .2, "y": .2, "visibility": "visible"},
                                           {"name": "bottom", "x": .7, "y": .8, "visibility": "visible"}]}]
            }],
            "manifest": {"assetCount": 1, "annotationCount": 1}, "missingAssets": []
        }

    def tearDown(self):
        self.tmp.cleanup()

    def run_validation(self):
        self.path.write_text(json.dumps(self.data), encoding="utf-8")
        return validate_package(self.path)

    def test_accepts_valid_package_but_warns_missing_provenance(self):
        report = self.run_validation()
        self.assertTrue(report["ready_for_conversion"], report["errors"])
        self.assertTrue(any("SHA-256" in warning for warning in report["warnings"]))

    def test_accepts_verified_source_video_provenance(self):
        digest = "a" * 64
        self.data["annotations"][0]["sourceVideo"] = {"id": "sha256:" + digest, "sha256": digest,
            "mimeType": "video/mp4", "size": 2048, "durationMs": 9000}
        report = self.run_validation()
        self.assertTrue(report["ready_for_conversion"], report["errors"])
        self.assertEqual(report["source_video_count"], 1)
        self.assertEqual(report["missing_source_video_count"], 0)

    def test_rejects_invalid_source_video_hash(self):
        self.data["annotations"][0]["sourceVideo"] = {"id": "sha256:bad", "sha256": "bad"}
        report = self.run_validation()
        self.assertFalse(report["ready_for_conversion"])
        self.assertTrue(any("sourceVideo.sha256" in error for error in report["errors"]))

    def test_rejects_conflicting_hashes_for_same_sequence(self):
        second = json.loads(json.dumps(self.data["annotations"][0]))
        second["id"] = "ann2"
        second["sourceVideo"] = {"id": "sha256:" + "b" * 64, "sha256": "b" * 64}
        self.data["annotations"][0]["sourceVideo"] = {"id": "sha256:" + "a" * 64, "sha256": "a" * 64}
        self.data["annotations"].append(second)
        self.data["manifest"]["annotationCount"] = 2
        report = self.run_validation()
        self.assertFalse(report["ready_for_conversion"])
        self.assertTrue(any("conflicts" in error for error in report["errors"]))

    def test_rejects_missing_asset(self):
        self.data["assets"] = []
        self.assertFalse(self.run_validation()["ready_for_conversion"])

    def test_rejects_unapproved_annotation(self):
        self.data["annotations"][0]["review"]["status"] = "draft"
        self.assertFalse(self.run_validation()["ready_for_conversion"])

    def test_rejects_box_outside_normalized_bounds(self):
        self.data["annotations"][0]["objects"][0]["box"]["x2"] = 1.2
        self.assertFalse(self.run_validation()["ready_for_conversion"])


    def test_rejects_null_review_without_crashing(self):
        self.data["annotations"][0]["review"] = None
        report = self.run_validation()
        self.assertFalse(report["ready_for_conversion"])
        self.assertTrue(any("human-approved" in error for error in report["errors"]))

    def test_handles_null_manifest_without_crashing(self):
        self.data["manifest"] = None
        report = self.run_validation()
        self.assertTrue(report["ready_for_conversion"], report["errors"])
        self.assertTrue(any("manifest is missing" in warning for warning in report["warnings"]))

    def test_rejects_base64_that_is_not_an_image(self):
        self.data["assets"][0]["dataUrl"] = "data:image/jpeg;base64," + base64.b64encode(b"fake").decode()
        report = self.run_validation()
        self.assertFalse(report["ready_for_conversion"])
        self.assertTrue(any("bytes do not match" in error for error in report["errors"]))

    def test_rejects_wrong_taxonomy(self):
        self.data["classes"][0] = "bow"
        self.assertFalse(self.run_validation()["ready_for_conversion"])

    def test_rejects_training_partition_from_app(self):
        self.data["partition"] = "train"
        report = self.run_validation()
        self.assertFalse(report["ready_for_conversion"])
        self.assertTrue(any("must remain in quarantine" in error for error in report["errors"]))

    def test_rejects_athlete_split_unit_from_app(self):
        self.data["splitUnit"] = "athlete"
        report = self.run_validation()
        self.assertFalse(report["ready_for_conversion"])
        self.assertTrue(any("external-video-session" in error for error in report["errors"]))


if __name__ == "__main__":
    unittest.main()
