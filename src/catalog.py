"""Read-only SQLite lookup API for future searchable, paged dropdowns.

No weighted matching formula is chosen here. candidate_occupations exposes
direct source links and counts of distinct selections, not a suitability score.
"""

import argparse
import json
from pathlib import Path
import sqlite3

from .build_catalog import DEFAULT_DATABASE


class ReadOnlyConnection(sqlite3.Connection):
    """A lookup context releases its file handle when the context ends."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect(path=DEFAULT_DATABASE):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True,factory=ReadOnlyConnection)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA query_only=ON")
    return db


def records(cursor):
    return [dict(row) for row in cursor]


def pagination(limit, offset):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError("limit must be an integer from 1 to 200")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a nonnegative integer")


def search_pattern(query):
    # Treat SQL wildcards as literal user input.
    query = " ".join(query.casefold().split())
    return "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def list_categories(db):
    return records(db.execute("SELECT c.*,COUNT(f.feature_id) AS option_count FROM categories c "
                              "LEFT JOIN features f USING(category_id) GROUP BY c.category_id "
                              "ORDER BY c.label COLLATE NOCASE"))


def search_options(db, category_id, query="", limit=50, offset=0):
    pagination(limit, offset)
    if not db.execute("SELECT 1 FROM categories WHERE category_id=?", (category_id,)).fetchone():
        raise ValueError(f"Unknown category: {category_id}")
    where = "f.category_id=? AND (f.search_text LIKE ? ESCAPE '\\' OR EXISTS "
    where += "(SELECT 1 FROM feature_keywords k WHERE k.feature_id=f.feature_id AND lower(k.keyword) LIKE ? ESCAPE '\\'))"
    pattern = search_pattern(query)
    parameters = (category_id, pattern, pattern)
    total = db.execute(f"SELECT COUNT(*) FROM features f WHERE {where}", parameters).fetchone()[0]
    options = records(db.execute(f"SELECT f.feature_id AS id,f.label,f.description,f.element_id,"
                                 f"rc.scale_id,rc.category_code FROM features f "
                                 f"LEFT JOIN response_categories rc USING(feature_id) WHERE {where} "
                                 f"ORDER BY f.label COLLATE NOCASE,f.feature_id LIMIT ? OFFSET ?",
                                 (*parameters, limit, offset)))
    return {"category_id": category_id, "query": query, "total": total, "limit": limit,
            "offset": offset, "has_more": offset + len(options) < total, "options": options}


def search_jobs(db, query="", limit=50, offset=0):
    pagination(limit, offset)
    pattern = search_pattern(query)
    return records(db.execute("SELECT soc_code,title,description FROM occupations o WHERE "
                              "lower(title || ' ' || COALESCE(description,'')) LIKE ? ESCAPE '\\' "
                              "OR soc_code LIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM occupation_titles t "
                              "WHERE t.soc_code=o.soc_code AND lower(t.title) LIKE ? ESCAPE '\\') "
                              "ORDER BY title COLLATE NOCASE,soc_code LIMIT ? OFFSET ?",
                              (pattern, pattern, pattern, limit, offset)))


def candidate_occupations(db, feature_ids, require_all=False, limit=50, offset=0):
    """Return occupations with positive or unscaled direct feature associations.

    Shared keywords, illustrative interest examples, and relationship chains
    are not silently promoted to established occupational skill requirements.
    """
    pagination(limit, offset)
    ids = list(dict.fromkeys(feature_ids))
    if not ids:
        return []
    if len(ids) > 200:
        raise ValueError("At most 200 selections per request")
    placeholders = ",".join("?" for _ in ids)
    known = db.execute(f"SELECT COUNT(*) FROM features WHERE feature_id IN ({placeholders})", ids).fetchone()[0]
    if known != len(ids):
        raise ValueError("One or more selected feature IDs do not exist")
    return records(db.execute(
        "WITH linked AS (SELECT DISTINCT soc_code,feature_id FROM matchable_occupation_features "
        f"WHERE feature_id IN ({placeholders}) AND (value IS NULL OR value > 0) "
        "AND relation <> 'illustrative_interest') "
        "SELECT o.soc_code,o.title,COUNT(*) AS matched_selections,? AS selected_count "
        "FROM linked l JOIN occupations o USING(soc_code) GROUP BY o.soc_code "
        "HAVING COUNT(*) >= ? ORDER BY matched_selections DESC,o.title COLLATE NOCASE,o.soc_code LIMIT ? OFFSET ?",
        (*ids, len(ids), len(ids) if require_all else 1, limit, offset)))


def occupation_details(db, soc_code):
    occupation = db.execute("SELECT * FROM occupations WHERE soc_code=?", (soc_code,)).fetchone()
    if occupation is None:
        return None
    return {"occupation": dict(occupation),
            "titles": records(db.execute("SELECT title,title_type FROM occupation_titles WHERE soc_code=? ORDER BY title", (soc_code,))),
            "ratings": records(db.execute(
                "SELECT f.feature_id,f.category_id,f.label,r.*,s.name AS scale_name,s.minimum,s.maximum "
                "FROM occupation_ratings r JOIN features f USING(feature_id) JOIN scales s USING(scale_id) "
                "WHERE soc_code=? ORDER BY f.category_id,f.label,r.scale_id,r.category_code", (soc_code,))),
            "associations": records(db.execute(
                "SELECT f.feature_id,f.category_id,f.label,a.relation,a.details_json,a.sheet_id,a.row_number "
                "FROM occupation_features a JOIN features f USING(feature_id) WHERE soc_code=? ORDER BY f.category_id,f.label", (soc_code,)))}


def military_suggestions(db, branch, code, pay_grade_family=None, grade=None, duty=None):
    """Reviewed defaults only, conditional on actual rank AND duty assignment.

    Suggestions do not establish a user's proficiency or years of experience.
    A signal planner profile and an operator profile are separate duty records.
    """
    if pay_grade_family is not None and pay_grade_family not in ("E", "W", "O"):
        raise ValueError("pay_grade_family must be E, W, or O")
    if grade is not None and (isinstance(grade, bool) or not isinstance(grade, int) or not 1 <= grade <= 10):
        raise ValueError("grade must be an integer from 1 to 10")
    return records(db.execute(
        "SELECT f.feature_id,f.label,f.category_id,p.name,p.profile_type,d.suggested_level,d.scale_id,"
        "d.source_reference,d.rationale,'suggested' AS evidence_status "
        "FROM military_feature_defaults d JOIN military_profiles p USING(military_profile_id) "
        "JOIN military_occupations m USING(military_occupation_id) JOIN features f USING(feature_id) "
        "WHERE lower(m.branch)=lower(?) AND upper(m.code)=upper(?) AND d.status='reviewed' "
        "AND (p.minimum_grade IS NULL OR (p.pay_grade_family=? AND ? BETWEEN p.minimum_grade AND p.maximum_grade)) "
        "AND (p.profile_type='baseline' OR (p.profile_type='rank' AND ? IS NOT NULL) "
        "OR (p.profile_type='duty' AND lower(p.name)=lower(?))) ORDER BY f.label,p.profile_type",
        (branch, code, pay_grade_family, grade, grade, duty)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Search the new SQLite catalog")
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--category")
    parser.add_argument("--query", default="")
    parser.add_argument("--jobs", action="store_true")
    parser.add_argument("--feature", action="append", default=[])
    parser.add_argument("--require-all", action="store_true")
    parser.add_argument("--limit", type=int, default=50)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args()
    with connect(args.database) as connection:
        if args.feature:
            result = candidate_occupations(connection, args.feature, args.require_all, args.limit, args.offset)
        elif args.jobs:
            result = search_jobs(connection, args.query, args.limit, args.offset)
        elif args.category:
            result = search_options(connection, args.category, args.query, args.limit, args.offset)
        else:
            result = list_categories(connection)
        print(json.dumps(result, indent=2))
