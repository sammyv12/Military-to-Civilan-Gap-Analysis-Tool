"""Read the V1.2 CSV data and connect records without changing the files."""

import csv
from pathlib import Path


PROJECT_DIRECTORY = Path(__file__).resolve().parent.parent
DATA_DIRECTORY = PROJECT_DIRECTORY / "data"

# These are the actual V1.2 column names, not a replacement CSV schema.
TABLE_COLUMNS = {
    "profiles": "user_id,branch,mos,current_rank,unit_context,active_duty_years,reserve_years,total_service_years,current_component",
    "service_periods": "user_id,component,years,unit_context,notes",
    "leadership": "user_id,role,personnel_supervised,years_in_role,source",
    "skills": "skill_id,skill_name,category,user_reported_status",
    "skill_aliases": "alias_id,skill_id,alias",
    "user_skills": "user_id,skill_id,proficiency_0_to_5,years_experience,evidence_source,verification_status,notes",
    "credentials": "user_id,credential_name,credential_type,status,verification_method",
    "mos_skills": "mos,skill_id,mapping_status,default_proficiency,source_reference",
    "careers": "career_id,career_title,onet_soc_code,source_reference",
    "onet_tasks_sample": "local_task_id,career_id,onet_soc_code,onet_task_text,onet_importance_0_to_100,scale,source_edition,task_category,source_url",
    "task_evidence_review": "local_task_id,user_id,evidence_status,evidence_notes,evidence_source,review_status",
    "career_requirements": "requirement_id,career_id,requirement_type,skill_id_or_credential,required_level,importance_1_to_5,mandatory_yes_no,source_reference",
    "scoring_weights": "category,weight_percent,notes",
    "field_catalog": "field_name,input_type,lookup_table,allow_custom,notes",
}


def read_csv_file(path, expected_columns, warnings):
    """Return dictionaries; explain missing or incomplete data in warnings."""
    records = []
    try:
        with path.open(encoding="utf-8-sig", newline="") as csv_file:
            reader = csv.DictReader(csv_file, strict=True)
            if not reader.fieldnames:
                warnings.append(f"{path.name}: empty file; no records loaded.")
                return records
            if len(set(reader.fieldnames)) != len(reader.fieldnames):
                warnings.append(f"{path.name}: duplicate column names; table not loaded.")
                return records
            for column in expected_columns:
                if column not in reader.fieldnames:
                    warnings.append(f"{path.name}: missing column '{column}'.")
            for row in reader:
                if None in row:
                    warnings.append(f"{path.name}, line {reader.line_num}: extra fields; row skipped.")
                    continue
                if None in row.values():
                    warnings.append(f"{path.name}, line {reader.line_num}: missing fields left blank.")
                record = {}
                for column, value in row.items():
                    record[column] = value if value is not None else ""
                for column in expected_columns:
                    record.setdefault(column, "")
                records.append(record)
    except (OSError, UnicodeError, csv.Error) as error:
        warnings.append(f"{path.name}: could not fully read file ({error}).")
    if not records:
        warnings.append(f"{path.name}: no data records.")
    return records


def create_index(records, key_column, table_name, warnings):
    """Index unique IDs. Ambiguous duplicate IDs are excluded from lookups."""
    index = {}
    duplicate_ids = set()
    for record in records:
        record_id = record.get(key_column, "")
        if not record_id.strip():
            warnings.append(f"{table_name}: missing {key_column}; record cannot be linked.")
        elif record_id in index or record_id in duplicate_ids:
            warnings.append(f"{table_name}: duplicate {key_column} '{record_id}'; lookup excluded.")
            index.pop(record_id, None)
            duplicate_ids.add(record_id)
        else:
            index[record_id] = record
    return index


def check_foreign_keys(database):
    """Report references to absent or ambiguous parent IDs."""
    relationships = [
        ("service_periods", "user_id", "profiles"),
        ("leadership", "user_id", "profiles"),
        ("credentials", "user_id", "profiles"),
        ("user_skills", "user_id", "profiles"),
        ("user_skills", "skill_id", "skills"),
        ("skill_aliases", "skill_id", "skills"),
        ("mos_skills", "skill_id", "skills"),
        ("onet_tasks_sample", "career_id", "careers"),
        ("task_evidence_review", "user_id", "profiles"),
        ("task_evidence_review", "local_task_id", "onet_tasks_sample"),
        ("career_requirements", "career_id", "careers"),
    ]
    for table, column, parent in relationships:
        for row_number, record in enumerate(database[table], start=2):
            reference = record.get(column, "")
            if reference not in database["indexes"][parent]:
                database["warnings"].append(
                    f"{table}, row {row_number}: {column} '{reference}' has no unique {parent} record."
                )


def check_record_pairs(database):
    """Check tables whose intended key consists of two columns."""
    pair_keys = [
        ("user_skills", "user_id", "skill_id"),
        ("mos_skills", "mos", "skill_id"),
        ("task_evidence_review", "user_id", "local_task_id"),
    ]
    for table, first_column, second_column in pair_keys:
        seen = set()
        for record in database[table]:
            pair = (record.get(first_column, ""), record.get(second_column, ""))
            if not all(pair):
                database["warnings"].append(f"{table}: incomplete record key {pair}.")
            if pair in seen:
                database["warnings"].append(f"{table}: duplicate record key {pair}; requires review.")
            seen.add(pair)


def task_matches_career(task, career):
    """Check both IDs so two similar occupations cannot share tasks by mistake."""
    return (
        bool(career.get("onet_soc_code"))
        and task.get("career_id") == career.get("career_id")
        and task.get("onet_soc_code") == career.get("onet_soc_code")
    )


def check_task_occupations(database):
    for task in database["onet_tasks_sample"]:
        career = database["indexes"]["careers"].get(task.get("career_id"))
        if career and not task_matches_career(task, career):
            database["warnings"].append(
                f"Task {task.get('local_task_id')}: missing or mismatched occupation code; excluded from comparisons."
            )


def load_database(data_directory=DATA_DIRECTORY):
    """Load source rows, safe ID indexes, and human-readable warnings."""
    data_directory = Path(data_directory)
    database = {"warnings": [], "indexes": {}}
    for table, columns in TABLE_COLUMNS.items():
        database[table] = read_csv_file(
            data_directory / f"{table}.csv", columns.split(","), database["warnings"]
        )
    primary_keys = {
        "profiles": "user_id",
        "skills": "skill_id",
        "skill_aliases": "alias_id",
        "careers": "career_id",
        "onet_tasks_sample": "local_task_id",
        "career_requirements": "requirement_id",
    }
    for table, key_column in primary_keys.items():
        database["indexes"][table] = create_index(
            database[table], key_column, table, database["warnings"]
        )
    check_foreign_keys(database)
    check_record_pairs(database)
    check_task_occupations(database)
    return database


def get_user_records(database, table, user_id):
    records = []
    if user_id not in database["indexes"]["profiles"]:
        return records
    for record in database.get(table, []):
        if record.get("user_id") == user_id:
            records.append(record)
    return records


def get_user_skills(database, user_id):
    """Keep the user's evidence and the standardized skill as separate records."""
    linked_skills = []
    for record in get_user_records(database, "user_skills", user_id):
        skill = database["indexes"]["skills"].get(record.get("skill_id"))
        if skill:
            linked_skills.append({"skill": skill, "user_skill": record})
    return linked_skills


def resolve_skill_alias(database, alias):
    """Return a standardized skill only when the alias has one valid target."""
    matching_ids = set()
    for record in database["indexes"]["skill_aliases"].values():
        if record.get("alias", "").strip().casefold() == alias.strip().casefold():
            matching_ids.add(record.get("skill_id", ""))
    if len(matching_ids) == 1:
        skill_id = next(iter(matching_ids))
        return database["indexes"]["skills"].get(skill_id)
    return None


def get_user_bundle(database, user_id):
    """Collect profile, service, leadership, credentials, and linked skills."""
    return {
        "profile": database["indexes"]["profiles"].get(user_id),
        "service_periods": get_user_records(database, "service_periods", user_id),
        "leadership": get_user_records(database, "leadership", user_id),
        "credentials": get_user_records(database, "credentials", user_id),
        "skills": get_user_skills(database, user_id),
    }


def get_careers(database):
    return list(database["indexes"]["careers"].values())


def get_career_tasks(database, career_id):
    tasks = []
    career = database["indexes"]["careers"].get(career_id)
    if career:
        for task in database["indexes"]["onet_tasks_sample"].values():
            if task_matches_career(task, career):
                tasks.append(task)
    return tasks


def get_task_evidence(database, user_id, local_task_id):
    evidence = []
    task = database["indexes"]["onet_tasks_sample"].get(local_task_id)
    if not task:
        return evidence
    career = database["indexes"]["careers"].get(task.get("career_id"))
    if not career or not task_matches_career(task, career):
        return evidence
    for record in get_user_records(database, "task_evidence_review", user_id):
        if record.get("local_task_id") == local_task_id:
            evidence.append(record)
    return evidence


if __name__ == "__main__":
    loaded_database = load_database()
    for table_name in TABLE_COLUMNS:
        print(f"{table_name}: {len(loaded_database[table_name])} records")
    for warning in loaded_database["warnings"]:
        print(f"Notice: {warning}")
