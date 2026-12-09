# Military Career Match: how the app and database work

Read-only review of `C:\Users\samue\Capstone Project`, 1 Dec 2026.

## What the app does
A local web app that helps service members and veterans record their actual military jobs, skills, courses and credentials, then:
1. **Discover** civilian occupations ranked by relevance to the confirmed skills.
2. **Compare** the profile against up to 4 chosen occupations, with a gap breakdown.
3. **Check a posting**: score a structured job posting (mandatory checklist + graded rubric).
4. **Close gaps**: suggest degree/certificate programs near a ZIP (plus online), American Job Centers and professional associations.

It is positioned as an experimental capstone/user-testing prototype, not a validated hiring predictor.

## Structure
| Part | Files | Role |
|---|---|---|
| Web UI | `app/index.html`, `app/app.js` (~1,900 lines), `app/styles.css`, `app/directory.html/.js` | Vanilla JS single page. All user profiles live in browser `localStorage` (`career-match.profiles.v1`) with JSON backup/import. |
| Server | `src/app.py` | Python stdlib `ThreadingHTTPServer` on `127.0.0.1:8766`. GET `/api/setup, /api/options, /api/skills, /api/skills/automatic, /api/courses, /api/jobs, /api/military, /api/military/titles, /api/military/profile, /api/directory`; POST `/api/discover, /api/compare, /api/posting, /api/job-skills, /api/recommendations`. Opens the DB read-only per request. |
| Matching engine | `src/career_matching.py` | `CareerMatcher`: normalize profile, score, compare, posting rubric, missing-skill list, gap assessment. |
| Lookups | `src/catalog.py`, `src/military.py`, `src/skill_picker.py`, `src/military_courses.py` | Read-only, parameterized queries; paging; FTS5. |
| Gap help | `src/recommendations.py`, `src/education.py`, `src/education_directory.py` | Recomputes gaps server-side, then finds programs (CIP-SOC crosswalk), job centers, associations. |
| Builders (ETL) | `src/build_catalog.py`, `build_military.py`, `build_course_catalog.py`, `build_education.py`, `fetch_military_sources.py`, `extract_military_pdfs.py`, `xlsx_reader.py`, `military_rules.py` | Generate the SQLite files from the O*NET XLSX workbooks, saved military sources and IPEDS/NCES files. No pip dependencies. |
| Legacy prototype | `src/main.py`, `database.py`, `matching.py`, `gap_analysis.py`, `data/*.csv` | Earlier terminal app on tiny CSV sample data. Not used by the web app; several CSVs are empty. |
| Tests | `tests/*.py` (130 tests), `tests/*.cjs` (5 Node UI/state suites) | |

There are no migrations: databases are **regenerated** from source files. `PRAGMA user_version = 1`.

## Databases
### `storage/matching.sqlite3` (~775 MB, generated)
Civilian catalog (O*NET 31.0 + CareerOneStop `tcm24-*` workbooks):
- `occupations` (1,016 SOC codes), `occupation_titles` (62k), `related_occupations` (18k)
- `features` (82,506 selectable items in 20 `categories`: skills, knowledge, abilities, work activities, tasks 19k, software 8.7k, job titles 44.8k, certifications 6.4k, etc.). IDs are namespaced text, e.g. `element:2.B.3.e`, `task:123`, `software:<hash>`, `certification:<id>`.
- `occupation_ratings` (921k; IM importance, LV level, OI/DS interests, with scale, SE, CI, suppression flags) and `occupation_features` (558k direct links: software, tasks, titles, response distributions)
- `elements`, `scales`, `scale_anchors`, `response_categories`, `feature_relationships`, `feature_keywords`
- `certifications` + `certification_types`; `career_resources` (2,463 associations linked to SOC; 2,139 job centers, 595 workforce boards by ZIP)
- Provenance: `source_files`, `source_sheets`, 52 raw `source_*` tables, `import_issues` (0). FTS5: `feature_search`, `occupation_search`.
- View `matchable_occupation_features` drops suppressed / not-relevant ratings.

Military extension:
- `military_codes` (38,235 across 6 branches; 18.7k active in snapshot, 15.2k obsolete), `military_code_observations` (114k), `military_public_sources` (207)
- `military_descriptions` (4,816) linked to 6,946 codes via `military_code_descriptions`
- `military_rank_evidence` (4,581), `military_civilian_links` (86,387 published MOS→SOC links; 289 unresolved)
- `military_description_features` (31,785 inferred skill mappings, **all `candidate`, none reviewed**)
- `military_courses` (1,619), `military_course_details`, `military_course_skills` (790)
- `military_coverage_issues` (67,579: 36k no pay-grade evidence, 31k no description)
- Views `military_skill_candidates`, `military_crosswalk_feature_candidates`
- Empty compatibility/user tables: `military_occupations`, `military_profiles`, `military_feature_defaults`, `user_experience`, `user_features` (0 rows).

### `storage/education.sqlite3` (50 MB, generated)
`institutions` (5,974 with lat/long), `program_subjects` (2,325 CIP), `program_occupations` (5,723 CIP→SOC), `offered_programs` (267,408 school/CIP/award rows; online all/some/none), `subject_aliases`, `education_sources`.

## Key flows
1. **Build profile (browser):** name + branch → job title (search or custom) → optional MOS/rank → app suggests candidate skills from the MOS description, user confirms each (nothing is auto-awarded) → per-job proficiency (O*NET LV anchors), responsibility, military certs, courses → general education/certs last. Multiple jobs are merged by feature ID, keeping the highest held level.
2. **Score:** browser POSTs the merged selections. Per occupation, each held feature gets `salience = normalized IM importance` (or 1 for a binary link) × `adequacy = min(1, user LV / occupation LV)`; averaged within group; groups weighted skills 30 / knowledge 20 / activities 20 / tools 10 / interests 10 / abilities 0 (renormalized over groups the user filled in).
3. **Gap assessment (compare):** over the target's importance-rated skills, knowledge and work activities, reports assessed coverage %, alignment among assessed %, documented support %, explicit gaps (not held / level below target) and top unassessed items. "Add skills required by this job" lists every linked skill not yet held.
4. **Posting check:** hard requirements (degree, field, certification, years) as met/not met/unknown, plus a weighted rubric with partial credit. Catalog averages are not used.
5. **Recommendations:** pick a gap, find programs whose CIP code crosswalks to the SOC, nearest 2 campus + 3 online, plus job centers in the ZIP3 and associations for the SOC.

## Problems and gaps noticed
**Relevant to the gap-analysis goal**
- Discovery ranking ignores coverage. The score averages the importance of the skills the user *has*, so a job where the user covers 3 of 40 important skills can rank above a job where they cover 30 of 40. Coverage is computed only for the result page, not used in ranking.
- All 31,785 MOS→skill mappings are unreviewed candidates, and only ~18% of military codes have any description. Many MOS selections will produce few or no suggestions (the roadmap's cross-branch fallback is not built).
- Certifications have no occupation links, so credential gaps appear only when a posting lists them.
- Profile holds only one degree; education is never scored, only checked against postings.
- Weights (30/20/20/10/10) are explicitly unvalidated; no evaluation dataset exists yet.
- The `user_experience` / `user_features` tables are unused; all user data is in localStorage only, so there is nothing server-side to analyze across users.

**Code/defect issues**
- The repo's own audit (`docs/app-js-audit.md`, 12 Nov) lists 4 P1 issues that still appear in the current code: loading a sample overwrites the active saved profile (`loadProfile` keeps the active ID), stale tabs can wipe profiles, backup validation lets bad records through, and rerendering drops keyboard focus. Also P2: deleting the last profile triggers a false "corrupt storage" warning (`validateBackup` rejects empty lists), backup omits unsaved drafts, and `addSelection` does not change a `not_held` skill to held.
- README says Python 3.10+, but `build_catalog.py:111` and `build_military.py:122` use `hashlib.file_digest`, which needs 3.11+. In a 3.10 environment 2 tests error.
- `rank()` scores all 1,016 occupations on every discover call (fine now, ~0.2 s).
- The DB stores the absolute Windows source path; rebuilds assume the same folder layout.
- Large `.mdb` / `.accdb` files and the legacy CSV prototype are unused by the current app.
