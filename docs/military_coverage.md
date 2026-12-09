# Military crosswalk coverage

This report counts saved public source snapshots, including historical,
auxiliary, generalized, and reporting codes. These are not counts of currently
authorized standalone jobs or recruiting vacancies.

| Branch | Catalog codes | Codes with linked descriptions | Codes with direct feature candidates | Codes without linked descriptions |
| --- | ---: | ---: | ---: | ---: |
| Air Force | 13,586 | 3,961 | 3,947 | 9,625 |
| Army | 2,823 | 872 | 623 | 1,951 |
| Coast Guard | 317 | 41 | 41 | 276 |
| Marine Corps | 2,176 | 848 | 761 | 1,328 |
| Navy | 12,408 | 1,207 | 1,005 | 11,201 |
| Space Force | 6,925 | 17 | 17 | 6,908 |

The catalog contains **38,235 code records**,
**4,816 description records**, and
**31,780 inferred description-to-feature links**
using **279 distinct features** from the civilian catalog.
6,394 military codes have at least one direct candidate feature link.
All inferred mappings remain candidates requiring review.

The latest gap-filling pass added 540 description records: 521 Army identifier
specifications and 19 descriptions for Coast Guard numeric title aliases.
It added descriptions for 530 more code records, including 511 Army identifiers.
There are 89 new credential-name mention links to 57 existing civilian credential
features across 28 Army descriptions. These are source mentions, not proof
of certification eligibility, an equivalent military award, or a held credential.
Generic civilian credential names embedded in military course titles are excluded.

The new Army sources are the official public December 2025 Chapter 12 enlisted
SQI/ASI and Chapter 4 officer SI specifications. Future-effective/rescinded
entries and entries requiring referenced tables remain flagged. They do not
automatically supply skills to a base MOS.

**Coverage remains incomplete.** 31,289 code records still lack a linked description.
The October 2026 Navy NOOCS index was readable, but its current classification
PDF and spreadsheet downloads returned HTTP 403 during this pass. No unavailable
contents were inferred or imported. Space Force inherited codes remain unfilled
without direct branch-specific evidence.

See [sources and query instructions](military_crosswalk.md) and
[the source acquisition gaps](../sources/military/acquisition_gaps.json).

Validation: SQLite integrity passed; no foreign-key errors; 257 source
hashes reconciled; all 70 project tests passed.

## Researched skill baselines for thin codes (2026-12-03)

Before this pass, 325 active job codes got fewer than 3 skills, even after the
crosswalk and same-title fallbacks. 216 of them now carry a researched baseline
of 3–7 skills (1,272 links) in `military_researched_features`, loaded from
`src/researched_code_skills_data.py` by `python -m src.researched_code_skills`.
The military rebuild also loads it.

| Branch | Codes filled |
| --- | ---: |
| Navy | 91 |
| Air Force | 37 |
| Army | 33 |
| Space Force | 32 |
| Marine Corps | 22 |
| Coast Guard | 1 |

Each entry cites its public sources and an evidence basis:

- `official_text`: the code's own published classification text.
- `official_web`: an official service career or program page.
- `program_context`: trainee, candidate, or billet codes, mapped to the foundational skills of the field they feed. This is weaker evidence.

The app labels these skills "Typical of this job in public career sources".
They start as candidates for the user to confirm, and they never replace or
create an official description.

These codes were left empty on purpose:

- **101 status codes.** These record a status, not work: patient, prisoner, transient, holdee, disqualified, awaiting separation, unassigned, unallotted, reserved for future use, generic wounded-warrior status, and disqualification trackers.
- **8 codes with no specific duties.** No public source gives them duties: Coast Guard NAP10 and SEI10, Marine Corps 8005, 8013, 8900, and 8910, and Navy 002736 and 856A.

The Air Force enlisted record for 9S000 has a garbled imported title. It is
the Chief Master Sergeant of the Space Force identifier, and it is mapped
under that role.

## One MOS per job; skill levels chosen through responsibility (2026-12-03)

The military build now ends by merging redundant job codes
(`src/consolidate_military.py`; run it alone with `python -m src.consolidate_military`).
Within one branch and personnel category, codes are merged when they are the
same job:

- Every skill level of an Air/Space Force specialty is one MOS. 1C111, 1C131,
  1C151, 1C171, 1C191, CEM 1C100 and the generic 1C1X1 become `1C1X1 - Air
  Traffic Control`; officer 42B1/42B3*/42B4 become `42BX`. The MOS is shown
  with its full specialty code, with the skill-level digit as X.
- Directory copies (`42B1*`) and shredouts that carry no description of their
  own (61C1M ... 61C4Z repeat the 61CX text) fold into the specialty.
- A Chief Enlisted Manager code joins its specialty when exactly one specialty
  shares its first three characters.
- One rating or NEC listed under two code systems, such as Coast Guard `100`/`BM` and Navy `001307`/`AC`.

What differs between levels stays, under the one MOS. Each level's own
directory text (training and experience items about that exact AFSC, such as
"1C171 … experience is mandatory supervising") is a skill-level description,
tagged with its level in `military_description_levels`. Army skill levels 1-6
are tagged the same way.

The person's **responsibility in this role** selects the level. It is required
when an MOS is chosen and includes that level and every level below it:

| Responsibility | Air/Space Force enlisted | Officer | Army |
| --- | --- | --- | --- |
| Entry / trainee | 3-level | 1 | SL1 |
| Junior | 3-level | 2 | SL1 |
| Mid-level | 5-level | 3 | SL2 |
| Senior specialist | 7-level | 3 | SL3 |
| Team lead | 7-level | 4 | SL3 |
| Manager | 9-level | 4 | SL4 |
| Executive | CEM | 4 | SL6 |

Skills a level adds are labeled "Added for your responsibility: …". Changing
the responsibility swaps them; skills the person removed stay removed. Without
a responsibility (saved profiles, custom roles) Army levels still follow the
pay grade as before.

Job titles are simplified: ALL-CAPS directory titles are title-cased (keeping
acronyms that other titles use, such as RPA), branch suffixes and effective
dates are dropped, and title search lists each title once per branch.

These are never merged:

- Codes that share a title but carry different official descriptions, such as Army 140A/140K/140L.
- Different specialties that share a title, such as Space Force 62S0 and 63S0.
- Shredouts with descriptions of their own.
- Special duty identifiers and reporting identifiers (8xxxx/9xxxx).
- Obsolete or auxiliary code systems.

Merged code IDs are kept in `military_code_aliases`. Saved profiles still
resolve, and searching a removed code number still finds the job it was merged into.
