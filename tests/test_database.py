"""Run from the project root: python -m unittest discover -s tests -v."""

import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.data = database.load_database()

    def test_four_occupations_load(self):
        codes = set()
        for career in database.get_careers(self.data):
            codes.add(career["onet_soc_code"])
        self.assertEqual(codes, {"15-1241.00", "15-1241.01", "15-1244.00", "11-3021.00"})
        self.assertEqual(len(database.get_careers(self.data)), 4)

    def test_all_user_skills_link_to_standardized_ids(self):
        linked_skills = database.get_user_skills(self.data, "U001")
        self.assertEqual(len(linked_skills), 27)
        self.assertEqual(len(linked_skills), len(self.data["user_skills"]))
        for linked in linked_skills:
            self.assertEqual(linked["skill"]["skill_id"], linked["user_skill"]["skill_id"])
        self.assertEqual(len(self.data["indexes"]["skills"]), len(self.data["skills"]))

    def test_every_alias_resolves_to_its_declared_skill(self):
        for alias in self.data["skill_aliases"]:
            skill = database.resolve_skill_alias(self.data, alias["alias"])
            self.assertIsNotNone(skill)
            self.assertEqual(skill["skill_id"], alias["skill_id"])
        self.assertEqual(database.resolve_skill_alias(self.data, "  acls  ")["skill_id"], "NET007")
        self.assertIsNone(database.resolve_skill_alias(self.data, "unlisted alias"))

    def test_tasks_and_evidence_have_valid_parents(self):
        for task in self.data["onet_tasks_sample"]:
            career = self.data["indexes"]["careers"][task["career_id"]]
            self.assertTrue(database.task_matches_career(task, career))
        for evidence in self.data["task_evidence_review"]:
            self.assertIn(evidence["local_task_id"], self.data["indexes"]["onet_tasks_sample"])
            self.assertIn(evidence["user_id"], self.data["indexes"]["profiles"])
        self.assertEqual(self.data["warnings"], ["career_requirements.csv: no data records."])

    def test_occupations_keep_separate_tasks(self):
        all_task_ids = set()
        expected_counts = {"C001": 8, "C002": 8, "C003": 7, "C004": 8}
        for career_id, count in expected_counts.items():
            tasks = database.get_career_tasks(self.data, career_id)
            self.assertEqual(len(tasks), count)
            for task in tasks:
                self.assertEqual(task["career_id"], career_id)
                self.assertNotIn(task["local_task_id"], all_task_ids)
                all_task_ids.add(task["local_task_id"])
        self.assertEqual(len(all_task_ids), 31)

    def test_missing_files_and_unknown_ids_are_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            data = database.load_database(directory)
            self.assertTrue(data["warnings"])
            self.assertEqual(database.get_careers(data), [])
            self.assertIsNone(database.get_user_bundle(data, "missing")["profile"])
            self.assertEqual(database.get_user_skills(data, "missing"), [])
            self.assertEqual(database.get_career_tasks(data, "missing"), [])
            self.assertEqual(database.get_task_evidence(data, "missing", "missing"), [])

    def test_empty_files_missing_columns_and_bad_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            path.write_text("", encoding="utf-8")
            warnings = []
            self.assertEqual(database.read_csv_file(path, ["user_id"], warnings), [])
            self.assertTrue(warnings)
            path.write_text("name\nSample\n", encoding="utf-8")
            rows = database.read_csv_file(path, ["user_id"], warnings)
            self.assertEqual(rows[0]["user_id"], "")
            path.write_text("user_id,name\nU001\nU002,Name,extra\n", encoding="utf-8")
            rows = database.read_csv_file(path, ["user_id", "name"], warnings)
            self.assertEqual(rows, [{"user_id": "U001", "name": ""}])

    def test_invalid_ids_are_reported_and_not_joined(self):
        with tempfile.TemporaryDirectory() as directory:
            for table, columns in database.TABLE_COLUMNS.items():
                with (Path(directory) / f"{table}.csv").open("w", newline="", encoding="utf-8") as file:
                    writer = csv.DictWriter(file, fieldnames=columns.split(","))
                    writer.writeheader()
                    if table == "user_skills":
                        writer.writerow({"user_id": "missing-user", "skill_id": "missing-skill"})
            data = database.load_database(directory)
            self.assertTrue(any("has no unique" in message for message in data["warnings"]))
            self.assertEqual(database.get_user_skills(data, "missing-user"), [])

    def test_duplicate_primary_ids_are_not_silently_overwritten(self):
        warnings = []
        records = [{"skill_id": "S1"}, {"skill_id": "S1"}, {"skill_id": ""}]
        self.assertEqual(database.create_index(records, "skill_id", "skills", warnings), {})
        self.assertEqual(len(warnings), 2)

    def test_mismatched_soc_code_is_excluded(self):
        task = self.data["onet_tasks_sample"][0]
        task["onet_soc_code"] = "15-1241.01"
        database.check_task_occupations(self.data)
        self.assertEqual(len(database.get_career_tasks(self.data, "C001")), 7)
        self.assertEqual(database.get_task_evidence(self.data, "U001", task["local_task_id"]), [])
        self.assertTrue(any("mismatched occupation" in text for text in self.data["warnings"]))


if __name__ == "__main__":
    unittest.main()
