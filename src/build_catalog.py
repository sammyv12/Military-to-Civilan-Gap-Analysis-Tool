"""Build the replacement SQLite catalog from XLSX files outside data/.

Run: python -m src.build_catalog
Only Python's standard library is required. The old CSV application is not used.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import unicodedata

from .xlsx_reader import iter_rows, open_workbook

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / "storage" / "matching.sqlite3"

CATEGORIES = {
    "abilities": ("Abilities", "Natural capabilities used in work."),
    "essential_skills": ("Essential skills", "Foundational work skills."),
    "transferable_skills": ("Transferable skills", "Skills used across occupations."),
    "knowledge": ("Knowledge", "Areas of occupational knowledge."),
    "work_activities": ("Work activities", "Generalized work activities."),
    "intermediate_activities": ("Intermediate work activities", "Intermediate activity definitions."),
    "detailed_activities": ("Detailed work activities", "Detailed activity definitions."),
    "work_context": ("Work context", "Work settings and response categories."),
    "work_styles": ("Work styles", "Work styles and occupational impact."),
    "career_interests": ("Career interests", "Broad career interest types."),
    "specific_interests": ("Specific interests", "Specific interest areas."),
    "education": ("Education", "Education levels and category distributions."),
    "training_experience": ("Training and experience", "Experience and training categories."),
    "software": ("Software", "Software products used in occupations."),
    "software_categories": ("Software categories", "Software types from the content model."),
    "tasks": ("Tasks", "Occupational tasks and task-frequency choices."),
    "job_titles": ("Job titles", "Alternate and reported occupation titles."),
    "job_zones": ("Job zones", "Occupational preparation levels."),
    "certifications": ("Certifications", "Credential directory; no occupation crosswalk supplied."),
    "content_model": ("Other content model definitions", "Reference definitions outside the matching categories."),
}


def clean(value):
    if value is None:
        return None
    value = unicodedata.normalize("NFC", str(value)).replace("\u00a0", " ").strip()
    return value or None


def slug(value):
    return re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")


def quote(value):
    return '"' + value.replace('"', '""') + '"'


def number(value):
    if value is None:
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Nonfinite numeric value: {value!r}")
    return result


def integer(value):
    result = number(value)
    if result is not None and result != int(result):
        raise ValueError(f"Expected integer: {value!r}")
    return int(result) if result is not None else None


def text_key(prefix, value):
    return prefix + ":" + hashlib.sha256(" ".join(value.casefold().split()).encode()).hexdigest()[:24]


def element_category(element):
    for prefix, category in (("1.A", "abilities"), ("1.B.1", "career_interests"),
                             ("1.B.3", "specific_interests"), ("1.D", "work_styles"),
                             ("2.A", "essential_skills"), ("2.B", "transferable_skills"),
                             ("2.C", "knowledge"), ("2.D", "education"),
                             ("2.E", "software_categories"), ("3.A", "training_experience"),
                             ("4.C", "work_context")):
        if element == prefix or element.startswith(prefix + "."):
            return category
    if element.startswith("4.A."):
        return {5: "work_activities", 6: "intermediate_activities"}.get(len(element.split(".")), "detailed_activities")
    return "content_model"


def discover(root):
    return sorted((p for p in root.rglob("*")
                   if p.is_file() and p.suffix.casefold() == ".xlsx"
                   and not p.name.startswith("~$")
                   and not any(part.casefold() in ("data", ".git", ".venv", "node_modules")
                               for part in p.relative_to(root).parts[:-1])
                   and tuple(part.casefold() for part in p.relative_to(root).parts[:2]) not in
                       (("sources", "military"), ("sources", "education"))),
                  key=lambda p: p.relative_to(root).as_posix().casefold())


def stage_workbooks(db, root, files):
    sheets, seen_hashes = [], {}
    for path in files:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        duplicate = seen_hashes.get(digest)
        file_id = db.execute("INSERT INTO source_files(relative_path,sha256,bytes,duplicate_of) VALUES (?,?,?,?)",
                             (path.relative_to(root).as_posix(), digest, path.stat().st_size, duplicate)).lastrowid
        if duplicate:
            print(f"Duplicate source retained in manifest: {path.name}", flush=True)
            continue
        seen_hashes[digest] = file_id
        with open_workbook(path) as (archive, strings, workbook_sheets):
            for name, target in workbook_sheets:
                rows = iter_rows(archive, strings, target)
                header = None
                blank = 0
                for _, values in rows:
                    if any(clean(v) is not None for v in values):
                        header = [clean(v) for v in values]
                        break
                    blank += 1
                if header is None:
                    raise ValueError(f"Empty worksheet: {path}!{name}")
                if any(v is None for v in header):
                    raise ValueError(f"Blank header in {path}!{name}")
                columns = [slug(v) for v in header]
                if len(set(columns)) != len(columns) or "_row_number" in columns:
                    raise ValueError(f"Ambiguous headers: {path}!{name}")
                table = f"source_{len(sheets) + 1:03d}"
                sheet_id = db.execute("INSERT INTO source_sheets(file_id,sheet_name,table_name,headers_json) VALUES (?,?,?,?)",
                                      (file_id, name, table, json.dumps(dict(zip(columns, header))))).lastrowid
                db.execute(f"CREATE TABLE {table} (_row_number INTEGER PRIMARY KEY, " +
                           ",".join(f"{quote(c)} TEXT" for c in columns) + ")")
                statement = f"INSERT INTO {table} VALUES ({','.join('?' for _ in range(len(columns)+1))})"
                batch, count = [], 0
                for row_number, values in rows:
                    values = [clean(v) for v in values]
                    if not any(v is not None for v in values):
                        blank += 1
                        continue
                    if len(values) > len(columns) and any(v is not None for v in values[len(columns):]):
                        raise ValueError(f"Extra fields: {path}!{name} row {row_number}")
                    values = values[:len(columns)] + [None] * max(0, len(columns) - len(values))
                    batch.append((row_number, *values))
                    count += 1
                    if len(batch) >= 2000:
                        db.executemany(statement, batch)
                        batch.clear()
                db.executemany(statement, batch)
                db.execute("UPDATE source_sheets SET row_count=?,blank_rows=? WHERE sheet_id=?", (count, blank, sheet_id))
                sheets.append({"id": sheet_id, "table": table, "stem": path.stem, "columns": set(columns)})
                print(f"Imported {path.name} / {name}: {count:,} rows", flush=True)
    return sheets


def normalize(db, sheets):
    db.executemany("INSERT INTO categories VALUES (?,?,?)", [(key, *value) for key, value in CATEGORIES.items()])
    db.create_function("num", 1, number)
    db.create_function("whole", 1, integer)
    db.create_function("text_key", 2, text_key, deterministic=True)
    db.create_function("search_text", 1, lambda v: " ".join((v or "").casefold().split()), deterministic=True)
    by_stem = {s["stem"]: s for s in sheets}
    for required in ("Occupation Data", "Content Model Reference", "Scales Reference"):
        if required not in by_stem:
            raise ValueError(f"Required workbook missing: {required}.xlsx")
    s = by_stem["Occupation Data"]
    db.execute(f"INSERT INTO occupations SELECT o_net_soc_code,title,description,{s['id']},_row_number FROM {s['table']}")
    s = by_stem["Content Model Reference"]
    db.execute(f"INSERT INTO elements(element_id,name,description) SELECT element_id,element_name,description FROM {s['table']}")
    s = by_stem["Scales Reference"]
    db.execute(f"INSERT INTO scales SELECT scale_id,scale_name,num(minimum),num(maximum) FROM {s['table']}")

    # Relationship sheets can define detailed activities absent from the reference.
    # All source columns remain queryable in their cleaned source_* tables.
    element_sources = {}
    for s in sorted(sheets, key=lambda s: s["stem"] != "Content Model Reference"):
        for column in sorted(s["columns"]):
            if column != "element_id" and not column.endswith("_element_id"):
                continue
            label = column[:-2] + "name"
            if label not in s["columns"]:
                continue
            for row in db.execute(f"SELECT {quote(column)},{quote(label)},MIN(_row_number) FROM {s['table']} WHERE {quote(column)} IS NOT NULL GROUP BY {quote(column)},{quote(label)}"):
                element, name, row_number = row
                db.execute("INSERT OR IGNORE INTO elements(element_id,name) VALUES (?,?)", (element, name))
                element_sources.setdefault(element, (s["id"], row_number))
    for element, name, description in db.execute("SELECT element_id,name,description FROM elements").fetchall():
        parent = element.rsplit(".", 1)[0] if "." in element else None
        if parent and db.execute("SELECT 1 FROM elements WHERE element_id=?", (parent,)).fetchone():
            db.execute("UPDATE elements SET parent_id=? WHERE element_id=?", (parent, element))
        sheet_id, row_number = element_sources[element]
        db.execute("INSERT INTO features VALUES (?,?,?,?,?,?,?,?)",
                   ("element:" + element, element_category(element), name,
                    " ".join(f"{name} {description or ''}".casefold().split()), description, element, sheet_id, row_number))

    def select_insert(s, table, columns, expressions, where="1", ignore=False):
        db.execute(f"INSERT {'OR IGNORE ' if ignore else ''}INTO {table} ({columns},sheet_id,row_number) "
                   f"SELECT {expressions},{s['id']},_row_number FROM {s['table']} WHERE {where}")

    def feature_select(s, key, category, label, description="NULL"):
        select_insert(s, "features", "feature_id,category_id,label,search_text,description",
                      f"{key},'{category}',{label},search_text({label} || ' ' || COALESCE({description},'')),{description}",
                      f"{label} IS NOT NULL", ignore=True)

    def association(s, key, relation, details="NULL"):
        select_insert(s, "occupation_features", "soc_code,feature_id,relation,details_json",
                      f"o_net_soc_code,{key},'{relation}',{details}",
                      f"o_net_soc_code IN (SELECT soc_code FROM occupations) AND {key} IN (SELECT feature_id FROM features)")

    # Define selectable response values before mapping their distributions.
    for s in sheets:
        if not {"category_description", "scale_id", "category"} <= s["columns"]:
            continue
        element = "element_id" if "element_id" in s["columns"] else "NULL"
        category = {"Education Categories": "education", "Training and Experience Categories": "training_experience",
                    "Work Context Categories": "work_context", "Task Categories": "tasks"}.get(s["stem"], "content_model")
        key = f"'response:' || COALESCE({element},'task') || ':' || scale_id || ':' || category"
        label = "element_name || ': ' || category_description" if element != "NULL" else "category_description"
        feature_select(s, key, category, label, "category_description")
        db.execute(f"INSERT OR IGNORE INTO response_categories SELECT {key},{element},scale_id,category FROM {s['table']}")

    for s in sheets:
        cols, stem, table = s["columns"], s["stem"], s["table"]
        if "task_id" in cols and "task" in cols:
            feature_select(s, "'task:' || task_id", "tasks", "task")
        if stem == "Emerging Tasks":
            feature_select(s, "text_key('emerging_task',task)", "tasks", "task")
            association(s, "text_key('emerging_task',task)", "emerging_task")
        if stem == "Software Skills":
            key = "text_key('software',workplace_example)"
            feature_select(s, key, "software", "workplace_example")
            association(s, key, "software", "json_object('hot_technology',hot_technology,'in_demand',in_demand,'element_id',element_id)")
        if stem in ("Job Titles", "Sample of Reported Titles"):
            title = "job_title" if stem == "Job Titles" else "reported_job_title"
            key = f"text_key('job_title',{title})"
            feature_select(s, key, "job_titles", title)
            association(s, key, "alternate_title" if stem == "Job Titles" else "reported_title")
            select_insert(s, "occupation_titles", "soc_code,title,title_type,short_title",
                          f"o_net_soc_code,{title},'{stem}'," + ("short_title" if "short_title" in cols else "NULL"))
        if stem == "Job Zone Reference":
            feature_select(s, "'job_zone:' || job_zone", "job_zones", "name", "education")
        if stem == "Related Occupations":
            select_insert(s, "related_occupations", "soc_code,related_soc_code,tier,sort_order",
                          "o_net_soc_code,related_o_net_soc_code,relatedness_tier,whole(\"index\")")
        if stem == "Career Interest Type Keywords":
            select_insert(s, "feature_keywords", "feature_id,keyword,keyword_type", "'element:' || element_id,keyword,keyword_type")
        if stem == "Level Scale Anchors":
            select_insert(s, "scale_anchors", "element_id,scale_id,value,description",
                          "element_id,scale_id,num(anchor_value),anchor_description")
        if "cert_id" in cols:
            feature_select(s, "'certification:' || cert_id", "certifications", "cert_name", "cert_description")
            # Repeated IDs are valid membership in multiple credential types.
            # Only TYPE/TYPEORDER may vary across rows of the same certification.
            for c in sorted(cols - {"type", "typeorder"}):
                conflicting = db.execute(f"SELECT cert_id FROM {table} GROUP BY cert_id HAVING "
                                         f"COUNT(DISTINCT {quote(c)}) + (COUNT({quote(c)}) < COUNT(*)) > 1 LIMIT 1").fetchone()
                if conflicting:
                    raise ValueError(f"Conflicting certification field {c}: {conflicting[0]}")
            details = "json_object(" + ",".join(f"'{c}',{quote(c)}" for c in sorted(cols - {"type", "typeorder"})) + ")"
            select_insert(s, "certifications", "certification_id,feature_id,acronym,organization_id,organization_name,url,details_json",
                          f"cert_id,'certification:' || cert_id,acronym,org_id,org_name,url,{details}",
                          f"_row_number IN (SELECT MIN(_row_number) FROM {table} GROUP BY cert_id)")
            select_insert(s, "certification_types", "certification_id,type,sort_order", "cert_id,type,typeorder")
        if stem.startswith("tcm24-") and "cert_id" not in cols:
            kind = "association" if "association_name" in cols else "job_center" if "name_of_center" in cols else "local_workforce_board" if "wdb_name" in cols else "state_workforce_board"
            name = "association_name" if kind == "association" else "name_of_center" if kind == "job_center" else "wdb_name" if kind == "local_workforce_board" else "executive_director_name"
            get = lambda c: quote(c) if c in cols else "NULL"
            url = get("association_url") if kind == "association" else get("web_site_url")
            soc = get("o_net_code")
            details = "json_object(" + ",".join(f"'{c}',{quote(c)}" for c in sorted(cols)) + ")"
            select_insert(s, "career_resources", "resource_type,name,city,state,postal_code,url,source_soc_code,soc_code,details_json",
                          f"'{kind}',{name},{get('city')},{get('state')},{get('zip_code')},{url},{soc},CASE WHEN {soc} IN (SELECT soc_code FROM occupations) THEN {soc} END,{details}")
            if soc != "NULL":
                db.execute(f"INSERT INTO import_issues(sheet_id,row_number,kind,detail) SELECT {s['id']},_row_number,'unresolved_resource_soc',{soc} FROM {table} WHERE {soc} IS NOT NULL AND {soc} NOT IN (SELECT soc_code FROM occupations)")

    # Ratings are stored at their original scale and category, never collapsed.
    for s in sheets:
        cols, stem, table = s["columns"], s["stem"], s["table"]
        get = lambda c: quote(c) if c in cols else "NULL"
        if {"data_value", "scale_id", "o_net_soc_code"} <= cols:
            feature = "'task:' || task_id" if "task_id" in cols else "'element:' || element_id"
            category = "COALESCE(category,'')" if "category" in cols else "''"
            select_insert(s, "occupation_ratings",
                          "soc_code,feature_id,scale_id,category_code,value,sample_size,standard_error,lower_ci,upper_ci,recommend_suppress,not_relevant,date,domain_source",
                          f"o_net_soc_code,{feature},scale_id,{category},num(data_value),whole({get('n')}),num({get('standard_error')}),num({get('lower_ci_bound')}),num({get('upper_ci_bound')}),{get('recommend_suppress')},{get('not_relevant')},{get('date')},{get('domain_source')}")
            # A response distribution also links to its specific selectable choice.
            if "category" in cols:
                element = "element_id" if "element_id" in cols else "'task'"
                key = f"'response:' || {element} || ':' || scale_id || ':' || category"
                association(s, key, "response_distribution",
                            f"json_object('value',num(data_value),'scale_id',scale_id,'category',category,'recommend_suppress',{get('recommend_suppress')},'not_relevant',{get('not_relevant')})")
        if stem == "Task Statements":
            association(s, "'task:' || task_id", "task", "json_object('task_type',task_type)")
        if stem == "Tasks to DWAs":
            association(s, "'element:' || dwa_element_id", "task_activity")
            select_insert(s, "feature_relationships", "from_feature_id,to_feature_id,relation",
                          "'task:' || task_id,'element:' || dwa_element_id,'task_to_dwa'")
        if stem == "Job Zones":
            association(s, "'job_zone:' || job_zone", "job_zone")
        if stem == "Interests Illustrative Occupations":
            association(s, "'element:' || element_id", "illustrative_interest")
        pairs = sorted(c for c in cols if c.endswith("_element_id"))
        if " to " in stem and len(pairs) >= 2 and stem != "Tasks to DWAs":
            if stem.startswith("GWAs"):
                ordered = sorted(pairs, key=lambda c: ("gwa" not in c, "iwa" not in c, "dwa" not in c, c))
            else:
                ordered = [slug(part) + "_element_id" for part in stem.split(" to ")]
                if set(ordered) != set(pairs):
                    raise ValueError(f"Unrecognized relationship columns in {stem}")
            for first, second in zip(ordered, ordered[1:]):
                select_insert(s, "feature_relationships", "from_feature_id,to_feature_id,relation",
                              f"'element:' || {quote(first)},'element:' || {quote(second)},'{stem}'")

    # FTS is optional for clients; the paged lookup API also supports substring search.
    db.execute("CREATE VIRTUAL TABLE feature_search USING fts5(feature_id UNINDEXED,label,description,keywords)")
    db.execute("INSERT INTO feature_search SELECT f.feature_id,f.label,f.description,"
               "(SELECT group_concat(keyword,' ') FROM feature_keywords k WHERE k.feature_id=f.feature_id) FROM features f")
    db.execute("CREATE VIRTUAL TABLE occupation_search USING fts5(soc_code UNINDEXED,title,description,alternate_titles)")
    db.execute("INSERT INTO occupation_search SELECT o.soc_code,o.title,o.description,"
               "(SELECT group_concat(title,' ') FROM occupation_titles t WHERE t.soc_code=o.soc_code) FROM occupations o")


def validate(db):
    foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()
    if foreign_keys:
        raise ValueError(f"Foreign key errors: {foreign_keys[:10]}")
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise ValueError(f"SQLite integrity: {integrity}")
    # Ranks (DR/DS) and categorical percentages must not be mistaken for levels.
    invalid = db.execute("SELECT COUNT(*) FROM occupation_ratings r JOIN scales s USING(scale_id) "
                         "WHERE r.value < s.minimum - 0.00001 OR r.value > s.maximum + 0.00001").fetchone()[0]
    if invalid:
        raise ValueError(f"{invalid} ratings fall outside their source scale")
    duplicates = db.execute("SELECT COUNT(*) FROM (SELECT soc_code,feature_id,scale_id,category_code,COUNT(*) n "
                            "FROM occupation_ratings GROUP BY 1,2,3,4 HAVING n>1)").fetchone()[0]
    if duplicates:
        raise ValueError(f"Conflicting/duplicate rating keys: {duplicates}")
    return {"integrity": integrity, "foreign_key_errors": 0, "out_of_range_ratings": invalid,
            "duplicate_rating_keys": duplicates}


def build_catalog(source_root=ROOT, output=DEFAULT_DATABASE):
    root, output = Path(source_root).resolve(), Path(output).resolve()
    files = discover(root)
    if not files:
        raise ValueError(f"No XLSX workbooks outside data/ in {root}")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".building")
    # A rebuild never replaces the previous catalog until all checks pass.
    if temporary.exists():
        temporary.unlink()
    db = sqlite3.connect(temporary)
    try:
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA synchronous=NORMAL")
        db.executescript(Path(__file__).with_name("catalog_schema.sql").read_text(encoding="utf-8"))
        with db:
            sheets = stage_workbooks(db, root, files)
            print("Normalizing occupations, categories, ratings, and resources...", flush=True)
            normalize(db, sheets)
            from .military_courses import import_courses
            import_courses(db, root / "sources/military/courses.json")
            military_report = None
            if (root / 'sources/military/military_crosswalk.zip').exists():
                from .build_military import import_military
                military_report = import_military(db, root)
            metadata = {"schema_version": "1", "built_at_utc": datetime.now(timezone.utc).isoformat(),
                        "source_root": str(root), "source_policy": "Base XLSX recursively outside data; downloaded sources/military snapshots handled by military importer; no legacy CSV import",
                        "military_status": "Public military snapshots imported into military_codes; inferred mappings are candidates" if military_report else "No military source snapshots supplied"}
            db.executemany("INSERT INTO catalog_metadata VALUES (?,?)", metadata.items())
            checks = validate(db)
            counts = {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                      for table in ("source_files", "source_sheets", "occupations", "elements", "features", "occupation_ratings",
                                    "occupation_features", "feature_relationships", "occupation_titles", "certifications", "certification_types", "career_resources",
                                    "import_issues", "military_occupations", "military_feature_defaults",
                                    "military_courses", "military_course_skills", "military_training_schools")}
            report = {"database": str(output), "checks": checks, "counts": counts,
                      "source_rows": db.execute("SELECT SUM(row_count) FROM source_sheets").fetchone()[0],
                      "sources": [dict(zip(("path", "sheet", "table", "rows"), row)) for row in db.execute(
                          "SELECT relative_path,sheet_name,table_name,row_count FROM source_files JOIN source_sheets USING(file_id) ORDER BY relative_path")],
                      "issues": [dict(zip(("kind", "count"), row)) for row in db.execute("SELECT kind,COUNT(*) FROM import_issues GROUP BY kind")]}
            if military_report:
                report['military'] = military_report
            db.execute("ANALYZE")
        db.close()
        os.replace(temporary, output)
        output.with_suffix(".report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if military_report:
            output.with_name('military.report.json').write_text(json.dumps(military_report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({"database": str(output), "counts": counts, "checks": checks}, indent=2), flush=True)
        return report
    except BaseException:
        db.close()
        if temporary.exists():
            temporary.unlink()
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()
    build_catalog(args.source_root, args.output)
