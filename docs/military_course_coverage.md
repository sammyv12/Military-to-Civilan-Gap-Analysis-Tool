# Public military course coverage

The course catalog includes 1,619 entries and references across the six
services and joint training, with 61 named providers or training sites.
The 330 entries with documented skill candidates have 790 links to catalog
features.

| Publishing or referencing service | Entries | Entries with skill candidates |
| --- | ---: | ---: |
| Air Force | 311 | 157 |
| Army | 222 | 16 |
| Coast Guard | 78 | 72 |
| Joint | 15 | 12 |
| Marine Corps | 76 | 9 |
| Navy | 892 | 44 |
| Space Force | 25 | 20 |

The Navy count includes 827 course identification numbers (CINs) whose
public references identify the course and associated Navy Enlisted
Classification (NEC). The Navy’s detailed CANTRAC catalog requires a CAC.
Army and Marine Corps qualification manuals also identify courses whose
school or curriculum is unavailable in the public entry. These entries
remain searchable by the published name or identifier, with skill mappings
pending. A service can reference a course taught by another service.
[Navy course catalog access](https://www.netc.navy.mil/Commands/Center-for-Service-Support/Courses/)

The import uses official training catalogs, public school pages, and existing
recruiting and qualification snapshots. Catalog editions are displayed so
graduates can distinguish historical entries from newer listings.

| Collection | Imported material |
| --- | --- |
| [Air University AY 2024–25 catalog](https://www.airuniversity.af.edu/Portals/10/Registrar/catalogs/AY24-25-Catalog.pdf) | Named course descriptions and codes, alongside technical training references from saved Air Force recruiting records |
| [Army Signal Corps institutional training](https://rdl.train.army.mil/catalog-ws/view/100.ATSC/A07A1C7B-4A2D-46A0-A910-5DE9C06B0C9D-1531918810765/tc6_02x1.pdf) | Signal School courses, other public Army school listings, and named course references from MOS and skill identifier manuals |
| [Coast Guard International Training Handbook 2026](https://www.dco.uscg.mil/Portals/9/CG-DCO-I/Docs/ITH.pdf) | MASL codes, resident and mobile training descriptions, plus additional rating training from official recruiting pages |
| [Defense Information School prospectus](https://www.dinfos.dma.mil/Portals/66/Documents/Registrar/DINFOS%20Prospectus%20-%20FY21%20May%2020.pdf?ver=oLeednUm1eBFlpPcynwEPg%3D%3D) | Joint communication, media, and public affairs courses from the FY2021 archive |
| [Marine Corps Mountain Warfare Training Center catalog](https://www.29palms.marines.mil/Portals/173/Docs/S3/Academics/MWTC%20Formal%20School%20Course%20Catalog%20FY2015%20JUN24.pdf) | FY2015 archived course details and identifiers, plus course references from the FY2027 MOS manual and public school pages |
| [Navy enlisted classifications](https://www.mynavyhr.navy.mil/Portals/55/Reference/NEOCS/Vol2/Entire_NEOCS_Vol_II_Apr_25.pdf) | April 2025 CIN references, supplemented by named training stages from official Navy career pages, public Naval Justice School listings, and the FY2026 Navy public health course brochure |
| [National Security Space Institute AY 2025](https://nssi.spaceforce.mil/section/nav-home/courses/files/NSSI_Course_Catalog_2025_v2.0.7_compressed.pdf?v1=) | Published space education course names, abbreviations, and course descriptions |

Skill links use the course's own documented curriculum. Each link carries a
supporting excerpt or a reviewed outcome summary and points to the course
source. Users confirm individual skills before they contribute to a match.
Course references alone establish neither skill possession nor a credential.

The app filters courses to the selected military branch by default. The
Course branch selector supports any other service, Joint training, or All
branches. Changing this filter preserves courses already selected.
For an unmapped course, users can browse skill categories or search the
skill database and attach skills they learned to that course in their
profile. These additions are labeled self-reported, contribute through the
existing skill matching flow, and can be unlinked. Removing a course removes
its skill attribution; independently selected skills and skills backed by
another completed course remain. User additions do not change the shared
source-backed course catalog.

The November 10, 2026 audit checked all 1,619 imported entries and all 790
skill links against the source files, catalog feature IDs, and stored
evidence. There were no dangling foreign keys, stale course IDs, duplicate
source IDs, or differences between the database and import files.
The audit tightened mappings that confused policy drafting with technical
drawing, surgical strikes with medicine, faculty supervision with learner
supervision skills, or merely mentioning software with using computers.
It also removed adjacent program text and elective transfer policies from
skill evidence, restored a Navy diving course's curriculum bullets, and
added specific supported concepts including orbital mechanics, joint
planning, and management theory.

Coverage remains incomplete: 71 course descriptions still need additional
mapping review against the civilian taxonomy, and 1,218 references lack
sufficient public curriculum detail (including generic elective policies).
An unmapped course does not imply that it teaches no useful skills. A
mapped course's candidates are not an exhaustive syllabus or proof that a
graduate holds those skills. All 827 identifier-only Navy references remain
unmapped until course-specific public evidence is available.

The reproducible [audit summary](military_course_audit.json) and
[course-by-course review queue](military_course_review.csv) record every
entry, its mapping status, linked skills, evidence, and source. This is an
integrity and conservative mapping review of the saved public sources;
it does not certify that every public course or curriculum has been found.

The original reviewed records remain in `sources/military/courses.json`.
The expanded catalog is `sources/military/courses_public.json`. Regenerate it
from the saved source snapshots and reviewed supplements, then import it
into the existing database:

```powershell
python -m src.build_course_catalog
python -m src.military_courses
python -m src.audit_courses
```
