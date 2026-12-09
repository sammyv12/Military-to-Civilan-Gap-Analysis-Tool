"""Small synthetic task samples with manually calculated expected scores."""

import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from database import create_index, load_database
from matching import compare_career, preliminary_alignment_score


CAREER = {"career_id": "TEST", "onet_soc_code": "TEST-SOC"}


def make_item(task_id, importance, status):
    return {
        "task": {
            "local_task_id": task_id,
            "career_id": "TEST",
            "onet_soc_code": "TEST-SOC",
            "onet_importance_0_to_100": importance,
            "scale": "IM",
        },
        "status": status,
    }


class ScoringTests(unittest.TestCase):
    def test_uniform_known_statuses(self):
        for status, expected in (("supported", 100), ("partial", 50), ("unsupported", 0)):
            with self.subTest(status=status):
                items = [make_item("A", "80", status), make_item("B", "20", status)]
                score = preliminary_alignment_score(items, CAREER)
                self.assertEqual(score["value"], expected)
                self.assertEqual(score["coverage"], 100)
                self.assertEqual(score["issues"], [])

    def test_all_unknown_is_insufficient_with_zero_coverage(self):
        items = [make_item("A", "80", "unknown"), make_item("B", "20", "unknown")]
        score = preliminary_alignment_score(items, CAREER)
        self.assertIsNone(score["value"])
        self.assertEqual(score["display"], "Insufficient evidence")
        self.assertEqual(score["coverage"], 0)

    def test_mixed_weighted_average_and_coverage(self):
        items = [
            make_item("A", "80", "supported"),
            make_item("B", "40", "partial"),
            make_item("C", "30", "unsupported"),
            make_item("D", "50", "unknown"),
        ]
        original = copy.deepcopy(items)
        score = preliminary_alignment_score(items, CAREER)
        # Alignment: 100 * (80 + 40*0.5 + 30*0) / 150 = 66 2/3.
        # Coverage: 100 * 150 / 200 = 75.
        self.assertAlmostEqual(score["value"], 100 * 100 / 150)
        self.assertEqual(score["coverage"], 75)
        self.assertEqual(score["display"], "66.67/100")
        self.assertEqual(items, original)
        without_unknown = preliminary_alignment_score(items[:3], CAREER)
        self.assertEqual(score["value"], without_unknown["value"])
        self.assertEqual(without_unknown["coverage"], 100)

    def test_invalid_ratings_are_reported_not_zero_filled(self):
        for bad_value in (None, "", " ", "bad", "NaN", "inf", "-inf", "-1", "101", True):
            with self.subTest(value=bad_value):
                items = [make_item("A", "60", "partial"), make_item("BAD", bad_value, "supported")]
                score = preliminary_alignment_score(items, CAREER)
                self.assertEqual(score["value"], 50)
                self.assertEqual(score["coverage"], 100)
                self.assertEqual(score["total_importance"], 60)
                self.assertEqual(score["valid_task_count"], 1)
                self.assertEqual(len(score["issues"]), 1)
                self.assertIn("BAD", score["issues"][0])

    def test_missing_importance_column_and_wrong_scale(self):
        for field in ("onet_importance_0_to_100", "scale"):
            item = make_item("A", "80", "supported")
            del item["task"][field]
            score = preliminary_alignment_score([item], CAREER)
            self.assertTrue(score["issues"])
            self.assertIsNone(score["value"])
            self.assertIsNone(score["coverage"])

    def test_zero_weights_and_empty_data_do_not_divide_by_zero(self):
        for items in ([], [make_item("A", "0", "supported")]):
            score = preliminary_alignment_score(items, CAREER)
            self.assertEqual(score["display"], "Insufficient evidence")
            self.assertIsNone(score["coverage"])
            self.assertEqual(score["coverage_display"], "Not available")
        items = [make_item("A", "0", "supported"), make_item("B", "100", "unknown")]
        score = preliminary_alignment_score(items, CAREER)
        self.assertIsNone(score["value"])
        self.assertEqual(score["coverage"], 0)
        self.assertEqual(score["valid_task_count"], 2)
        self.assertEqual(score["issues"], [])

    def test_different_occupations_are_excluded(self):
        for field in ("career_id", "onet_soc_code"):
            other = make_item("OTHER", "100", "supported")
            other["task"][field] = "OTHER"
            score = preliminary_alignment_score([make_item("A", "40", "partial"), other], CAREER)
            self.assertEqual(score["value"], 50)
            self.assertEqual(score["total_importance"], 40)
            self.assertTrue(score["issues"])

    def test_duplicates_are_excluded_regardless_of_order(self):
        items = [make_item("A", "80", "supported"), make_item("A", "80", "supported"),
                 make_item("B", "20", "partial")]
        for sample in (items, list(reversed(items))):
            score = preliminary_alignment_score(sample, CAREER)
            self.assertEqual(score["value"], 50)
            self.assertEqual(score["total_importance"], 20)
            self.assertEqual(score["valid_task_count"], 1)
            self.assertIn("duplicate task ID", score["issues"][0])
        items[1]["status"] = "unsupported"
        self.assertEqual(preliminary_alignment_score(items, CAREER)["value"], 50)

    def test_missing_task_id_and_unrecognized_status(self):
        item = make_item("", "100", "supported")
        score = preliminary_alignment_score([item], CAREER)
        self.assertTrue(score["issues"])
        score = preliminary_alignment_score([make_item("A", "100", "unverified")], CAREER)
        self.assertIsNone(score["value"])
        self.assertEqual(score["coverage"], 0)

    def test_duplicate_source_records_are_excluded_before_comparison(self):
        data = load_database()
        duplicate = dict(data["onet_tasks_sample"][2])  # Supported C001 task, weight 80.
        data["onet_tasks_sample"].append(duplicate)
        data["indexes"]["onet_tasks_sample"] = create_index(
            data["onet_tasks_sample"], "local_task_id", "onet_tasks_sample", data["warnings"]
        )
        score = compare_career(data, "U001", "C001")["score"]
        self.assertEqual(score["valid_task_count"], 7)
        self.assertEqual(score["total_importance"], 522)
        self.assertAlmostEqual(score["value"], 100 * 250 / 367)
        self.assertTrue(any("duplicate local_task_id" in notice for notice in data["warnings"]))


if __name__ == "__main__":
    unittest.main()
