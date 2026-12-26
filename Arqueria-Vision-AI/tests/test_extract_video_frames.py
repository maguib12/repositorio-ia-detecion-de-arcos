import unittest

from scripts.extract_video_frames import (
    existing_hashes_for_video, frame_identifier, sampling_stride
)


class VideoFrameExtractionHelpersTests(unittest.TestCase):
    def test_sampling_stride_never_zero(self):
        self.assertEqual(sampling_stride(30.0, 1.0), 30)
        self.assertEqual(sampling_stride(25.0, 2.0), 12)
        self.assertEqual(sampling_stride(0.5, 1.0), 1)

    def test_sampling_rejects_invalid_rates(self):
        with self.assertRaises(ValueError):
            sampling_stride(0, 1)
        with self.assertRaises(ValueError):
            sampling_stride(30, 0)

    def test_frame_id_is_stable(self):
        self.assertEqual(frame_identifier("video_abcdef", 42), "video_abcdef_f000000042")

    def test_duplicate_hashes_are_scoped_to_same_source_video(self):
        rows = [
            {"source_video_id": "video_a", "frame_sha256": "ABC123"},
            {"source_video_id": "video_b", "frame_sha256": "ABC123"},
            {"source_video_id": "video_a", "frame_sha256": "def456"},
        ]
        self.assertEqual(existing_hashes_for_video(rows, "video_a"), {"abc123", "def456"})
        self.assertEqual(existing_hashes_for_video(rows, "video_b"), {"abc123"})
        self.assertEqual(existing_hashes_for_video(rows, "video_c"), set())


if __name__ == "__main__":
    unittest.main()
