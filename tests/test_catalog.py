"""Meaningful checks for the replacement SQLite import and lookup contract."""

import contextlib
import io
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import build_catalog as builder
from src import catalog
from src.xlsx_reader import column_index, iter_rows, open_workbook


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript((ROOT / "src/catalog_schema.sql").read_text())
        self.db.execute("INSERT INTO source_files VALUES (1,'fixture.xlsx','test',0,NULL)")
        self.db.execute("INSERT INTO source_sheets VALUES (1,1,'fixture','source_001','{}',0,0)")
        self.db.executemany("INSERT INTO categories VALUES (?,?,?)", [
            ("skills", "Skills", "Skills"), ("certifications", "Certifications", "Credentials")])
        self.db.executemany("INSERT INTO occupations VALUES (?,?,NULL,1,2)", [
            ("15-0001.00", "Network operator"), ("15-0002.00", "Network planner"), ("15-0003.00", "Other job")])
        self.db.executemany("INSERT INTO features VALUES (?,'skills',?,?,NULL,NULL,1,2)", [
            ("operate", "Network operation", "network operation"),
            ("plan", "Network planning", "network planning"),
            ("suppressed", "Suppressed skill", "suppressed skill"),
            ("irrelevant", "Irrelevant skill", "irrelevant skill"),
            ("percent", "100% uptime", "100% uptime"),
            ("zero", "Zero response", "zero response"),
            ("positive", "Positive response", "positive response")])
        self.db.execute("INSERT INTO scales VALUES ('IM','Importance',1,5)")
        for rownum, soc, feature, value, suppress, irrelevant in [
            (2,"15-0001.00","operate",4,"N","N"),
            (3,"15-0002.00","operate",3,"N","N"),
            (4,"15-0002.00","plan",5,"N","N"),
            (5,"15-0003.00","suppressed",5,"Y","N"),
            (6,"15-0003.00","irrelevant",5,"N","Y")]:
            self.db.execute("INSERT INTO occupation_ratings(soc_code,feature_id,scale_id,value,recommend_suppress,not_relevant,sheet_id,row_number) VALUES (?,?,'IM',?,?,?,1,?)",
                            (soc, feature, value, suppress, irrelevant, rownum))

    def tearDown(self):
        self.db.close()

    def test_paged_dropdown_and_literal_search(self):
        first = catalog.search_options(self.db, "skills", "network", 1)
        second = catalog.search_options(self.db, "skills", "network", 1, 1)
        self.assertEqual(first["total"], 2)
        self.assertTrue(first["has_more"])
        self.assertNotEqual(first["options"][0]["id"], second["options"][0]["id"])
        self.assertEqual(catalog.search_options(self.db,"skills","%")["total"], 1)
        self.assertEqual(catalog.search_options(self.db,"skills","' OR 1=1 --")["total"], 0)
        with self.assertRaises(ValueError):
            catalog.search_options(self.db, "missing")
        with self.assertRaises(ValueError):
            catalog.search_options(self.db, "skills", limit=1000000)

    def test_candidate_union_intersection_and_deduplication(self):
        any_match = catalog.candidate_occupations(self.db, ["operate", "plan", "plan"])
        self.assertEqual([r["matched_selections"] for r in any_match], [2, 1])
        all_match = catalog.candidate_occupations(self.db, ["operate", "plan"], require_all=True)
        self.assertEqual([r["title"] for r in all_match], ["Network planner"])
        self.assertEqual(catalog.candidate_occupations(self.db, []), [])
        with self.assertRaises(ValueError):
            catalog.candidate_occupations(self.db, ["not-a-feature"])

    def test_suppressed_irrelevant_and_zero_distributions_excluded(self):
        self.assertEqual(catalog.candidate_occupations(self.db,["suppressed","irrelevant"]), [])
        self.db.executemany("INSERT INTO occupation_features VALUES ('15-0003.00',?,'response_distribution',?,1,?)", [
            ("zero",'{"value":0}',20), ("positive",'{"value":30}',21)])
        self.assertEqual(catalog.candidate_occupations(self.db,["zero"]), [])
        self.assertEqual(len(catalog.candidate_occupations(self.db,["positive"])), 1)
        # Detail still exposes excluded source ratings for inspection.
        self.assertEqual(len(catalog.occupation_details(self.db,"15-0003.00")["ratings"]), 2)

    def test_military_rank_and_actual_duty_both_required(self):
        self.db.execute("INSERT INTO military_occupations VALUES (1,'Test Branch','TEST','Fixture occupation','test fixture only')")
        self.db.executemany("INSERT INTO military_profiles VALUES (?,1,?,?,?,?,?,?)", [
            (1,"baseline","Baseline",None,None,None,"fixture"),
            (2,"duty","Planner","E",6,9,"fixture"),
            (3,"duty","Operator",None,None,None,"fixture"),
            (4,"rank","Leadership","E",6,9,"fixture")])
        self.db.executemany("INSERT INTO military_feature_defaults VALUES (?,?,NULL,NULL,?,'fixture','fixture')", [
            (1,"operate","reviewed"), (2,"plan","reviewed"),
            (3,"percent","candidate"), (4,"irrelevant","reviewed")])
        baseline = catalog.military_suggestions(self.db,"Test Branch","TEST")
        self.assertEqual({r["feature_id"] for r in baseline}, {"operate"})
        operator = catalog.military_suggestions(self.db,"Test Branch","TEST","E",6,"Operator")
        self.assertNotIn("plan", {r["feature_id"] for r in operator})
        planner = catalog.military_suggestions(self.db,"Test Branch","TEST","E",6,"Planner")
        self.assertEqual({r["feature_id"] for r in planner}, {"operate","plan","irrelevant"})
        junior = catalog.military_suggestions(self.db,"Test Branch","TEST","E",3,"Planner")
        self.assertNotIn("plan", {r["feature_id"] for r in junior})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM user_features").fetchone()[0], 0)

    def test_foreign_keys_reject_dangling_selections(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO user_features(user_id,feature_id,evidence_status) VALUES ('u','missing','verified')")

    def test_numeric_validation_and_categories(self):
        self.assertEqual(builder.number("0"), 0)
        self.assertIsNone(builder.number(None))
        for value in ("NaN", "Infinity", "not a number"):
            with self.assertRaises(ValueError):
                builder.number(value)
        with self.assertRaises(ValueError):
            builder.integer("1.5")
        self.assertEqual(builder.element_category("4.A.1.a.1"), "work_activities")
        self.assertEqual(builder.element_category("4.A.1.a.1.a"), "intermediate_activities")
        self.assertEqual(builder.element_category("4.A.1.a.1.a.1"), "detailed_activities")

    def test_discovery_excludes_data_recursively_and_failed_build_is_atomic(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            (root/"data").mkdir()
            (root/"nested/data").mkdir(parents=True)
            for name in ("bad.XLSX", "data/old.xlsx", "nested/data/old.xlsx", "~$lock.xlsx"):
                (root/name).write_bytes(b"invalid workbook")
            self.assertEqual([p.name for p in builder.discover(root)], ["bad.XLSX"])
            output = root/"test.sqlite3"
            output.write_bytes(b"prior catalog")
            with self.assertRaises(Exception), contextlib.redirect_stdout(io.StringIO()):
                builder.build_catalog(root, output)
            self.assertEqual(output.read_bytes(), b"prior catalog")
            self.assertFalse(output.with_name("test.sqlite3.building").exists())

    def test_real_source_reader_preserves_sparse_positions_and_codes(self):
        if not (ROOT/"Abilities.xlsx").exists():
            self.skipTest("Source workbooks not present")
        with open_workbook(ROOT/"Abilities.xlsx") as (archive, strings, sheets):
            rows = iter_rows(archive, strings, sheets[0][1])
            next(rows)
            row_number, values = next(rows)
            self.assertEqual(row_number, 2)
            self.assertEqual(values[0], "11-1011.00")
            self.assertIsNone(values[12])
            self.assertEqual(values[13], "08/2023")
            rows.close()
        self.assertEqual(column_index("AA12"), 26)

    def test_readonly_context_releases_file_for_atomic_rebuild(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path=Path(directory)/'lookup.sqlite3'
            replacement=Path(directory)/'replacement.sqlite3'
            db=sqlite3.connect(path)
            db.execute('CREATE TABLE example(value TEXT)')
            db.close()
            with catalog.connect(path) as connection:
                self.assertEqual(connection.execute('SELECT COUNT(*) FROM example').fetchone()[0],0)
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute('SELECT 1')
            replacement.write_bytes(path.read_bytes())
            os.replace(replacement,path)


class ImportNormalizationTests(unittest.TestCase):
    def test_scales_response_categories_and_multitype_credentials(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.executescript((ROOT/"src/catalog_schema.sql").read_text())
        fixtures = [
            ("Occupation Data", "o_net_soc_code,title,description", [("15-0001.00","Example job","Example description")]),
            ("Content Model Reference", "element_id,element_name,description", [
                ("2.A.1.a","Reading Comprehension","Read work documents"),
                ("2.D.1","Required Level of Education","Education")]),
            ("Scales Reference", "scale_id,scale_name,minimum,maximum", [("IM","Importance","1","5"),("RL","Education categories","0","100")]),
            ("Essential Skills", "o_net_soc_code,element_id,element_name,scale_id,data_value,recommend_suppress,not_relevant", [
                ("15-0001.00","2.A.1.a","Reading Comprehension","IM","4.25","N","N")]),
            ("Education Categories", "element_id,element_name,scale_id,category,category_description", [
                ("2.D.1","Required Level of Education","RL","1","High school")]),
            ("Education", "o_net_soc_code,element_id,element_name,scale_id,category,data_value", [
                ("15-0001.00","2.D.1","Required Level of Education","RL","1","75")]),
            ("Essential Skills to Work Activities", "essential_skills_element_id,essential_skills_element_name,work_activities_element_id,work_activities_element_name", [
                ("2.A.1.a","Reading Comprehension","4.A.1.a.1","Getting Information")]),
            ("Credentials", "cert_id,cert_name,cert_description,acronym,org_id,org_name,url,type,typeorder", [
                ("001","Example credential","Description","EC","002","Example issuer","https://example.test","Core","A"),
                ("001","Example credential","Description","EC","002","Example issuer","https://example.test","Advanced","B")]),
        ]
        sheets = []
        for sid, (stem, columns, rows) in enumerate(fixtures, 1):
            table = f"source_{sid:03d}"
            db.execute("INSERT INTO source_files VALUES (?,?,?,0,NULL)", (sid,stem+".xlsx",str(sid)))
            db.execute("INSERT INTO source_sheets VALUES (?,?,?,?,'{}',?,0)", (sid,sid,stem,table,len(rows)))
            db.execute(f"CREATE TABLE {table} (_row_number INTEGER PRIMARY KEY," + ",".join(c+" TEXT" for c in columns.split(","))+")")
            db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' for _ in range(len(columns.split(','))+1))})",
                           [(n,*row) for n,row in enumerate(rows, 2)])
            sheets.append({"id":sid,"table":table,"stem":stem,"columns":set(columns.split(","))})
        builder.normalize(db, sheets)
        self.assertEqual(builder.validate(db)["integrity"], "ok")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM certifications").fetchone()[0], 1)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM certification_types").fetchone()[0], 2)
        self.assertEqual(db.execute("SELECT organization_id FROM certifications").fetchone()[0], "002")
        self.assertEqual(db.execute("SELECT value FROM occupation_ratings WHERE scale_id='IM'").fetchone()[0], 4.25)
        response = catalog.search_options(db, "education", "high school")["options"][0]
        self.assertEqual(response["id"], "response:2.D.1:RL:1")
        self.assertEqual(len(catalog.candidate_occupations(db,[response["id"]])), 1)
        relationship = db.execute("SELECT from_feature_id,to_feature_id FROM feature_relationships").fetchone()
        self.assertEqual(tuple(relationship), ("element:2.A.1.a","element:4.A.1.a.1"))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM military_feature_defaults").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
