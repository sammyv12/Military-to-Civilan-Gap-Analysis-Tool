# SQLite catalog: new project foundation

## Boundaries

`src/build_catalog.py` reads XLSX workbooks recursively from the project root,
excluding `data` directories, Excel lock files, `.git`, `.venv`, and `node_modules`.
It does not read the old CSV dataset, Access databases, or external websites.
The current nested `db_31_0_excel` directory contains no workbook files.

The catalog contains occupation definitions and occupational characteristics,
not current vacancies. A job linked to a skill means that the supplied occupation
data contains that association, not that a specific employer has an opening.

## Cleaning and preservation

1. Read workbook relationship metadata and all worksheets, including hidden
   sheets. Use actual cell references so blank cells cannot shift columns.
2. Preserve identifiers as text, including O*NET codes and credential/issuer IDs.
   Do not guess zero padding or change occupation-code versions.
3. Normalize text to Unicode NFC, replace nonbreaking spaces, trim outer
   whitespace, and convert empty values to SQL NULL. Internal line breaks and
   source date strings remain available. Source workbooks remain unchanged.
4. Convert headers to unique SQL column names. Retain original headers in
   `source_sheets.headers_json`. Each source table has an `_row_number` primary
   key that is the original Excel row number. Blank rows are counted separately.
5. Reject malformed headers, extra fields, formula cells, and Excel error cells
   rather than losing data or using possibly stale formula caches.
6. Populate typed, linked tables. Preserve distinct scales and response categories.
   Convert numerical fields strictly. Missing numeric data stays NULL rather
   than becoming zero. Nonfinite/invalid values fail the build.
7. Validate SQLite integrity, foreign keys, rating-key uniqueness, and rating
   bounds against the supplied scale reference. Replace the final database only
   after validation passes. Failed imports leave the previous database intact.

The JSON build report lists every imported worksheet, its SQL source table, and
its nonblank record count, as well as normalized counts and unresolved resource
occupation codes. A file with identical SHA-256 content is listed as a duplicate
of the canonical workbook rather than counted twice in matching data.

## Main joins

| Table | Key and purpose |
| --- | --- |
| `occupations` | `soc_code`; authoritative occupation title and description. |
| `elements` | `element_id`; source taxonomy and available parent relationships. |
| `features` | `feature_id`; stable selectable item, category, label, description, and source row. |
| `occupation_ratings` | `rating_id`; job + feature + scale + response category. Source scale values remain unchanged. |
| `occupation_features` | Job/feature/relation/source-row key; direct associations such as software products and job titles. |
| `feature_relationships` | Directed source relationships between features. No inferred transitive job links. |
| `response_categories` | `feature_id`; scoped by element, scale, and category code, so labels such as “None” do not collide. |
| `certifications` | Source credential ID as text; one credential per ID. |
| `certification_types` | Credential + type; preserves multiple memberships for one credential. |
| `career_resources` | Local resource ID, original fields in JSON, and exact resolvable occupation code if supplied. |
| `source_sheets` | `sheet_id`; source workbook, sheet, table, header mapping, and counts. |
| `source_files` | `file_id`; original relative path, size, SHA-256, and duplicate relationship. |

Most normalized records include `(sheet_id, row_number)`. To recover the full
source record, find that sheet's `table_name` and query `_row_number` in the
corresponding `source_*` table. Ancillary files such as survey locations,
illustrative interest activities, and occupation survey metadata remain fully
available in those source tables even when they are not matching inputs.

Feature IDs use explicit namespaces:

- `element:<O*NET element ID>` for taxonomy items.
- `response:<element ID or task>:<scale ID>:<category code>` for response choices.
- `task:<source task ID>` and `job_zone:<source zone>` for those source records.
- `certification:<source certification ID>` for credentials.
- `software:<hash>`, `job_title:<hash>`, and `emerging_task:<hash>` for normalized
  textual items without supplied stable IDs. Text keys case-fold and collapse
  whitespace for deduplication; source spellings remain in the source tables.

## Search and candidate retrieval

The read-only API is in `src/catalog.py`. It supports category search, stable
paging, job/title search, occupation details, direct candidate retrieval, and
reviewed military suggestions. SQL uses bound parameters for user inputs and
escapes literal wildcard characters in dropdown searches. The database also
contains FTS5 indexes for later keyword ranking.

Response options expose their `scale_id` and `category_code` as well as their
label. The supplied education reference, for example, defines the same labels
under both RL and RQ. Those source scales stay distinct rather than being
silently merged; a future UI can group their labels explicitly if desired.

`matchable_occupation_features` excludes ratings marked suppressed or not
relevant. Candidate retrieval requires a positive rating or an explicit
unscaled association. It ignores zero-share response categories and illustrative
interest examples. It counts each selected feature once per occupation, even
when both importance and level ratings exist. Source ratings that were excluded
from candidates remain visible in occupation details.

Response choices indicate that some surveyed workers reported that category.
They do not establish that all workers or employers require it. Descriptive
interest ranks, work styles, knowledge levels, and categorical percentages will
need their own semantics before weighted scoring is implemented.

Certifications have searchable options but no matching occupation links because
the supplied credential workbook has no occupation crosswalk. Professional
association occupation codes are resolved by exact code only. Unresolved codes
are preserved and reported, without guessed replacements.

Before weighted matching, define category weights, acceptable rating scales,
normalization, user-level comparisons, evidence handling, missing-data coverage,
and an explanation of each score. Related occupations and feature relationship
chains are available for a separately defined expansion rule.

## Military MOS, rank, and assignment extension

The subsequent public military import is described in
[military_crosswalk.md](military_crosswalk.md). It uses the more precise
`military_codes` and related source/evidence tables and now populates the same
SQLite database. The description below records the original compatibility
schema; the new military query API is `src/military.py`.

No supplied workbook contains a military MOS catalog or rank/duty-to-skill
crosswalk. The military tables therefore start empty. The old sample mappings
are not promoted into this new foundation.

The schema supports:

1. `military_occupations`: branch, occupational code, title, and source reference.
   Branch is part of code identity.
2. `military_profiles`: an occupation's baseline, rank profile, or duty profile.
   A profile may be constrained by enlisted/warrant/officer grade family and
   grade range. Operator and signal planner are separate duty assignments.
3. `military_feature_defaults`: profile-to-civilian-feature mappings, suggested
   proficiency with its scale, review status, rationale, and source reference.
4. `user_experience`: actual positions, grade, component, time in position,
   personnel supervised, and evidence references.
5. `user_features`: suggested, self-reported, verified, or rejected capabilities,
   separate from occupation defaults and with independently recorded experience.

`military_suggestions()` applies reviewed baseline mappings, matching rank
profiles, and the explicitly selected duty profile. Grade restrictions apply to
the duty profile too. Candidate mappings are excluded until reviewed. A higher
rank does not automatically grant planner experience, years in a role, a
credential, or verified personal skill.

The next military data step is to obtain an authoritative branch/code catalog
and duty/training descriptions, map them to these stable feature IDs, and curate
baseline/rank/assignment profiles with evidence references. Keep those curated
inputs outside the generated catalog so a rebuild can reproduce them. No real
MOS mappings or default proficiency values have been invented in this phase.
