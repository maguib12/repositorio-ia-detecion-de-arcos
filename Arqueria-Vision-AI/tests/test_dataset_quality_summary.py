import unittest

from scripts.dataset_quality_summary import build_summary


class DatasetQualitySummaryTests(unittest.TestCase):
    def test_exact_cross_split_duplicate_blocks(self):
        report = build_summary(
            readiness={"status": "READY", "summary": {"images": 10, "annotations": 20},
                       "issues": []},
            split_duplicates={"exact_cross_split_pairs": 1,
                              "perceptual_cross_split_candidates": 2},
            split_leakage={"groups": {}, "leaked_groups": {}, "total_leaked_groups": 0})
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["summary"]["blockers"], 1)
        self.assertEqual(report["summary"]["warnings"], 1)

    def test_video_or_session_leakage_blocks(self):
        report = build_summary(split_leakage={
            "groups": {"source_video_id": 4, "session_id": 2},
            "leaked_groups": {"source_video_id": {}, "session_id": {"session-A": ["train", "val"]}},
            "total_leaked_groups": 1})
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["metrics"]["split_leakage"]["total_leaked_groups"], 1)
        self.assertIn("video_session_split_leakage", {x["code"] for x in report["issues"]})

    def test_perceptual_candidates_are_warnings(self):
        report = build_summary(
            readiness={"status": "READY", "summary": {"images": 10, "annotations": 20},
                       "issues": []},
            split_duplicates={"exact_cross_split_pairs": 0,
                              "perceptual_cross_split_candidates": 3},
            split_leakage={"groups": {}, "leaked_groups": {}, "total_leaked_groups": 0})
        self.assertEqual(report["status"], "READY_WITH_WARNINGS")
        self.assertTrue(report["ready"])

    def test_reconciliation_mismatch_blocks(self):
        report = build_summary(reconciliation={
            "manifest_rows": 4, "matched_rows": 3,
            "unmatched_rows": 1, "orphan_coco_images": 0})
        self.assertEqual(report["status"], "BLOCKED")

    def test_missing_readiness_is_not_a_pass(self):
        report = build_summary()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertFalse(report["ready"])
        self.assertIn("report_not_supplied", {x["code"] for x in report["issues"]})

    def test_missing_split_leakage_report_is_unverified(self):
        report = build_summary()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertFalse(report["ready"])
        self.assertIn("report_not_supplied", {x["code"] for x in report["issues"]})
        self.assertIn("split_leakage", {x["source"] for x in report["issues"]})

    def test_readiness_blocker_propagates(self):
        report = build_summary(readiness={
            "status": "BLOCKED",
            "summary": {"images": 0, "annotations": 0, "blockers": 1, "warnings": 0},
            "issues": [{"level": "BLOCKER", "code": "empty_dataset",
                        "message": "No training data"}]})
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["metrics"]["training_readiness"]["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
