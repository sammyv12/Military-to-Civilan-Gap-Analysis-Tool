# V1.2 data inspection and relationships

Inspected the local CSV files on October 28, 2026. All data files were preserved.
This describes the supplied dataset; it does not add or redefine O*NET records.

A **primary key** identifies one record. A **foreign key** points to a record in
another table. A **composite key** uses more than one column to identify a row.
CSV files do not enforce these rules; the loader checks the relevant IDs.

## Keys and record counts

| CSV | Rows | Key / relationship |
| --- | ---: | --- |
| profiles | 1 | Primary key `user_id` (`U001`). |
| service_periods | 2 | `user_id` references profiles; multiple rows per user, no row ID. |
| leadership | 2 | `user_id` references profiles; multiple roles per user, no row ID. |
| credentials | 1 | `user_id` references profiles; no credential ID. |
| skills | 27 | Primary key `skill_id`. |
| skill_aliases | 27 | Primary key `alias_id`; `skill_id` references skills. |
| user_skills | 27 | Composite key `user_id + skill_id`; references profiles and skills. |
| mos_skills | 4 | Composite key `mos + skill_id`; skill references skills. No populated MOS catalog exists. |
| careers | 4 | Primary key `career_id`; `onet_soc_code` is also unique in this sample. |
| onet_tasks_sample | 31 | Primary key `local_task_id`; `career_id` references careers; SOC code must also agree. |
| task_evidence_review | 31 | Composite key `user_id + local_task_id`; references profiles and tasks. |
| career_requirements | 0 | Header defines `requirement_id` and foreign key `career_id`. |
| scoring_weights | 5 | One row per category; proposed future weights only. |
| field_catalog | 10 | One row per field name; metadata for possible future input controls. |
| user_qualifications | 11 | Legacy `user_id + skill_id`; does not link to V1.2 IDs. |
| users | 0 | Empty file with no header; inactive starter file. |
| civilian_careers | 0 | Empty file with no header; inactive starter file. |
| military_occupations | 0 | Empty file with no header; no MOS title lookup available. |
| mos_skill_mappings | 0 | Empty file with no header; inactive starter file. |

There are no duplicate or missing primary/composite IDs in the populated V1.2
relationship tables. Every active user, skill, career, and task reference resolves.
Every task's `onet_soc_code` agrees with its career. Task counts are 8 for C001,
8 for C002, 7 for C003, and 8 for C004.

## Actual column names

The following lists reproduce the inspected headers.

### Profiles and experience

- `profiles.csv`: `user_id`, `branch`, `mos`, `current_rank`, `unit_context`,
  `active_duty_years`, `reserve_years`, `total_service_years`, `current_component`.
- `service_periods.csv`: `user_id`, `component`, `years`, `unit_context`, `notes`.
- `leadership.csv`: `user_id`, `role`, `personnel_supervised`, `years_in_role`, `source`.
- `credentials.csv`: `user_id`, `credential_name`, `credential_type`, `status`, `verification_method`.

The profile records 25S and SSG (E-6), 4 active duty years and 4 Reserve years.
Service rows preserve each component's context. Leadership includes Team leader
(5 personnel, 1 year) and Platoon sergeant (current), whose count and duration are
blank. Security+ is `Reported held`, with verification `Self-reported`.
No education field or education table is present. No credential expiry field is present.

### Skills

- `skills.csv`: `skill_id`, `skill_name`, `category`, `user_reported_status`.
- `skill_aliases.csv`: `alias_id`, `skill_id`, `alias`.
- `user_skills.csv`: `user_id`, `skill_id`, `proficiency_0_to_5`, `years_experience`,
  `evidence_source`, `verification_status`, `notes`.
- `mos_skills.csv`: `mos`, `skill_id`, `mapping_status`, `default_proficiency`, `source_reference`.

Example: alias `ACLs` points to `NET007`, whose standardized name is
`Network security / ACL configuration`. The user's NET007 row joins to this name
by ID. The skill's catalog status and the user's verification status remain
separate fields. The loader does not infer a proficiency from either status.

All 27 user skill proficiency and years fields are blank. The four 25S MOS skill
mappings say `Candidate baseline - review`; default proficiency and source are
blank. These mappings are loaded for reference, not promoted to personal evidence.

### Careers, O*NET tasks, and personal evidence

- `careers.csv`: `career_id`, `career_title`, `onet_soc_code`, `source_reference`.
- `onet_tasks_sample.csv`: `local_task_id`, `career_id`, `onet_soc_code`,
  `onet_task_text`, `onet_importance_0_to_100`, `scale`, `source_edition`,
  `task_category`, `source_url`.
- `task_evidence_review.csv`: `local_task_id`, `user_id`, `evidence_status`,
  `evidence_notes`, `evidence_source`, `review_status`.
- `career_requirements.csv`: `requirement_id`, `career_id`, `requirement_type`,
  `skill_id_or_credential`, `required_level`, `importance_1_to_5`,
  `mandatory_yes_no`, `source_reference`.

`local_task_id` is a local sample identifier, not an assumed official O*NET Task ID.
The task importance column is separate from `evidence_status`. All supplied task
scales are `IM` and editions are `O*NET OnLine 2026`. Original text, rating strings,
categories, and source URLs are retained. No external data is fetched.

Evidence has 12 `confirmed`, 11 `partial`, and 8 `unknown` assessments. All have
`Manual preliminary assessment; requires review`. Evidence notes are displayed
as recorded, including the AutoCAD reference; they are not converted into new
verified skill records. There are no explicit `unsupported` assessments.

No task-to-skill foreign key exists. Matching therefore uses the manually supplied
task-evidence reviews, not fuzzy matching, aliases, or guessed skill requirements.
The empty requirements table's `skill_id_or_credential` is potentially a mixed
reference; its meaning must be defined before implementing qualification matching.

### Configuration and legacy files

- `scoring_weights.csv`: `category`, `weight_percent`, `notes`.
- `field_catalog.csv`: `field_name`, `input_type`, `lookup_table`, `allow_custom`, `notes`.
- `user_qualifications.csv`: `user_id`, `skill_id`, `skill_name`, `proficiency`,
  `years_experience`, `source`.

The proposed category weights total 100, but they do not define numeric values
for confirmed/partial/unknown evidence. Phase 3A now uses the project author's
separately supplied experimental mapping in `matching.py`: supported = 1.0,
partial = 0.5, explicitly unsupported = 0.0; unknown is excluded from alignment.
O*NET importance weights the known-evidence average. A separate coverage metric
divides known-evidence importance by all valid task importance. These task-only
metrics do not use the proposed category weights. See the README for formulas
and handling of invalid ratings and zero denominators. The CSVs remain unchanged.

Field catalog lookup names such as `military_mos`, `ranks`, `components`,
`credentials_catalog`, `leadership_roles`, `proficiency_levels`, and `duty_catalog`
have no corresponding populated tables. This is metadata, not a source of verified
values or requirements. Its `rank` and `proficiency` field names also differ from
the actual CSV columns `current_rank` and `proficiency_0_to_5`.

The legacy qualifications table uses user ID `1` and skill IDs `SK001`–`SK011`.
None exists in the V1.2 profile/skill catalogs. Its `proficiency` and `source`
columns differ from V1.2's `proficiency_0_to_5` and `evidence_source`, and V1.2
gets skill names from the skill catalog instead of storing them in user rows.
No automatic rename, ID conversion, or merge is performed. All 11 legacy rows
remain available in their original file.

## Runtime behavior when data is incomplete

Missing/empty files and missing columns produce notices. Missing fields remain
blank. Rows with extra CSV fields are skipped with a notice; duplicate column
names prevent a table from loading. Source records with missing IDs remain in
the loaded table but cannot be linked. Duplicate primary IDs are excluded from
indexes rather than silently overwriting a record. Invalid foreign keys are
reported, and lookup helpers return only records with valid parent links.

Tasks whose career ID and SOC code disagree are excluded from comparisons.
Duplicate user/task reviews remain available as evidence but yield an unknown
assessment requiring review. Unknown status values also remain unknown.
An empty task list does not produce a perfect or zero score; the CLI reports
that no valid task data is available. Alignment says `Insufficient evidence` and
coverage says `Not available` when there is no positive total importance.
