# Military Career Match

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Military service members and veterans exploring civilian careers, and career
counselors helping them, have equal priority. Support both personal use and
working through a person's career history together. Multiple saved profiles
must remain distinct even when names are identical.

## Product Purpose

Help people record the experience gained throughout a military career and
explore relevant civilian occupations, then find schools, programs, and
certifications that close the qualification gaps. The current goal is a
capstone demonstration and user testing, not a confirmed public-release
commitment. Success means users can record their actual work, understand what
evidence contributes to a match, see realistic training options for gaps, and
save and revisit their career plans locally.

## Positioning

Represent the person's actual jobs and reviewed skills rather than assuming
that an MOS or rank alone proves competence. An MOS supplies a starting set of
its most important skills; the person removes what they did not do and adds
what they did. Combine experience across jobs,
counting each skill once at its highest reported proficiency. Keep military
experience tied to its assignment, then add general education and civilian
credentials to the overall profile.

## Operating Context

The existing application uses HTML, CSS, and JavaScript with a Python local
HTTP server and a generated SQLite catalog. Start it with
`Launch Career Match.cmd` on Windows or `python -m src.app --open`.
The default address is `http://127.0.0.1:8766/`.

Record name and branch, then job title, MOS, and rank held in that job. Search
catalog titles or type a title and select Next. MOS and rank are optional
context. Choosing an MOS attaches its most important linked skills to that
job; the person removes any that do not apply and adds others. A different MOS, including an assignment code such as 00G, does not
require a new school or course entry. Allow corrections without erasing the
held title or confirmed experience.

For each job, record skills, military certificates and qualifications, and
completed military schools and courses. Repeat for additional jobs, or let one
job represent the entire military career. Add general credentials, including
CompTIA certifications and bachelor's degrees, at the end.

Discover civilian careers, compare up to four occupations, or check a
structured posting. Save selected career matches with the profile.

For qualification gaps, enter a ZIP code to see nearby campus programs and
online programs whose subjects link to the occupation, narrowed by a posting's
degree level and accepted fields. A separate school and certification
directory lets people browse the whole education catalog by school or issuer,
subject, program type, degree, location, delivery, and school type.

## Capabilities and Constraints

- Save to profile appears at the end of the form. Use the entered name without
  a separate profile-creation or profile-naming step.
- After the first save, changes persist automatically in the current browser.
  Profiles, career histories, chosen matches, and entered credentials stay
  separate. Distinguish same-name profiles with MOS and job-title context.
- Local browser storage is device-, browser-, and origin-specific. Download
  and import JSON backups for durable copies or transfers. The current app
  does not provide account-based or cloud synchronization.
- Military skills, certificates, qualifications, and training belong to the
  job being edited. Shared courses retain separate job associations. Removing
  one job's training must preserve other jobs' evidence.
- Aggregate matching selections by stable catalog feature ID. Count duplicates
  once and use the highest held proficiency, not a sum of job contributions.
  An unknown or not-held entry in another job must not erase held evidence.
- General degrees and civilian certifications apply across the profile.
  Named military qualifications without a catalog link are history records,
  not invented scoring inputs.
- Choosing an MOS auto-attaches its most important linked skills to that job.
  Each can be removed, a removed skill is not re-attached for that job, and
  the person can add skills the MOS did not supply. Never automatically award
  degrees, certificates, or years of experience from a military title, MOS,
  rank, or course selection.
- Education and certification recommendations are core features. Program
  subjects must have an exact CIP-to-occupation crosswalk link; unrelated
  majors never fill empty slots. The education catalog is a dated federal
  snapshot kept separate from the career catalog and profiles. It shows
  educational relevance, not employer requirements, accreditation, licensure,
  or admission eligibility; people confirm availability with the school.
  Directory filters never change the profile or its recommendations.
- Occupation relevance and posting qualification checks are different outputs.
  The matching model is experimental and has not been validated as a predictor
  of hiring, performance, or career satisfaction.
- Public deployment, user accounts, collaboration between devices, and formal
  counselor permissions remain undecided.

## Brand Commitments

The user-selected product name is **Military Career Match**. The user requested
a VA-inspired navy-and-white interface with readable typography and familiar
controls, while retaining the app's independent identity. The new geometric
logo traces a stepped path from a starting point to a forward/upward arrow,
representing the transition from military service to a civilian career. It
also appears in the browser icon. The welcome section and the existing career
form remain on the same page, as explicitly confirmed by the user. Preserve
the established name and identity during scoped refinements unless a change
is requested; never imply that this independent capstone is an official VA service.
Use plain, explicit labels for what was earned in military service versus
general education and civilian credentials.

## Evidence on Hand

- `README.md` documents the runnable prototype and its current workflow.
- `storage/matching.sqlite3` is the generated catalog; preserve provenance and
  keep user profiles separate from catalog rebuilds.
- Original O*NET workbooks, public military sources under `sources/military/`,
  and course-coverage documentation support catalog records. Source coverage
  is incomplete; catalog inclusion is not proof of individual qualifications.
- `storage/education.sqlite3` is the separate education catalog, built from
  IPEDS and NCES sources under `sources/education/`; coverage, matching rules,
  and rebuild steps are in `docs/university_programs.md`.
- `docs/matching_algorithm.md` explains experimental weights, interpretation,
  and limitations. Research provenance does not establish model validation.
- `examples/` contains demonstration profiles and a fictional job posting.
  Do not present these as real users, employers, or hiring outcomes.
- Python and JavaScript tests cover catalog behavior, matching, profile
  persistence, career aggregation, title entry, and assignment corrections.

## Product Principles

1. Preserve the person's actual career history and the source of each claim.
2. Let people correct titles, MOS, and rank without losing confirmed work.
3. Match on combined evidence without inflating duplicate skills.
4. Make military-to-civilian translation understandable to both individuals
   and counselors; explain the basis and limits of results and of training
   recommendations.
5. Keep local saving and profile recovery straightforward.

## Open Decisions

No product-specific accessibility standard, supported-browser policy, formal
user-testing protocol, or public-release plan has been confirmed. Do not
claim certification, compliance, or validated employment outcomes.
