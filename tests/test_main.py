"""Exercise terminal navigation without needing someone to type each answer."""

import contextlib
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import main
from database import load_database
from matching import compare_career


class TerminalTests(unittest.TestCase):
    def test_every_main_menu_option_and_return_to_menu(self):
        answers = ["1", "2", "3", "4", "1", "5", "4", "6"]
        output = io.StringIO()
        with patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(output):
            main.main()
        text = output.getvalue()
        self.assertEqual(text.count("MAIN MENU"), 6)
        self.assertIn("MILITARY PROFILE", text)
        self.assertIn("SSG (E-6)", text)
        self.assertIn("CompTIA Security+", text)
        self.assertIn("NET001: Router configuration", text)
        self.assertIn("STANDARDIZED SKILLS", text)
        self.assertIn("ALL CIVILIAN CAREERS - EXPERIMENTAL COMPARISON", text)
        self.assertIn("TASK EVIDENCE:", text)
        self.assertIn("GAP ANALYSIS\n", text)
        self.assertIn("11-3021.00-S01", text)
        self.assertIn("Preliminary Task Alignment (experimental): 73.83/100", text)
        self.assertIn("Evidence Coverage (experimental): 74.25%", text)
        self.assertIn("Sampled O*NET Tasks: 8", text)
        self.assertIn("Explicitly Unsupported Tasks: 0", text)
        self.assertIn("Goodbye.", text)

    def test_all_four_individual_careers_can_be_selected(self):
        output = io.StringIO()
        answers = ["4", "1", "4", "2", "4", "3", "4", "4", "6"]
        with patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(output):
            main.main()
        text = output.getvalue()
        for code in ("15-1241.00", "15-1241.01", "15-1244.00", "11-3021.00"):
            self.assertIn(f"{code}-S01", text)
        self.assertEqual(text.count("Preliminary Task Alignment (experimental):"), 4)
        self.assertIn("O*NET importance (0-100, original CSV value): 86", text)

    def test_invalid_selections_and_cancel_return_safely(self):
        output = io.StringIO()
        answers = ["abc", "7", "", "4", "bad", "5", "-1", "0.5", "0", "5", "0", "6"]
        with patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(output):
            main.main()
        text = output.getvalue()
        self.assertEqual(text.count("Please enter a number from 1 to 6."), 3)
        self.assertEqual(text.count("Please enter a listed career number or 0."), 4)
        self.assertIn("Goodbye.", text)
        self.assertNotIn("TASK EVIDENCE:", text)

    def test_profile_does_not_print_skills(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.view_military_profile(load_database(), "U001")
        text = output.getvalue()
        for expected in ("25S", "SSG (E-6)", "Active duty", "Reserve", "Platoon sergeant", "CompTIA Security+", "75th Ranger Regiment"):
            self.assertIn(expected, text)
        self.assertNotIn("NET001", text)
        self.assertNotIn("STANDARDIZED SKILLS", text)

    def test_skills_are_grouped_and_missing_values_are_visible(self):
        data = load_database()
        data["user_skills"][0]["proficiency_0_to_5"] = "0"
        data["user_skills"][0]["years_experience"] = "2"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.view_standardized_skills(data, "U001")
        text = output.getvalue()
        self.assertEqual(text.count("Category: Networking\n"), 1)
        for skill in data["skills"]:
            self.assertIn(f"{skill['skill_id']}: {skill['skill_name']}", text)
        self.assertIn("Proficiency (0-5): 0", text)
        self.assertIn("Skill-specific years: 2", text)
        self.assertIn("Skill-specific years: Not recorded", text)
        self.assertIn("Evidence source: Self-reported military duties", text)

    def test_comparison_matches_individual_scores_and_is_sorted(self):
        data = load_database()
        comparisons = main.get_all_career_comparisons(data, "U001")
        expected_order = ["C002", "C003", "C001", "C004"]
        actual_order = []
        for comparison in comparisons:
            career_id = comparison["career"]["career_id"]
            actual_order.append(career_id)
            individual = compare_career(data, "U001", career_id)
            self.assertEqual(comparison["score"], individual["score"])
            self.assertEqual(comparison["tasks"], individual["tasks"])
            for item in comparison["tasks"]:
                self.assertEqual(item["task"]["career_id"], career_id)
                self.assertEqual(item["task"]["onet_soc_code"], comparison["career"]["onet_soc_code"])
        self.assertEqual(actual_order, expected_order)
        self.assertEqual([item["assessed_task_count"] for item in comparisons], [6, 6, 6, 5])
        self.assertEqual([len(item["tasks"]) for item in comparisons], [8, 7, 8, 8])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.compare_all_careers(data, "U001")
        text = output.getvalue()
        previous_position = -1
        for comparison in comparisons:
            position = text.index(comparison["career"]["onet_soc_code"])
            self.assertGreater(position, previous_position)
            previous_position = position
            self.assertIn(comparison["score"]["display"], text)
            self.assertIn(comparison["score"]["coverage_display"], text)
        self.assertIn("do not represent actual hiring eligibility", text)

    def test_missing_scores_display_na_after_real_zero(self):
        data = load_database()
        for evidence in data["task_evidence_review"]:
            evidence["evidence_status"] = "unknown"
            if evidence["local_task_id"].startswith("11-3021.00"):
                evidence["evidence_status"] = "unsupported"
        comparisons = main.get_all_career_comparisons(data, "U001")
        self.assertEqual(comparisons[0]["career"]["career_id"], "C004")
        self.assertEqual(comparisons[0]["score"]["value"], 0)
        for comparison in comparisons[1:]:
            self.assertIsNone(comparison["score"]["value"])
            self.assertEqual(comparison["assessed_task_count"], 0)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.compare_all_careers(data, "U001")
        rows = []
        for line in output.getvalue().splitlines():
            if " | " in line:
                rows.append(line)
        self.assertIn("0.00/100", rows[1])
        for line in rows[2:]:
            self.assertIn("N/A", line)
            self.assertIn("0.00%", line)

    def test_no_tasks_shows_na_for_both_metrics(self):
        data = load_database()
        data["indexes"]["onet_tasks_sample"] = {}
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.compare_all_careers(data, "U001")
        career_rows = []
        for line in output.getvalue().splitlines():
            if " | " in line and "O*NET code" not in line:
                career_rows.append(line)
        self.assertEqual(len(career_rows), 4)
        for row in career_rows:
            self.assertEqual(row.count("N/A"), 2)

    def test_empty_careers_do_not_block_other_menu_options(self):
        data = load_database()
        data["indexes"]["careers"] = {}
        output = io.StringIO()
        with patch("builtins.input", side_effect=["3", "4", "5", "1", "6"]), contextlib.redirect_stdout(output):
            main.main_menu(data, "U001")
        self.assertEqual(output.getvalue().count("No careers available."), 3)
        self.assertIn("MILITARY PROFILE", output.getvalue())

    def test_gap_menu_keeps_unknown_separate_from_unsupported(self):
        output = io.StringIO()
        with patch("builtins.input", return_value="1"), contextlib.redirect_stdout(output):
            main.view_career_gap_analysis(load_database(), "U001")
        text = output.getvalue()
        self.assertIn("Supported (recorded evidence): 3", text)
        self.assertIn("Partially supported: 3", text)
        self.assertIn("Not yet verified: 2", text)
        self.assertIn("Unsupported (explicitly recorded): 0", text)
        self.assertIn("Missing evidence does not establish that a skill is lacking.", text)

    def test_unknown_evidence_and_bad_importance_are_explained(self):
        data = load_database()
        data["task_evidence_review"] = []
        data["onet_tasks_sample"][0]["onet_importance_0_to_100"] = "bad"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.display_comparison(data, "U001", "C001")
        text = output.getvalue()
        self.assertIn("Preliminary Task Alignment (experimental): Insufficient evidence", text)
        self.assertIn("Evidence Coverage (experimental): 0.00%", text)
        self.assertIn("15-1241.00-S01: missing or invalid importance", text)
        self.assertIn("Unknown or Unverified Tasks: 8", text)
        self.assertIn("Explicitly Unsupported Tasks: 0", text)
        self.assertIn("Tasks with valid importance used in metrics: 7", text)

    def test_missing_profile_exits_with_an_explanation(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.main(user_id="missing")
        self.assertIn("Profile 'missing' not found", output.getvalue())

    def test_end_of_input_and_interrupt_exit_cleanly(self):
        for error in (EOFError, KeyboardInterrupt):
            output = io.StringIO()
            with patch("builtins.input", side_effect=error), contextlib.redirect_stdout(output):
                main.main()
            self.assertIn("Goodbye.", output.getvalue())


if __name__ == "__main__":
    unittest.main()
