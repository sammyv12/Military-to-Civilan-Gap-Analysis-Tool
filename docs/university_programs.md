# University and program recommendations

The application now has a separate nationwide education catalog at
`storage/education.sqlite3`. It is independent of the generated O*NET/military
catalog, so rebuilding either database does not overwrite the other or browser
profiles. It contains 5,974 institutions and 267,408 reported institution / exact
subject / award-level offerings, covering degrees and academic certificates.
These are subject-and-award groupings, not individual branded course titles.

## Federal source snapshots

- [IPEDS HD2024 institution directory](https://nces.ed.gov/ipeds/datacenter/data/HD2024.zip):
  2024–25 names, addresses, ZIP codes, phone numbers, institutional websites,
  admissions links, coordinates, and operating status.
- [IPEDS C2024DEP programs offered](https://nces.ed.gov/ipeds/datacenter/data/C2024DEP.zip):
  2023–24 six-digit CIP subjects and award levels offered, including programs
  reporting zero completions. Also supplies delivery flags separately for each
  institution, subject, and award level. The downloaded dictionary identifies
  this as a provisional release.
- [CIP 2020 subjects](https://nces.ed.gov/ipeds/cipcode/Files/CIPCode2020.csv):
  2,325 six-digit subject titles and definitions. Identifiers retain leading zeros.
- [NCES/BLS CIP 2020–SOC 2018 crosswalk](https://nces.ed.gov/ipeds/cipcode/Files/CIP2020_SOC2018_Crosswalk.xlsx):
  5,723 official program-subject / occupation relationships. `NO MATCH` sentinel
  records are excluded. This crosswalk expresses educational relevance, not
  an employer requirement, accreditation, licensure, or admission eligibility.
- IPEDS [program dictionary](https://nces.ed.gov/ipeds/datacenter/data/C2024DEP_Dict.zip)
  and [institution dictionary](https://nces.ed.gov/ipeds/datacenter/data/HD2024_Dict.zip)
  are retained with the source files.

Downloaded originals live under `sources/education/`. `manifest.json` records
URLs, hashes, retrieval time, descriptions, and sizes. Source IDs and original
CSV/worksheet row numbers remain attached to institutions, subjects, links, and
offerings. `subject_aliases.json` documents a small set of project-maintained
exact field-name aliases; these aliases never create occupation links.

## Matching rules

1. Use the selected job's catalog SOC occupation, not fuzzy title keywords.
   O*NET decimal specialties use the parent six-digit SOC mapping, with that
   broader scope disclosed in the result. No occupation mapping means no
   program recommendations.
2. Join that SOC to exact six-digit CIP subjects. A nearby school or a matching
   broad two-digit CIP family does not establish subject relevance.
3. For postings, intersect those subjects with every mandatory `degree_field`
   requirement. Alternatives within one field requirement are OR; multiple
   requirements are AND. Resolve exact CIP titles, six-digit codes, or reviewed
   aliases. Unresolved names return no programs rather than broadening the search.
4. Use the posting's highest mandatory `minimum_degree`. Recommendations use
   that exact award level: a bachelor's requirement does not trigger a recommendation
   to buy a master's degree. `doctorate` includes the IPEDS research, professional,
   and other doctorate categories; professional/licensure eligibility still needs
   review. A high-school-only posting does not become a missing university degree.
5. When no degree level is stated, use the job's modal O*NET Required Level of
   Education response from either source scale (`RL` or `RQ`). Present this as
   occupational guidance, never as an employer's mandatory qualification. If it
   points to no postsecondary award, or data is unavailable, show only optional
   subject-linked short certificates for skill development. Postdoctoral training
   is not converted into a university award.
6. If the profile reports an equal or higher degree in an eligible subject,
   suppress recommendations for an additional degree. An unrelated held degree
   does not satisfy the subject check.
7. Rank location only after the subject and award-level filters. Show at most
   two nearby campus programs and three distance-deliverable programs, selecting
   distinct institutions in each group. Do not pad sparse results with unrelated
   majors or unsupported delivery formats. Additional qualifying programs appear
   under **Explore more programs in this job's subjects**.

Exact fields can be supplied in a structured posting:

```json
{
  "hard_requirements": [
    {
      "kind": "minimum_degree",
      "value": "bachelors",
      "source_reference": "Employer posting: education"
    },
    {
      "kind": "degree_field",
      "values": ["Computer Science"],
      "cip_codes": ["11.0701"],
      "source_reference": "Employer posting: accepted majors"
    }
  ]
}
```

`values` and `cip_codes` are alternatives within that field criterion; either
may be omitted, but at least one must be nonempty. Profile JSON may optionally
record `education.cip_code`. The existing posting qualification checklist
continues to check reported names/codes conservatively; an unresolved name
against a CIP-only requirement remains unknown, not missing. Program suggestion
matching does not silently change posting qualification scores.

## Location and delivery limits

For ZIPs found among institutions or career-center coordinates, the app estimates
the ZIP location from those records and uses straight-line distance with a
100-mile campus search radius. This is not an official ZIP centroid or travel
distance. If no exact ZIP coordinates exist, campus results must share the same
three-digit ZIP region and are labeled as approximate; numeric ZIP differences
are never used as distances. Online results are nationwide, with proximity used
only to rank otherwise eligible options. Confirm state authorization with schools.

IPEDS `...DE > 0` means all programs in that exact subject and award group were
reported entirely distance-deliverable. `...DES > 0` means at least one program
was. Both are eligible for online exploration and retain the distinction.
Only `none` is used for nearby campus candidates; these programs require on-site
coursework and may include hybrid delivery. The institution's directory address
does not establish the actual teaching location; confirm it with admissions.
Unknown delivery is excluded from both groups.

Institution links lead to admissions or the school website. IPEDS does not
supply individual branded program-catalog URLs, admissions staff email, current
enrollment availability, fees, or state licensure acceptance. Contact phone and
source dates are displayed; confirm the exact program with admissions. Closed,
merged, or non-public-admission institutions in the directory snapshot are
excluded. Snapshot status cannot establish whether a school remains open today.

Existing job-center contacts and external course/certification/job search tools
remain under **Career contacts and additional searches**, separate from the
subject-filtered university recommendations. The selected gap guides those
searches; university subjects come from the occupation and degree requirements.

## Full directory search

**Explore more options** on each recommendation section opens `/directory` in a
new tab. It carries the current ZIP and optional occupation subject filter,
without carrying profile data. Turn off **Limit school programs to this job's
subjects** or use **Clear all filters** to explore the entire catalog.

Search by school/issuer name, program/subject/certification text, program type
(degrees, school certificates, or professional certifications), degree level,
ZIP, ZIP region, delivery, and degree-granting institution status. A blank ZIP
searches nationwide. Exact ZIP matches the first five digits; region mode uses
the first three digits and does not imply a radius or distance.

Results include academic offerings from `education.sqlite3` and professional
certifications from `matching.sqlite3`, sorted consistently by school/issuer,
subject, award, and stable record ID. The server counts all matching records and
returns exactly 10 per page except the last page. Previous/Next actions retain
the applied search; submitting new filters returns to page one. The URL retains
the query and page for reloads and bookmarks. No local profile data is changed.

Professional certification records do not have normalized ZIP, subject
crosswalk, institution-type, degree-level, or delivery fields. Applying those
filters excludes those records rather than fabricating locations, degree
equivalences, or online availability. Clear the filters to search that entire
directory. School program and credential website links open provider sites.

The lookup route is `/api/directory`; it accepts `school`, `q`, `type`, `degree`,
`zip`, `zip_scope`, `delivery`, `school_type`, `soc`, and one-based `page` query
parameters. Page size is fixed at 10. The catalog is attached read-only and the
search does not write either database.

## Rebuild and refresh

```powershell
# Rebuild offline from the retained snapshots and manifest.
python -m src.build_education

# Refresh these explicitly versioned public snapshots, then rebuild.
python -m src.build_education --download

# Focused verification.
python -m unittest tests.test_education tests.test_recommendations -v
```

The builder verifies source hashes, foreign keys, and SQLite integrity, then
replaces the existing database only after a successful build. The report is
`storage/education.report.json`. `--download` refreshes the pinned 2024 files;
moving to a newer survey requires updating source versions and reviewing the
dictionary and matching assumptions. Files under `sources/education/` are
excluded from the base O*NET XLSX import.
