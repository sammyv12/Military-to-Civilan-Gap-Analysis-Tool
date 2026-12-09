"""Test evidence meaning and joins using both source data and in-memory cases."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from database import load_database
from gap_analysis import analyze_gaps
from matching import classify_evidence, compare_career


class MatchingTests(unittest.TestCase):
    def setUp(self):
        self.data = load_database()

    def test_recorded_evidence_counts_for_each_career(self):
        expected = {"C001": (3, 3, 2), "C002": (4, 2, 2), "C003": (4, 2, 1), "C004": (1, 4, 3)}
        for career_id, counts in expected.items():
            result = compare_career(self.data, "U001", career_id)
            gaps = analyze_gaps(self.data, result)
            self.assertEqual((len(gaps["supported"]), len(gaps["partial"]), len(gaps["unknown"])), counts)
            self.assertEqual(gaps["unsupported"], [])
            self.assertEqual(gaps["no_recorded_evidence"], [])
            self.assertEqual(len(gaps["evidence_needing_review"]), len(result["tasks"]))

    def test_no_evidence_is_unknown_not_unsupported(self):
        self.data["task_evidence_review"] = []
        result = compare_career(self.data, "U001", "C001")
        gaps = analyze_gaps(self.data, result)
        self.assertEqual(len(gaps["unknown"]), 8)
        self.assertEqual(len(gaps["no_recorded_evidence"]), 8)
        self.assertEqual(gaps["unsupported"], [])

    def test_explicit_unsupported_and_unrecognized_status(self):
        self.assertEqual(classify_evidence([{"evidence_status": "unsupported"}])[0], "unsupported")
        self.assertEqual(classify_evidence([{"evidence_status": "unexpected"}])[0], "unknown")
        self.assertEqual(classify_evidence([{}])[0], "unknown")

    def test_duplicate_reviews_are_unknown(self):
        evidence = [{"evidence_status": "confirmed"}, {"evidence_status": "unsupported"}]
        self.assertEqual(classify_evidence(evidence)[0], "unknown")

    def test_other_users_evidence_is_not_used(self):
        self.data["task_evidence_review"] = [
            {"local_task_id": "15-1241.00-S01", "user_id": "OTHER", "evidence_status": "confirmed"}
        ]
        result = compare_career(self.data, "U001", "C001")
        for item in result["tasks"]:
            self.assertEqual(item["status"], "unknown")
            self.assertEqual(item["evidence"], [])

    def test_evidence_stays_with_its_exact_task_and_career(self):
        for career_id in ("C001", "C002", "C003", "C004"):
            result = compare_career(self.data, "U001", career_id)
            for item in result["tasks"]:
                self.assertEqual(item["task"]["career_id"], career_id)
                for evidence in item["evidence"]:
                    self.assertEqual(evidence["local_task_id"], item["task"]["local_task_id"])
                    self.assertEqual(evidence["user_id"], "U001")

    def test_importance_stays_unchanged_and_score_uses_evidence_weights(self):
        originals = {}
        for task in self.data["onet_tasks_sample"]:
            originals[task["local_task_id"]] = dict(task)
        result = compare_career(self.data, "U001", "C001")
        for item in result["tasks"]:
            self.assertEqual(item["task"], originals[item["task"]["local_task_id"]])
        self.assertEqual(result["tasks"][0]["task"]["onet_importance_0_to_100"], "86")
        self.assertAlmostEqual(result["score"]["value"], 100 * 330 / 447)
        self.assertAlmostEqual(result["score"]["coverage"], 100 * 447 / 602)

    def test_missing_profile_career_and_tasks_are_safe(self):
        for user_id, career_id in (("missing", "C001"), ("U001", "missing")):
            result = compare_career(self.data, user_id, career_id)
            self.assertEqual(result["tasks"], [])
            self.assertTrue(result["notices"])
            self.assertIsNotNone(analyze_gaps(self.data, result))
        self.data["indexes"]["onet_tasks_sample"] = {}
        result = compare_career(self.data, "U001", "C001")
        self.assertTrue(result["notices"])

    def test_profile_checks_do_not_invent_career_requirements(self):
        result = compare_career(self.data, "U001", "C001")
        gaps = analyze_gaps(self.data, result)
        checks = " ".join(gaps["profile_verification"])
        self.assertIn("NET001", checks)
        self.assertIn("CompTIA Security+", checks)
        self.assertIn("Platoon sergeant", checks)
        self.assertIn("No career requirement records", gaps["requirements_note"])


if __name__ == "__main__":
    unittest.main()
