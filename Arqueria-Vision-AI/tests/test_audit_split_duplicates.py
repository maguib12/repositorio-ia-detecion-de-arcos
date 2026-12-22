import csv
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from scripts.audit_split_duplicates import audit_split_duplicates


class AuditSplitDuplicatesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "images").mkdir()
        self.manifest = self.root / "manifest.csv"
        self.fields = ["frame_id", "image_path", "split", "source_video_id", "session_id"]
        self.rows = []

    def tearDown(self):
        self.tmp.cleanup()

    def add_image(self, name, split, image, frame_id):
        path = self.root / "images" / name
        self.assertTrue(cv2.imwrite(str(path), image))
        self.rows.append({
            "frame_id": frame_id, "image_path": f"images/{name}", "split": split,
            "source_video_id": f"video-{frame_id}", "session_id": f"session-{frame_id}"
        })

    def write_manifest(self):
        with self.manifest.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=self.fields)
            writer.writeheader()
            writer.writerows(self.rows)

    def test_exact_duplicate_across_splits_is_reported(self):
        image = np.zeros((64, 64), dtype=np.uint8)
        image[10:30, 10:30] = 255
        self.add_image("a.png", "train", image, "a")
        self.add_image("b.png", "test", image, "b")
        self.write_manifest()
        report = audit_split_duplicates(self.manifest, self.root)
        self.assertEqual(report["exact_cross_split_pairs"], 1)
        self.assertEqual(report["perceptual_cross_split_candidates"], 0)

    def test_same_split_duplicate_is_not_cross_split_leakage(self):
        image = np.zeros((64, 64), dtype=np.uint8)
        self.add_image("a.png", "train", image, "a")
        self.add_image("b.png", "train", image, "b")
        self.write_manifest()
        report = audit_split_duplicates(self.manifest, self.root)
        self.assertEqual(report["exact_cross_split_pairs"], 0)
        self.assertEqual(report["perceptual_cross_split_candidates"], 0)

    def test_perceptual_candidate_across_splits(self):
        image_a = np.zeros((64, 64), dtype=np.uint8)
        image_a[12:30, 12:30] = 255
        image_b = image_a.copy()
        image_b[0, 0] = 127
        self.add_image("a.png", "train", image_a, "a")
        self.add_image("b.png", "val", image_b, "b")
        self.write_manifest()
        report = audit_split_duplicates(self.manifest, self.root, distance_threshold=4)
        self.assertEqual(report["exact_cross_split_pairs"], 0)
        self.assertEqual(report["perceptual_cross_split_candidates"], 1)

    def test_rejects_empty_frame_id(self):
        image = np.zeros((64, 64), dtype=np.uint8)
        self.add_image("a.png", "train", image, "")
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "frame_id must be non-empty and unique"):
            audit_split_duplicates(self.manifest, self.root)

    def test_rejects_duplicate_frame_id(self):
        image = np.zeros((64, 64), dtype=np.uint8)
        self.add_image("a.png", "train", image, "same")
        self.add_image("b.png", "val", image, "same")
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "frame_id must be non-empty and unique"):
            audit_split_duplicates(self.manifest, self.root)

    def test_rejects_invalid_threshold_in_python_api(self):
        with self.assertRaisesRegex(ValueError, "distance_threshold must be an integer"):
            audit_split_duplicates(self.manifest, self.root, distance_threshold=65)

    def test_quarantine_is_not_scanned(self):
        image = np.zeros((64, 64), dtype=np.uint8)
        self.add_image("a.png", "quarantine", image, "a")
        self.write_manifest()
        report = audit_split_duplicates(self.manifest, self.root)
        self.assertEqual(report["frames_scanned"], 0)


if __name__ == "__main__":
    unittest.main()
