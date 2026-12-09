"""Import and search sourced military course records."""

import argparse
import json
from pathlib import Path
import re
import sqlite3


def import_courses(db, source):
    db.execute("""
        CREATE TABLE IF NOT EXISTS military_courses (
            course_id TEXT PRIMARY KEY,
            branch TEXT NOT NULL,
            school TEXT NOT NULL,
            title TEXT NOT NULL,
            search_terms TEXT NOT NULL,
            source_url TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS military_course_skills (
            course_id TEXT NOT NULL REFERENCES military_courses,
            feature_id TEXT NOT NULL REFERENCES features,
            outcome TEXT NOT NULL,
            PRIMARY KEY (course_id, feature_id)
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS military_course_details (
            course_id TEXT PRIMARY KEY REFERENCES military_courses,
            identifier TEXT NOT NULL,
            source_locator TEXT NOT NULL,
            edition TEXT NOT NULL,
            description TEXT NOT NULL,
            record_type TEXT NOT NULL CHECK(record_type IN ('course', 'published_reference', 'identifier_only'))
        )
    """)
    db.execute("""
        CREATE VIEW IF NOT EXISTS military_training_schools AS
        SELECT branch, school, count(*) AS course_count
        FROM military_courses
        WHERE school NOT IN ('School not listed', 'U.S. Coast Guard')
        GROUP BY branch, school
    """)
    if not source.is_file():
        return
    rows = json.loads(source.read_text(encoding="utf-8"))
    expanded = source.with_name("courses_public.json")
    if expanded.is_file():
        rows += json.loads(expanded.read_text(encoding="utf-8"))
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate military course IDs in the import")
    for row in rows:
        course_id = row["id"]
        db.execute("""
            INSERT INTO military_courses VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(course_id) DO UPDATE SET branch=excluded.branch,
                school=excluded.school, title=excluded.title, search_terms=excluded.search_terms,
                source_url=excluded.source_url
        """, (course_id, row["branch"], row["school"], row["title"], row["search"], row["source"]))
        db.execute("""
            INSERT INTO military_course_details VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(course_id) DO UPDATE SET identifier=excluded.identifier,
                source_locator=excluded.source_locator, edition=excluded.edition,
                description=excluded.description, record_type=excluded.record_type
        """, (course_id, row.get("identifier", ""), row.get("locator", ""),
              row.get("edition", "Public school listing"), row.get("description", ""),
              row.get("record_type", "course")))
        db.execute("DELETE FROM military_course_skills WHERE course_id=?", (course_id,))
        db.executemany("INSERT INTO military_course_skills VALUES (?, ?, ?)",
                       [(course_id, "element:" + element, outcome) for element, outcome in row["skills"].items()])


def search_courses(db, search, branch, offset):
    from .catalog import pagination, records, search_pattern

    pagination(25, offset)
    exact = search.strip().casefold()
    tokens = re.findall(r"[a-z0-9]+", exact)[:12]
    token_match = ""
    if len(tokens) > 1 and not any(char in search for char in "%_\\"):
        token_match = " OR (" + " AND ".join("instr(search_text, ?) > 0" for _ in tokens) + ")"
    pattern = search_pattern(search)
    rows = records(db.execute(rf"""
        WITH searchable AS (
            SELECT c.*, d.identifier, d.source_locator, d.edition, d.description, d.record_type,
                   lower(title || ' ' || school || ' ' || search_terms || ' ' || branch) AS search_text
            FROM military_courses c LEFT JOIN military_course_details d USING(course_id)
        )
        SELECT course_id, branch, school, title, search_terms, source_url, identifier,
               source_locator, edition, description, record_type FROM searchable
        WHERE (search_text LIKE ? ESCAPE '\' {token_match})
          AND (? IS NULL OR ? = '' OR branch = ?)
        ORDER BY CASE WHEN lower(identifier)=? OR lower(title)=? THEN 0 ELSE 1 END,
                 CASE WHEN search_text LIKE ? ESCAPE '\' THEN 0 ELSE 1 END,
                 CASE WHEN branch=? THEN 0 ELSE 1 END,
                 CASE WHEN record_type='identifier_only' THEN 1 ELSE 0 END, title, course_id
        LIMIT 26 OFFSET ?
    """, (pattern, *(tokens if token_match else ()), branch, branch, branch,
          exact, exact, pattern, branch, offset)))
    for row in rows[:25]:
        row["skills"] = records(db.execute("""
            SELECT f.feature_id, f.category_id, f.label, s.outcome
            FROM military_course_skills s JOIN features f USING(feature_id)
            WHERE course_id=? ORDER BY f.label
        """, (row["course_id"],)))
    return {"options": rows[:25], "has_more": len(rows) > 25}


if __name__ == "__main__":
    from .build_catalog import DEFAULT_DATABASE, ROOT

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("Build the catalog first.")
    with sqlite3.connect(args.database) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN")
        import_courses(db, ROOT / "sources/military/courses.json")
        courses = db.execute("SELECT count(*) FROM military_courses").fetchone()[0]
        links = db.execute("SELECT count(*) FROM military_course_skills").fetchone()[0]
        schools = db.execute("SELECT count(*) FROM military_training_schools").fetchone()[0]
    db.close()
    print(f"{courses} courses and references, {schools} named providers/sites, {links} skill mappings")
