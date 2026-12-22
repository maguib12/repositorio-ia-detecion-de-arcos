import unittest
import numpy as np

from scripts.audit_frame_quality import difference_hash, hamming_distance, image_metrics


class FrameQualityTests(unittest.TestCase):
    def test_metrics_report_dimensions_and_quality(self):
        image = np.zeros((64, 96, 3), dtype=np.uint8)
        result = image_metrics(image)
        self.assertEqual(result["width"], 96)
        self.assertEqual(result["height"], 64)
        self.assertIn("underexposed", result["flags"])

    def test_difference_hash_and_distance(self):
        image = np.tile(np.arange(64, dtype=np.uint8), (64, 1))
        first = difference_hash(image)
        self.assertEqual(hamming_distance(first, first), 0)
        self.assertEqual(hamming_distance(0, 1), 1)

    def test_empty_image_rejected(self):
        with self.assertRaises(ValueError):
            image_metrics(None)


if __name__ == "__main__":
    unittest.main()
