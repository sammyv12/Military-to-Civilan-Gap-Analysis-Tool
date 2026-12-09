# Military-to-civilian matching project

The new foundation is `storage/matching.sqlite3`, built from **all original `.xlsx`
workbooks outside directories named `data`**, including nested folders.
The previous CSV prototype remains available, but its sample careers, user
evidence, and experimental scoring are not imported into the new catalog.

## Try the browser prototype

On Windows, double-click **`Launch Career Match.cmd`** in the project folder.
It starts the local server and opens the app in your default browser. Python
3.10+ must be installed. Leave the launcher terminal running; close it or press
Ctrl+C to stop the app.

From a terminal, run `python -m src.app --open`, or run `python -m src.app` and open
[Military Career Match](http://127.0.0.1:8766/). Leave the terminal running while you use
the app. The prototype uses the existing SQLite catalog.

The welcome section introduces the career workflow above the existing form.
**Start my career profile** moves to the form and focuses Name; **Saved profiles**
opens the saved-profile controls. The VA-inspired light interface uses local
Public Sans font files from USWDS (license in `app/fonts/LICENSE.md`) and an
independent career-path logo. If an older server is still running, stop it and
reopen the launcher to load newly added font routes, then refresh the browser.

- **Load sample profile** runs career discovery with example selections.
- **Compare careers** checks the profile against up to four occupations.
- **Check a posting** opens a fictional listing. **Load sample answers**
  demonstrates the graded score and mandatory checklist. Use **Edit structured
  posting** to apply your own posting criteria in JSON.
- **Military career** starts with name and branch, then asks for the **job title**,
  followed by **MOS** and **rank held in that job**. Search titles across the
  branch before selecting MOS or rank, or enter your own title. A catalog title
  suggests an MOS that can be changed for the assignment, including `00G`.
  MOS and rank are optional context; changing them preserves the held title and
  confirmed skills. No school or course is required to record a job or MOS.
  Choosing an MOS immediately attaches the skills linked to that job code:
  every skill named in its official description, topped up with the most
  important skills of the civilian occupations it crosswalks to. Codes with no
  links of their own borrow from a code with the same exact title. Adding a
  rank can attach rank-specific duties. Each skill appears under its category
  with a **Remove** button, and removed skills are not re-attached for that job.
  Custom titles require at least one confirmed skill
  before matching. The title search opens suggestions as you type. You can
  also type a title and select **Next: use this job title** to reveal MOS and
  rank without choosing a catalog entry. If a server started before an update
  lacks the newer title-search route, the app uses its earlier occupation
  search; typed titles remain usable even when suggestions are unavailable.
  Restart the launcher to load the complete updated server.
  Adding a custom title immediately opens a skills editor,
  with Leadership & management and Technical & systems open
  by default, plus Communication & teamwork, Problem solving & learning,
  Work activities & tasks, Occupational knowledge, and Software & tools.
  Each section has a category-specific database search and its added skills.
  Responsibility, task-based proficiency examples, and course controls remain
  available in the same editor. Known titles show all
  mapped skill candidates from the selected duty and applicable MOS baseline,
  with public description evidence. Confirm each skill you used. Shared job
  and course skills keep one feature ID and contribute to matching once.
- **Military certifications and qualifications earned in this job / MOS**
  records catalog certificates and other named military qualifications under
  the job being edited. Skills and training stay with that assignment too.
  With one job, that entry represents the military career; with multiple jobs,
  repeat this step for each. Named qualifications absent from the catalog are
  retained as history; catalog-linked certificates are used in posting checks.
- **General education and certifications — add these last** appears after the
  military career. Add general credentials such as CompTIA Security+ and a
  bachelor's degree and field of study here. These apply to the entire profile.
  Existing general certificates can be moved into the current military job
  when that is where they were earned.
- **Skills used in matching** offers skill categories informed by the
  O*NET taxonomy and OPM competency models. Browse a category or type to
  search across the skills catalog. Suggestions use military description
  links, shared work activities, and occupational ratings for skills
  already entered. These signals rank suggestions, not career match scores.
- **Military schools and courses** searches the expanded catalog of official
  training records for the job and MOS being edited. Select a completed course
  and confirm relevant skill outcomes to add them to that assignment. The same
  course can belong to multiple jobs; removing it from one job preserves other
  jobs' training and evidence. The same skill is scored once at its highest held
  level. Older training with no clear job association asks for explicit assignment.
- **Responsibility in this role** describes the work from entry through
  executive scope. For individual skill proficiency, choose a task example
  from the catalog where available.

Career results include an expandable section labeled “Add skills required by
this job you already have here:” with all supported catalog skills,
knowledge, tools, and work activities not yet reported as held. Search or
scroll the list and add individual items as self-reported skills. The list
updates immediately and stays open for multiple additions; rerun the match
to refresh scores. Catalog associations describe the career and do not
establish an individual employer's mandatory requirements.

**Find training and contacts for qualification gaps** now queries a separate
nationwide university/program database built from federal IPEDS and NCES sources.
Enter a ZIP code to see up to two nearby campus programs and three online
programs. Subjects must have an exact CIP-to-occupation crosswalk link, and
posting degree levels and accepted fields further narrow the results. Unrelated
majors never fill empty recommendation slots. Programs include school phone
numbers and admissions/website links. Expand the additional-programs section
to explore more qualifying schools; career-center contacts and external search
tools appear separately. The source is a dated snapshot, so confirm availability
and delivery with the school. See [source coverage, matching rules, and rebuild
instructions](docs/university_programs.md).

**Explore more options** opens a separate school and certification directory.
Search the entire catalog by school/issuer name, subject, program type, degree,
ZIP or ZIP region, delivery, and school type, with **10 results per page**.
The optional job-subject filter can be turned off to browse all subjects and
professional certifications. Changing directory filters does not change the
profile or its recommendations.

Complete your information and click **Save to profile** at the end of the form.
The profile is automatically named using the **Name** you entered. No separate
profile creation or naming step is needed. Open **Saved profiles and matches**
to reopen a profile, or select **Start a new entry** (or **Clear**) to fill out
another person's information. Saving again updates the active profile.
Saved-profile choices include the MOS and job titles so profiles sharing a
name can be distinguished. Identical names and career descriptions receive a
number suffix in the menu.

Use **Add another job title** in **Jobs held throughout your career** to record
additional roles, including multiple custom titles in the same MOS and rank.
Each job keeps its own skills, task-based proficiency, and responsibility.
Use **Edit job** to revisit a role or **Remove job** to remove its evidence.
All matching modes combine skills across the career and courses by feature ID.
Duplicate skills count once, at the highest reported proficiency among jobs
where the skill is held. An unassessed or not-held entry in another job does
not erase held experience. Removing a job recalculates skills and levels from
the remaining evidence. **Combined career skills and certificates** shows the
deduplicated selections used for matching. Career history is included in local
saves and downloaded backups.

After the first save, changes save automatically to this browser's local storage, including
incomplete military career entries, each role's skills and responsibility,
course links, degrees, certificates, comparison targets, posting criteria, and
posting answers. The last active profile returns when you reopen the app.
Use **Save match** on any career result to keep it in that profile's saved
matches list; use **Compare** there to check it against your current skills.
Scores are recalculated when you run matching.

**Download backup** saves all profiles as a JSON file on your device.
**Import backup** adds copies of those profiles without overwriting existing
ones. Local browser storage is specific to the browser and address
(`http://127.0.0.1:8766/` by default); clearing site data removes it. Keep a
downloaded backup for long-term storage or moving to another device. Profile
data stays in the local browser and downloaded backups; it is not written into
the generated catalog database. Backups contain the personal information you entered.

Task examples come from the catalog's O*NET Level Scale Anchors. Role
responsibility labels are prototype choices informed by SFIA's use of
autonomy, complexity, and influence. The role label is profile context and
does not change the match score. The selected skill examples supply the
existing scorer's proficiency values.
[O*NET scale guidance](https://www.onetonline.org/help/online/scales) ·
[SFIA responsibility attributes](https://sfia-online.org/en/sfia-9/responsibilities/generic-attributes-business-skills-behaviours)

[O*NET transferable skills](https://www.onetonline.org/find/descriptor/browse/2.B) ·
[OPM MOSAIC competencies](https://www.opm.gov/policy-data-oversight/assessment-and-selection/competencies/) ·
[ACE Military Guide](https://www.acenet.edu/Programs-Services/Pages/Credit-Transcripts/military-guide-online.aspx)

See [military course coverage and sources](docs/military_course_coverage.md)
for the catalog contents, source editions, and import commands. Full catalog
builds also import the courses.

### Demo profiles and Career insights

Six fictional demo profiles load with one click from **Try a demo profile** above the profile wizard:

| Profile | Military background | Education and credentials |
|---|---|---|
| Jordan Rivera | Army 25B Information Technology Specialist, E-6, team lead | Associate's in IT; CompTIA Security+ (earned in service) and Network+ |
| Maya Thompson | Army 68W Combat Medic, E-5, mid-level | High school; EMT and Basic Life Support |
| Marcus Lee | Army 91B Wheeled Vehicle Mechanic (E-4), then 92Y Unit Supply Specialist (E-6, team lead) | High school; ASE A1 Engine Repair, Certified Logistics Associate |

Each person also has a **Variant** profile with the same military jobs but a different emphasis: some suggested skills removed, other skills, tasks and software added by hand, and different certifications. The variant's best match differs from the original's, which shows how the matching responds to the skills a person confirms (checked by `tests/test_insights.py`):

| Profile | Changed emphasis | Best match (score) |
|---|---|---|
| Jordan Rivera | Network operations and hardware upkeep | Network and Computer Systems Administrators (47.6) |
| Jordan Rivera · Variant | Cybersecurity: risk assessments, firewalls, security auditing; adds Certified Ethical Hacker and Wireshark Certified Network Analyst, drops Network+ | Information Security Analysts (49.8) |
| Maya Thompson | Patient care and teaching | Acute Care Nurses (49.1) |
| Maya Thompson · Variant | Prehospital emergency care: IV and drug administration, EKG and defibrillation, ambulance driving; Advanced EMT and Certified Tactical Paramedic | Paramedics (48.1) |
| Marcus Lee | Supply management and leadership | Chief Executives (52.3) |
| Marcus Lee · Variant | Diesel and fleet maintenance: brake and steering inspection, engine diagnostics, fleet and maintenance software; ASE diesel certifications | Bus and Truck Mechanics and Diesel Engine Specialists (52.1) |

Scores are from the catalog built on 1 Dec 2026 and change if it is rebuilt.

A demo opens as its own saved profile (your current profile is kept), then shows **Career insights**. Loading the same demo again resets that copy. The profiles live in `examples/demo_profiles.json`, which is also a valid backup for **Import backup**; rebuild it with `python -m src.build_demo_profiles` after the catalog changes.

The **Career insights** tab (`POST /api/insights`, `src/insights.py`) scores every occupation and summarizes the top 25 matches:
- headline numbers: best match, average skill coverage of the top 10, careers scored, items held, and top matches ready with the person's education;
- career fields (SOC major groups) of the top matches, and the profile's make-up by type;
- readiness: each top match's O*NET Job Zone compared with the highest degree (a held certification counts as the vocational training of Job Zone 3), with the best careers that are ready now, one education step away, or need more preparation;
- strongest transferable skills and skills to build next, measured as the average rise in skill coverage across the top matches.

## Build and explore

Python 3.10+ with SQLite FTS5 is required. There are no pip dependencies.
Run these commands from the project folder:

```powershell
python -m src.build_catalog
python -m src.catalog
python -m src.catalog --category transferable_skills --query troubleshooting
python -m src.catalog --category software --query network --limit 25 --offset 0
python -m src.catalog --jobs --query "network administrator"
python -m src.catalog --feature element:2.B.3.e --limit 10
python -m unittest discover -s tests -v
```

`--category` returns stable option IDs, labels, total count, and `has_more` for
searchable, scrollable dropdowns. `--limit` and `--offset` page through results.
`--feature` may be repeated to retrieve jobs associated with any selection.
Add `--require-all` to require all selections. Results show how many distinct
selections are linked to a job; this is **not a weighted match score**.

An experimental weighted matching API now supports career discovery and target
comparison from dropdown feature IDs:

```powershell
python -m src.career_matching --profile examples/matching_profile.json --limit 10
python -m src.career_matching --profile examples/matching_profile.json --target 15-1244.00
```

See [research, weights, and interpretation](docs/matching_algorithm.md).
Occupation scores describe selected-input relevance. For an actual posting,
use its own criteria with `--listing`; mandatory checks stay separate from
weighted partial credit for skills and other graded criteria:

```powershell
python -m src.career_matching --profile examples/listing_profile.json --listing examples/job_listing.json
```

The initial weights need empirical evaluation. The [roadmap](docs/roadmap.md)
records the requested cross-branch skills box for undescribed military codes.

Public military code catalogs, descriptions, rank evidence, and candidate skill
links are now imported into the same database. Start with `python -m src.military`.
See [military sources, coverage, and queries](docs/military_crosswalk.md).
The [coverage counts](docs/military_coverage.md) show which catalog codes have
linked descriptions and direct feature candidates.
The report distinguishes codes with sourced descriptions from catalog-only
records; it does not claim complete coverage of every current military job.

The build writes a JSON import report next to the database and replaces an
existing catalog only after successful validation. This database is a generated
catalog: keep future curated military mappings and user records in persistent
inputs/a separate application database before rebuilding.

## Database contents

- Cleaned `source_*` tables retain every source column and nonblank row.
  `source_files` and `source_sheets` identify workbook paths, SHA-256 hashes,
  original headers, worksheet names, and row counts. Exact duplicate workbooks
  share a canonical import and remain listed in the file manifest.
- `occupations`, `occupation_titles`, and `related_occupations` hold civilian
  jobs, alternate titles, and source-provided related occupations.
- `features` and `categories` provide selectable skills, abilities, knowledge,
  activities, context, interests, education, training, software, tasks, job
  titles, job zones, and certifications.
- `occupation_ratings` preserves source scales, category codes, values,
  uncertainty, sample sizes, suppression flags, dates, and source-row references.
- `occupation_features` and `feature_relationships` preserve direct links and
  the supplied task/activity and skill/activity relationships.
- `response_categories`, `scales`, and `scale_anchors` explain category choices
  and numerical ratings. Education and training percentages are distributions,
  not individual skill levels or universal hiring requirements.
- `certifications` and `certification_types` separate each credential from its
  category memberships. The certification file supplies no occupation mapping.
- `career_resources` stores job centers, workforce boards, and professional
  associations. These records are support resources, not job openings.
- `military_codes`, `military_descriptions`, `military_rank_evidence`, and
  `military_description_features` hold the public military extension. Earlier
  military profile tables remain a compatibility layer; user evidence stays
  separate from candidate mappings.

See [the schema and cleaning rules](docs/sqlite_catalog.md) for joins, limitations,
and the military-profile design. The previous data description is retained in
`docs/data_dictionary.md` for the old CSV prototype.

## Source attribution

The local `Read Me.txt` identifies the O*NET material as **O*NET Database 31.0,
August 2026**, licensed under CC BY 4.0. Source files are unchanged. This project
reorganizes those records into SQLite and preserves source provenance.

- [O*NET database](https://www.onetcenter.org/database.html)
- [O*NET 31.0 dictionary](https://www.onetcenter.org/dictionary/31.0/excel/)
- [O*NET database license](https://www.onetcenter.org/license_db.html)

The separate `tcm24-*` workbooks retain their original filenames and columns in
the manifest and source tables. Their contents are imported as local supplied
data; they are not represented as newly verified live directories.
