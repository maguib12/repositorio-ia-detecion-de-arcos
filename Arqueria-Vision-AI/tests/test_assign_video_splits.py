import csv
import tempfile
import unittest
from pathlib import Path

from scripts.assign_video_splits import assign_splits


class VideoSplitAssignmentTests(unittest.TestCase):
    def _write_manifest(self, path, videos, sessions=None):
        fields = ["frame_id", "source_video_id", "source_sha256", "session_id", "split", "archery_profile", "review_status"]
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            for frame, digest in enumerate(videos):
                writer.writerow({
                    "frame_id": f"frame-{frame}",
                    "source_video_id": "sha256:" + digest,
                    "source_sha256": digest,
                    "session_id": sessions[frame] if sessions else f"session-{frame}",
                    "split": "quarantine",
                    "archery_profile": "recurve",
                    "review_status": "approved",
                })

    def test_assigns_groups_deterministically_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, first, second = root / "in.csv", root / "out1.csv", root / "out2.csv"
            digests = [f"{i:064x}" for i in range(10)]
            self._write_manifest(source, digests)
            report = assign_splits(source, first, "recurve")
            assign_splits(source, second, "recurve")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertEqual(report["independent_video_session_groups"], 10)
            with source.open(newline="", encoding="utf-8") as handle:
                self.assertTrue(all(row["split"] == "quarantine" for row in csv.DictReader(handle)))
            with first.open(newline="", encoding="utf-8") as handle:
                output = list(csv.DictReader(handle))
            self.assertEqual({row["split"] for row in output}, {"train", "val", "test"})

    def test_keeps_videos_from_same_session_together(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "in.csv", root / "out.csv"
            digests = [f"{i:064x}" for i in range(5)]
            self._write_manifest(source, digests, ["session-A", "session-A", "session-B", "session-C", "session-D"])
            assign_splits(source, output, "recurve")
            with output.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows[0]["split"], rows[1]["split"])

    def test_rejects_missing_provenance(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "in.csv", root / "out.csv"
            self._write_manifest(source, ["a" * 64, "b" * 64, "c" * 64])
            with source.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            rows[0]["source_video_id"] = ""
            with source.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "source_video_id is missing"):
                assign_splits(source, output, "recurve")
            self.assertFalse(output.exists())

    def test_rejects_unapproved_annotations(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "in.csv", root / "out.csv"
            self._write_manifest(source, ["a" * 64, "b" * 64, "c" * 64])
            with source.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            rows[0]["review_status"] = "pending"
            with source.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "only human-approved"):
                assign_splits(source, output, "recurve")
            self.assertFalse(output.exists())

    def test_rejects_missing_session_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "in.csv", root / "out.csv"
            self._write_manifest(source, ["a" * 64, "b" * 64, "c" * 64])
            with source.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            rows[0]["session_id"] = ""
            with source.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with self.assertRaisesRegex(ValueError, "session_id is required"):
                assign_splits(source, output, "recurve")
            self.assertFalse(output.exists())
    def test_requires_three_independent_groups(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "in.csv", root / "out.csv"
            self._write_manifest(source, ["a" * 64, "b" * 64], ["same", "same"])
            with self.assertRaisesRegex(ValueError, "At least 3"):
                assign_splits(source, output, "recurve")


if __name__ == "__main__":
    unittest.main()
