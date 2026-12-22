import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.check_split_leakage import audit_manifest, main


class SplitLeakageAuditTests(unittest.TestCase):
    def _manifest(self, path, rows):
        fields = ["source_video_id", "session_id", "split"]
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_detects_video_and_session_leakage_by_default(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.csv"
            self._manifest(path, [
                {"source_video_id": "video-A", "session_id": "session-A", "split": "train"},
                {"source_video_id": "video-B", "session_id": "session-A", "split": "val"},
                {"source_video_id": "video-C", "session_id": "session-B", "split": "test"},
            ])
            findings = audit_manifest(path)
            self.assertEqual(findings["source_video_id"]["leaked"], {})
            self.assertIn("session-A", findings["session_id"]["leaked"])

    def test_detects_video_leakage_even_when_sessions_differ(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.csv"
            self._manifest(path, [
                {"source_video_id": "video-A", "session_id": "session-A", "split": "train"},
                {"source_video_id": "video-A", "session_id": "session-B", "split": "test"},
            ])
            findings = audit_manifest(path)
            self.assertIn("video-A", findings["source_video_id"]["leaked"])

    def test_supports_single_explicit_group_column(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.csv"
            self._manifest(path, [
                {"source_video_id": "video-A", "session_id": "session-A", "split": "train"},
                {"source_video_id": "video-B", "session_id": "session-A", "split": "val"},
            ])
            findings = audit_manifest(path, "source_video_id")
            self.assertEqual(set(findings), {"source_video_id"})
            self.assertEqual(findings["source_video_id"]["leaked"], {})

    def test_cli_writes_json_report_with_leakage_details(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.csv"
            output = Path(temp) / "leakage.json"
            self._manifest(path, [
                {"source_video_id": "video-A", "session_id": "session-A", "split": "train"},
                {"source_video_id": "video-B", "session_id": "session-A", "split": "val"},
            ])
            with patch.object(sys, "argv", ["check_split_leakage", "--manifest", str(path),
                                             "--json-out", str(output)]):
                self.assertEqual(main(), 1)
            report = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(report["total_leaked_groups"], 1)
            self.assertEqual(report["leaked_groups"]["session_id"]["session-A"], ["train", "val"])

    def test_rejects_empty_group_value(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manifest.csv"
            self._manifest(path, [
                {"source_video_id": "video-A", "session_id": "", "split": "train"},
            ])
            with self.assertRaisesRegex(ValueError, "Empty session_id"):
                audit_manifest(path)


if __name__ == "__main__":
    unittest.main()
