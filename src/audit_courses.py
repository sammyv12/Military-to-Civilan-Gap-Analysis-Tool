"""Audit every course and skill link against the source import and catalog.

Writes a review queue, including explicit pending curriculum gaps. Passing
integrity checks does not establish that a public curriculum is exhaustive.
"""

import csv
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def audit():
    source_paths = [ROOT / "sources/military" / name for name in
                    ("courses.json", "courses_public.json")]
    originals = json.loads(source_paths[0].read_text(encoding="utf-8"))
    rows = originals + json.loads(source_paths[1].read_text(encoding="utf-8"))
    original_ids = {r["id"] for r in originals}
    errors, review = [], []
    branches = {}
    with sqlite3.connect(ROOT / "storage/matching.sqlite3") as db:
        db.row_factory = sqlite3.Row
        features = {r["feature_id"]: r["label"] for r in db.execute("SELECT feature_id,label FROM features")}
        saved = {r["course_id"]: dict(r) for r in db.execute(
            "SELECT * FROM military_courses JOIN military_course_details USING(course_id)")}
        links = {}
        for r in db.execute("SELECT * FROM military_course_skills"):
            links.setdefault(r["course_id"], {})[r["feature_id"]] = r["outcome"]
        if len({r["id"] for r in rows}) != len(rows):
            errors.append("Duplicate source course IDs")
        if set(saved) != {r["id"] for r in rows}:
            errors.append("Database and source course IDs differ")
        for row in rows:
            course_id = row["id"]
            expected = {"element:" + k: v for k, v in row["skills"].items()}
            actual = links.get(course_id, {})
            record = saved.get(course_id, {})
            if actual != expected:
                errors.append(f"{course_id}: skill evidence differs from import")
            for source_key, db_key, default in [
                ("title", "title", ""), ("branch", "branch", ""), ("school", "school", ""),
                ("source", "source_url", ""), ("description", "description", ""),
                ("record_type", "record_type", "course"), ("locator", "source_locator", "")]:
                if row.get(source_key, default) != record.get(db_key):
                    errors.append(f"{course_id}: {db_key} differs from import")
            for feature, evidence in actual.items():
                if feature not in features or not evidence.strip():
                    errors.append(f"{course_id}: missing feature or evidence: {feature}")
            if not row.get("source", "").startswith("https://"):
                errors.append(f"{course_id}: missing public source")
            if expected and not row.get("description") and course_id not in original_ids:
                errors.append(f"{course_id}: generated mapping without curriculum")
            if row.get("record_type") == "identifier_only" and expected:
                errors.append(f"{course_id}: identifier-only entry has inferred skills")
            status = ("mapped_reviewed_outcomes" if expected and course_id in original_ids else
                      "mapped_curriculum" if expected else
                      "pending_curriculum_mapping" if row.get("description") and row.get("record_type") != "published_reference" else
                      "pending_public_curriculum")
            counts = branches.setdefault(row["branch"], {"entries": 0, "mapped": 0, "links": 0,
                "pending_curriculum_mapping": 0, "pending_public_curriculum": 0})
            counts["entries"] += 1
            counts["mapped"] += bool(expected)
            counts["links"] += len(expected)
            if status.startswith("pending_"):
                counts[status] += 1
            review.append({"course_id": course_id, "branch": row["branch"], "title": row["title"],
                "status": status, "skill_count": len(expected),
                "skills": " | ".join(features.get(k, k) for k in expected),
                "evidence": " | ".join(expected.values()), "source": row["source"],
                "locator": row.get("locator", ""), "description": row.get("description", "")})
        if db.execute("PRAGMA foreign_key_check").fetchone():
            errors.append("Foreign key check failed")
    report = {"entries": len(rows), "mapped_entries": sum(bool(r["skills"]) for r in rows),
              "skill_links": sum(len(r["skills"]) for r in rows), "branches": branches,
              "errors": errors, "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths},
              "scope": "All imported entries and links checked for integrity and provenance. Pending entries require additional curriculum or reviewed mappings; this is not certification of exhaustive syllabus coverage."}
    destination = ROOT / "docs"
    (destination / "military_course_audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    with (destination / "military_course_review.csv").open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(review[0]))
        writer.writeheader()
        writer.writerows(review)
    print(json.dumps(report, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    audit()
