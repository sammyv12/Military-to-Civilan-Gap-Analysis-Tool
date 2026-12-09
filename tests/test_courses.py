"""Course filtering and curriculum evidence regressions."""

import sqlite3
import unittest
import json

from src.build_course_catalog import course
from src.military_courses import import_courses, search_courses
from pathlib import Path


class CourseTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("CREATE TABLE features (feature_id TEXT, category_id TEXT, label TEXT)")
        import_courses(self.db, Path("does-not-exist.json"))
        for i, branch in enumerate(["Army", "Navy", "Joint"]):
            self.db.execute("INSERT INTO military_courses VALUES (?,?,?,?,?,?)",
                            (str(i), branch, "School", "Advanced planning course", "", "https://example.mil"))
            self.db.execute("INSERT INTO military_course_details VALUES (?,?,?,?,?,?)",
                            (str(i), "", "", "", "Planning", "course"))

    def tearDown(self):
        self.db.close()

    def test_branch_filter_covers_phrase_and_separate_tokens(self):
        for query in ["", "planning", "planning advanced"]:
            result = search_courses(self.db, query, "Army", 0)
            self.assertEqual([r["branch"] for r in result["options"]], ["Army"])
        self.assertEqual(search_courses(self.db, "", "Coast Guard", 0)["options"], [])
        self.assertEqual(len(search_courses(self.db, "", "Joint", 0)["options"]), 1)

    def test_all_branches_and_scoped_pagination(self):
        for branch in [None, ""]:
            self.assertEqual(len(search_courses(self.db, "", branch, 0)["options"]), 3)
        self.assertEqual(search_courses(self.db, "", "Army", 1)["options"], [])

    def test_more_results_stays_within_branch(self):
        for i in range(30):
            self.db.execute("INSERT INTO military_courses VALUES (?,?,?,?,?,?)",
                            (f"army-{i}", "Army", "School", f"Course {i:02}", "", "https://example.mil"))
        first = search_courses(self.db, "", "Army", 0)
        second = search_courses(self.db, "", "Army", 25)
        self.assertTrue(first["has_more"])
        self.assertFalse(second["has_more"])
        rows = first["options"] + second["options"]
        self.assertEqual(len({r["course_id"] for r in rows}), 31)
        self.assertEqual({r["branch"] for r in rows}, {"Army"})

    def mapped(self, text):
        return course("Army", "School", "Title", "https://example.mil", "Page 1", "2026",
                      description=text)["skills"]

    def test_incidental_terms_do_not_assign_capabilities(self):
        text = ("Students draft documents on policy construction and surgical strike. "
                "The teaching team provides instruction under faculty supervision. "
                "Students receive briefings and supervised daily homework. "
                "The laboratory buys software for research.")
        skills = self.mapped(text)
        for key in ["2.C.3.c", "4.A.3.b.2", "2.C.3.d", "2.C.5.a", "2.B.1.e",
                    "4.A.4.b.1", "2.A.1.d", "4.A.3.b.1", "4.A.1.a.1"]:
            self.assertNotIn(key, skills)

    def test_explicit_training_outcomes_keep_supported_candidates(self):
        skills = self.mapped("Students pursue a research project, deliver oral presentations, "
                             "use computer software, and apply the Joint planning process. "
                             "Topics include orbital mechanics, French language, and technical drawings.")
        for key in ["4.A.1.a.1", "2.A.1.d", "4.A.3.b.1", "4.A.2.b.6", "2.C.4.b", "2.C.7.b", "2.C.3.c"]:
            self.assertIn(key, skills)

    def test_metadata_does_not_supply_skill_evidence(self):
        row = course("Army", "Medical School", "Computer programming", "https://example.mil",
                     "Page 1", "2026", aliases="physics engineering")
        self.assertEqual(row["skills"], {})

    def test_real_catalog_boundaries_and_bulleted_curriculum(self):
        path = Path(__file__).resolve().parents[1] / "sources/military/courses_public.json"
        rows = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))}
        self.assertEqual(rows["air-force-au-el200"]["skills"], {})
        self.assertNotIn("JWSS CONCENTRATION", rows["air-force-au-gs6900"]["description"])
        dive = rows["navy-second-class-dive-school"]
        self.assertIn("Underwater hydraulic tools", dive["description"])
        self.assertNotIn("Fleet Training", dive["description"])
        self.assertIn("2.C.3.e", dive["skills"])


if __name__ == "__main__":
    unittest.main()
