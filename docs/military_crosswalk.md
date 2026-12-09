# Public military occupation crosswalk

The crosswalk is stored in `storage/matching.sqlite3` alongside the civilian
catalog. Its import report is `storage/military.report.json`. Use
`python -m src.military` for the new military API. The earlier empty
`military_occupations` / `military_profiles` tables remain a compatibility layer;
the sourced catalog uses the more precise tables below.

## What is sourced and what is inferred

The importer reads every military record in the saved DMDC/O*NET catalog and
the saved COOL, ASVAB, and Army KSA supplemental files. It retains titles,
branch, enlisted/commissioned/warrant category, code namespace, source history,
active/obsolete status **as of the source snapshot**, and published civilian
occupation links. Civilian GS/WG, NSPS, and generic DoD occupation series in
the same file are excluded from the military code catalog.

Direct skill candidates are inferred from public military duty and knowledge
descriptions using the existing civilian feature IDs. Each mapping stores the
source description, locator, evidence text, rule ID, rationale, and `candidate`
review status. These are not published DoD proficiency ratings and are not
verified personal skills. No tenure, proficiency, leadership experience, or
held credential is automatically awarded.

Published military-to-civilian links are stored separately. Their associated
civilian skills are available through a separate projection view, without
pretending that every civilian job requirement is a military qualification.

## Public source snapshots

| Source | Snapshot / scope |
| --- | --- |
| [DMDC via O*NET](https://www.onetcenter.org/crosswalks.html) | July 2024 file, released August 2024. All military code records imported, including obsolete records and auxiliary identifiers. |
| O*NET COOL and ASVAB supplements | August 2024 downloadable releases. Published titles and civilian links, not military duty descriptions. |
| O*NET/RAND Army KSA crosswalk | 2017 research crosswalk. Original SOC codes retained; unresolved old codes are not guessed into newer codes. |
| [Army G-1 public Smartbook](https://www.army.mil/G-1) | Public December 2025 consolidations: enlisted MOS specifications, warrant specifications, officer AOCs, and enlisted skill-level grade definitions. |
| [Army enlisted identifiers, Chapter 12](https://api.army.mil/e2/c/downloads/2025/12/04/1b53beff/chapter-12-enlisted-identifiers.pdf) | Enlisted SQI/ASI duties, training, certification requirements, and restrictions. Each identifier remains separate from the base MOS. |
| [Army officer identifiers, Chapter 4](https://api.army.mil/e2/c/downloads/2025/12/04/91054acc/chapter-4-officer-skill-identifiers.pdf) | Officer SI duties and qualifications, linked only to the officer namespace. No warrant applicability inferred. |
| [Marine Corps MOS Manual](https://www.marines.mil/News/Publications/MCPEL/Electronic-Library-Display/Article/4429151/navmc-12001l/) | NAVMC 1200.1M, effective October 1, 2026. Duty/qualification descriptions and explicit rank ranges. |
| [Air Force public directory copies](https://tmd.texas.gov/texas-ang-dsg-vacancy) | Department of the Air Force enlisted and officer classification directories dated April 30, 2026. Source filenames say 2025; the document cover dates establish the actual edition. |
| [Air Force recruiting](https://www.airforce.com/careers/career-finder) | All 230 career pages in the captured public JSON catalog, checked against its pagination total. Includes separate duty specialties that share a code. |
| [Navy NEC manual](https://www.mynavyhr.navy.mil/References/NEOCS-Manual/NEOCS-Vol-II/) | NAVPERS 18068F Volume II, April 2025 archive. NEC descriptions and distinct personnel/billet grade statements. This is an archive, not a claim to the latest Navy edition. |
| [Navy recruiting](https://www.navy.com/careers-benefits/careers) | Public career descriptions. Linked only when the catalog title and published personnel category agree. |
| [Coast Guard recruiting](https://www.gocoastguard.com/careers) | All 21 enlisted rating pages linked by the captured index, plus the available officer career-field pages. Explicit rating codes retained. |
| [Space Force recruiting](https://www.spaceforce.com/careers) | Public enlisted/officer career pages. Descriptions without an exact code/title match are retained as source records and flagged rather than assigned a guessed code. |

Downloads use public, unauthenticated pages and files. No credentials or
restricted systems are used. Failed direct government PDF downloads were
replaced with captures of the publicly indexed document text. For those captures,
all numbered source lines are checked for coverage and conflicts. Their hashes
identify the captured text, not the original PDF bytes. The downloaded Air Force
PDFs and extracted text have separate SHA-256 lineage records.

## Coverage limits

This is a complete import of the **saved source snapshots**, not a verified
inventory of every currently authorized code or every applicable skill.

Historical codes, Navy AQDs/NOBCs/SSPs, Army ASIs/SQIs, reporting codes, and
Air/Space Force prefixes and experience identifiers are retained with their
namespace. They are not all standalone MOSs. Some sources list only a title,
not a duty description. Codes lacking an exact linked description or explicit
pay-grade evidence are listed in `military_coverage_issues` and the JSON report.
They are not filled using invented skills, title-only guesses, or inferred rank.

The DMDC Space Force snapshot includes numerous inherited specialty/identifier
records. Its presence in that snapshot does not establish current Space Force
use. Branch manuals and recruiting sources have different vintages, which are
kept visible. Later restricted editions were not sought or accessed.

“All applicable skills” cannot be established from code membership alone.
Assignments, training completed, equipment, grade, and actual duties matter.
The full descriptions and qualifications are retained so additional mappings
can be reviewed and added without losing context.

## Schema and identity

| Table / view | Purpose |
| --- | --- |
| `military_public_sources` | Publisher, public URL, date, retrieval time, local snapshot, SHA-256, extraction method. |
| `military_service_code_types` | The 17 military namespaces defined by the source readme; maps each namespace to its branch. |
| `military_codes` | One record per namespace + personnel category + code. Officer/enlisted codes and Navy designators/NOBCs cannot collide. |
| `military_code_observations` | Every imported catalog/supplement row, including alternate titles and status history. |
| `military_descriptions` | Public summary, duties, qualifications, full extracted text, source, and scope. |
| `military_code_descriptions` | Exact-code, published-rating, exact-title, or explicitly generalized specialty-pattern links. |
| `military_rank_evidence` | Published rank range, skill-level/grade mapping, prerequisite, qualification level, or an unparsed statement. |
| `military_civilian_links` | Published military/O*NET crosswalk links. Exact compatible codes join to `occupations`; unresolved codes remain visible. |
| `military_description_features` | Auditable inferred mappings to `features`, all initially candidates. |
| `military_skill_candidates` | Direct description mappings joined to the selected military code. |
| `military_crosswalk_feature_candidates` | Separate, unscored projections through published civilian crosswalks. |
| `military_coverage_issues` | Explicit unresolved descriptions, rank evidence, and code-linking gaps. |

Military identifiers remain text. No leading zero is dropped. The DMDC service
namespace `H` means Space Force; `F` means Air Force. Personnel categories `E`,
`O`, and `W` mean enlisted, commissioned officer, and warrant officer. They do
not specify an individual's pay grade.

## Rank and actual duty safeguards

- Army duties are split by the MOSC skill levels in the source. Grade ranges
  come from the captured Table 9-2, including separate skill levels 5/E-8 and
  6/E-9. The exact source statement is stored.
- A grade-filtered Army query returns that level's duties rather than the
  occupation-wide summary of all levels. Without a grade, level-specific
  mappings are not selected automatically.
- Marine rank ranges are parsed from occupation headings. A rank range that
  crosses enlisted/officer categories remains a source statement unless it can
  be normalized without guessing.
- Navy personnel grade prerequisites remain distinct from billet grade ranges.
- Army SQI/ASI/officer SI descriptions have `additional_qualification` scope.
  They attach to the identifier itself, not to every MOS mentioned in its
  eligibility restrictions. Future-effective, rescinded, and pending entries
  retain source observations and coverage flags without new skill candidates.
  Entries that only reference another table remain explicitly unresolved.
  Rank prerequisites stay as source statements rather than inferred rank ranges.
- Coast Guard numeric catalog aliases may share a recruiting description only
  when the branch, exact normalized title, and personnel category agree.
- Air Force helper/apprentice/journeyman/craftsman labels are qualification
  levels, not inferred E-1/E-3/E-5 ranks.
- Recruiting duty specialties sharing one code, such as different nursing
  assignments, are separate duty descriptions. The default API excludes those
  duty-specific mappings until the description is explicitly selected.
- Candidate skill and credential mentions do not populate `user_features` or
  `user_experience`. An actual signal planner assignment is not established by
  holding a senior grade or the same occupation code as an operator.

## Search and rebuild

```powershell
python -m src.military
python -m src.military --branch Army --query satellite
python -m src.military --branch Army --code 25S --grade E6
python -m src.military --branch "Marine Corps" --code 0311
python -m src.military --branch Navy --personnel officer --query intelligence
python -m src.military --branch "Coast Guard" --code IT
```

Search is case-insensitive and paginated. `--include-obsolete` and
`--include-auxiliary` explicitly expand the default catalog search. Profiles
include source descriptions, rank evidence, direct candidates, civilian links,
and coverage issues. The Python `skill_candidates(..., description_ids=[...])`
API supports an explicitly selected duty description. `projected_features()`
accesses the separate civilian crosswalk projections.

```powershell
# Refresh only generated military knowledge, preserving civilian/user tables:
python -m src.build_military

# Re-evaluate one changed concept rule against the saved descriptions:
python -m src.build_military --refresh-rule 4.A.2.b.6

# Rebuild the full generated catalog, including the saved military snapshots:
python -m src.build_catalog
```

Both builds work offline using `sources/military/`. The base workbook importer
excludes that directory because the military importer owns those downloaded
snapshots. Military rebuilds run transactionally. The full catalog build retains
the previous database until validation passes.

`src/fetch_military_sources.py` fetches public sources and records download
hashes. `src/extract_military_pdfs.py` regenerates the Air Force text caches with
`pypdf` when a PDF changes. Existing cached-text rebuilds need only Python's
standard library and SQLite with FTS5. Changing a source can require updating
its parser and reviewing mappings; fetching a newer file alone is not validation.

The code does not claim an exhaustive semantic skill assessment. Extend
`src/military_rules.py` and review candidate mappings against the retained source
descriptions before treating them as defaults in a weighted algorithm.
