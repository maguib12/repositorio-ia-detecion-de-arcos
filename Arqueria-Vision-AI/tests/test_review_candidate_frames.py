import csv
import json
import tempfile
import unittest
from pathlib import Path

from scripts.review_candidate_frames import build_gallery


class CandidateGalleryTests(unittest.TestCase):
    def test_gallery_contains_only_quarantine_and_does_not_modify_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "images").mkdir()
            (root / "images" / "a.jpg").write_bytes(b"fixture")
            manifest = root / "manifest.csv"
            fields = ["frame_id", "image_path", "split", "review_status",
                      "source_video_id", "session_id", "archer_id", "timestamp_ms"]
            rows = [
                {"frame_id":"f1","image_path":"images/a.jpg","split":"quarantine",
                 "review_status":"pending","source_video_id":"v1","session_id":"s1",
                 "archer_id":"a1","timestamp_ms":"100"},
                {"frame_id":"f2","image_path":"images/a.jpg","split":"train",
                 "review_status":"approved","source_video_id":"v1","session_id":"s1",
                 "archer_id":"a1","timestamp_ms":"200"},
            ]
            with manifest.open("w", newline="", encoding="utf-8") as handle:
                writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(rows)
            before=manifest.read_bytes()
            report=root/"quality.json"
            report.write_text(json.dumps({"frames":[{"frame_id":"f1","width":640,"height":480,
                "laplacian_variance":42,"mean_brightness":90,"flags":["possible_blur"]}]}))
            output=root/"gallery.html"
            self.assertEqual(build_gallery(manifest,root,report,output),1)
            page=output.read_text()
            self.assertIn("f1",page)
            self.assertNotIn('"f2"',page)
            self.assertEqual(manifest.read_bytes(),before)


if __name__ == "__main__":
    unittest.main()
