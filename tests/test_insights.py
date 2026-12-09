"""Career insights statistics and the bundled demo profiles."""

import json
import unittest

from src.build_catalog import DEFAULT_DATABASE, ROOT
from src.insights import insights, readiness


class ReadinessTests(unittest.TestCase):
    def test_degree_against_job_zone(self):
        self.assertEqual(readiness(2, "high_school"), "ready")
        self.assertEqual(readiness(3, "high_school"), "one_step")
        self.assertEqual(readiness(4, "high_school"), "more_preparation")
        self.assertEqual(readiness(4, "bachelors"), "ready")
        self.assertEqual(readiness(5, "bachelors"), "one_step")

    def test_certification_counts_as_vocational_training(self):
        self.assertEqual(readiness(3, "high_school", vocational=True), "ready")
        self.assertEqual(readiness(4, "none", vocational=True), "one_step")

    def test_missing_data(self):
        self.assertEqual(readiness(None, "bachelors"), "unknown")
        self.assertEqual(readiness(3, None), "unassessed")


def demo_payload(profile):
    state = json.loads(profile["state"])
    held = {}
    jobs = []
    for _, entry in state["roleSelections"]["entries"]:
        for fid, _ in entry["selections"]["entries"] + entry["credentials"]["entries"]:
            held[fid] = True
        jobs.append({"years": entry.get("years"), "responsibility": entry.get("scope") or None})
    for fid, _ in state["credentials"]["entries"]:
        held[fid] = True
    return {"selections": [{"feature_id": fid, "status": "self_reported"} for fid in held],
            "education": {"level": state["fields"]["degree"], "field": state["fields"]["degree-field"] or None},
            "work_experience": jobs}


def demo_payload_ids(profile):
    return [item["feature_id"] for item in demo_payload(profile)["selections"]]


class DemoProfileTests(unittest.TestCase):
    def test_demo_file_is_a_valid_backup_shape(self):
        store = json.loads((ROOT / "examples" / "demo_profiles.json").read_text(encoding="utf-8"))
        self.assertEqual(store["version"], 1)
        self.assertEqual(len({p["id"] for p in store["profiles"]}), len(store["profiles"]))
        for profile in store["profiles"]:
            state = json.loads(profile["state"])
            roles = dict(state["roleSelections"]["entries"])
            self.assertIn(state["role"]["key"], roles)
            self.assertTrue(all(entry["selections"]["entries"] for entry in roles.values()))
            self.assertEqual(state["mode"], "discover")

    def test_each_demo_has_a_variant_with_the_same_jobs(self):
        from src.build_demo_profiles import PROFILES, VARIANTS
        store = json.loads((ROOT / "examples" / "demo_profiles.json").read_text(encoding="utf-8"))
        profiles = {profile["demo"]: profile for profile in store["profiles"]}
        self.assertEqual({variant["base"] for variant in VARIANTS}, {spec["key"] for spec in PROFILES})

        def jobs(profile):
            return [(entry["code"]["code"], entry["grade"], entry["scope"])
                    for _, entry in json.loads(profile["state"])["roleSelections"]["entries"]]

        for variant in VARIANTS:
            original, copy = profiles[variant["base"]], profiles[variant["key"]]
            self.assertEqual(jobs(copy), jobs(original))
            self.assertNotEqual(set(demo_payload_ids(copy)), set(demo_payload_ids(original)))
            for _, entry in json.loads(copy["state"])["roleSelections"]["entries"]:
                held = {fid for fid, _ in entry["selections"]["entries"]}
                self.assertFalse(held & set(entry["dismissedSkills"]["entries"]), "removed skills stay removed")


@unittest.skipUnless(DEFAULT_DATABASE.is_file(), "catalog database not built")
class InsightsCatalogTests(unittest.TestCase):
    def test_demo_profiles_produce_insights(self):
        from src.catalog import connect
        from src.career_matching import CareerMatcher
        store = json.loads((ROOT / "examples" / "demo_profiles.json").read_text(encoding="utf-8"))
        with connect(DEFAULT_DATABASE) as db:
            for profile in store["profiles"]:
                result = insights(CareerMatcher(db, demo_payload(profile)))
                self.assertGreater(result["careers_scored"], 100)
                self.assertEqual(result["top_n"], 25)
                self.assertEqual(sum(f["count"] for f in result["career_fields"]), 25)
                self.assertEqual(sum(len(v) for v in result["readiness"].values()), 25)
                self.assertTrue(result["strengths"])
                held = {s["feature_id"] for s in result["strengths"]}
                self.assertFalse(held & {s["feature_id"] for s in result["skills_to_build"]})
                points = [s["coverage_points"] for s in result["skills_to_build"]]
                self.assertEqual(points, sorted(points, reverse=True))
                json.dumps(result, allow_nan=False)

    def test_variants_lead_to_a_different_best_career(self):
        from src.catalog import connect
        from src.career_matching import CareerMatcher
        from src.build_demo_profiles import VARIANTS
        store = json.loads((ROOT / "examples" / "demo_profiles.json").read_text(encoding="utf-8"))
        profiles = {profile["demo"]: profile for profile in store["profiles"]}
        with connect(DEFAULT_DATABASE) as db:
            def best(key):
                return CareerMatcher(db, demo_payload(profiles[key])).rank(1, 0)["results"][0]["soc_code"]
            tops = {variant["key"]: best(variant["key"]) for variant in VARIANTS}
            for variant in VARIANTS:
                self.assertNotEqual(tops[variant["key"]], best(variant["base"]), variant["name"])
            self.assertEqual(len(set(tops.values())), len(tops))

    def test_years_of_experience_keep_executive_roles_from_leading_marcus(self):
        """Marcus (4 years as a junior mechanic, 5 as a supply team lead) once matched Chief Executives first."""
        from src.catalog import connect
        from src.career_matching import CareerMatcher
        store = json.loads((ROOT / "examples" / "demo_profiles.json").read_text(encoding="utf-8"))
        marcus = next(p for p in store["profiles"] if p["demo"] == "mechanic-to-supply")
        payload = demo_payload(marcus)
        self.assertEqual([job["years"] for job in payload["work_experience"]], [4, 5])
        with connect(DEFAULT_DATABASE) as db:
            without = CareerMatcher(db, {**payload, "work_experience": []}).rank(1, 0)["results"][0]
            self.assertEqual(without["soc_code"], "11-1011.00")
            ranked = CareerMatcher(db, payload).rank(10, 0)["results"]
            self.assertNotIn("11-1011.00", [r["soc_code"] for r in ranked])
            ceo = CareerMatcher(db, payload).compare("11-1011.00", include_gaps=False)["experience"]
            self.assertEqual(ceo["typical_years"], 10)
            self.assertEqual(ceo["qualifying_years"], 4.5)
            self.assertEqual(ceo["status"], "below_typical")


if __name__ == "__main__":
    unittest.main()
