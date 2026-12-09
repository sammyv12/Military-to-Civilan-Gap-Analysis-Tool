# Project decisions and backlog

## Deferred: skills box for military occupations without descriptions

Requested 2026-11-09. Implement after the matching algorithm foundation.

When a selected military occupation lacks a usable description, open a
searchable, selectable skills box populated with suggestions from occupations
in similar functional categories and comparable rank/responsibility bands
across all branches. Also allow manual skill search and entry.

Acceptance criteria:

- Base similarity on documented duties, occupational families, equipment,
  training, and responsibility. Pay grade alone cannot establish equivalence
  between branches or imply supervisory/planner experience.
- Show the source occupation, branch, rank evidence, description citation,
  similarity reason, and uncertainty for each suggestion.
- Separate operator, planner, instructor, specialist, and leadership duties.
  Never infer that every higher-ranking member performed every senior duty.
- Suggestions start unchecked. The user confirms applicable skills and can
  rate proficiency, record assignments, and attach evidence. Unconfirmed
  suggestions never enter the matching profile as possessed skills.
- Preserve suggestions separately from confirmed profile data and from the
  authoritative military code catalog. Do not give a description-less code a
  fabricated official description.
- If comparable evidence is missing, offer manual skill selection and explain
  the coverage gap. Include cross-branch cases in later evaluation.

## Current: explainable career matching

Build and evaluate weighted matching from stable dropdown feature IDs, plus
target-career comparison using the same scorer. Keep unassessed evidence,
confirmed gaps, preferences, and explicit qualification checks distinct.
Research and initial implementation: `matching_algorithm.md`.
