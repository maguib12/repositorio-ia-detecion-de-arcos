import unittest

from scripts.extract_video_frames import frame_identifier, sampling_stride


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


if __name__ == "__main__":
    unittest.main()
