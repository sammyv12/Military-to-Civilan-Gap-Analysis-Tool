# JavaScript audit: Military Career Match

November 12, 2026. Requested target `app.js` resolves to `app/app.js`.
No application source was changed. This report supplements
`docs/interface-audit.md` with a deeper review of state handling.

## Implementation integrity verdict

**Fail for persistence resilience; pass for product-specific intent.** Career
aggregation, assignment ownership, and title-first entry reflect the product,
but several repeatable state transitions can lose or strand saved information.
Fix these before relying on the app to hold substantive user-test histories.

## Audit health score

| Dimension | Score | Evidence |
| --- | ---: | --- |
| Accessibility | 2/4 | Destructive rerendering loses focus; generated search-result relationships remain partial. |
| Performance | 2/4 | Every workspace interaction can reparse, serialize, and synchronously persist all profiles. |
| Theming | 3/4 | Carried forward from the preceding unchanged-page audit; semantic colors are partly literal. |
| Responsive design | 3/4 | Carried forward: inspected states fit at 320px, but many targets are below 44px. |
| Implementation integrity | 1/4 | Reproduced saved-profile replacement, stale-tab overwrite, and incomplete backup validation. |
| **Total** | **11/20** | **Acceptable band; significant work needed** |

The total describes the current app informed by this JavaScript review.
Theming and responsive scores were not independently remeasured for this
file-only request. The total is not a JavaScript quality percentage or a
WCAG certification.

## Executive summary

**10 findings: 0 P0, 4 P1, 5 P2, 1 P3.** Three P1s concern stored data and
one concerns keyboard focus. The bundled JavaScript detector returned **no
findings** with exit code 0; its pattern scan does not validate these state
transitions.

Run the isolated reproductions with:

```powershell
node docs/app-js-audit-repro.cjs
```

That harness asserts the presence of six current defects. It uses synthetic
data, fake DOM controls, and in-memory localStorage; it does not modify real
browser profiles. These are audit reproductions, not passing regressions for
desired behavior. Convert them to corrected-behavior tests when fixing the app.

## Findings by severity

### 1. [P1] Sample actions overwrite an active saved career

- **Location:** `app/app.js:1739`, `app/app.js:838`, `app/app.js:1259`,
  `app/app.js:205`; the posting sample action has the same pattern.
- **Category:** Implementation integrity.
- **Evidence:** `loadProfile` clears roles, credentials, and courses while
  retaining the active profile identity. The subsequent mode change and
  delegated click saving write the sample under that identity. The harness
  reproduced an existing saved career becoming a zero-role sample state.
- **Impact:** Trying a sample can replace the user's recorded career without
  an explicit replacement action.
- **Recommendation:** Save the existing career first, then open sample data in
  a separate unsaved demo state. Preserve the original profile and provide a
  clear way back. Cover both career and posting sample actions.
- **Standard:** Product data integrity; no WCAG claim.
- **Suggested command:** `$impeccable harden app/app.js`.

### 2. [P1] A stale tab can remove profiles saved by another tab

- **Location:** `app/app.js:190`, `app/app.js:205`, `app/app.js:258`.
- **Category:** Implementation integrity.
- **Evidence:** Storage is read on initialization, then each tab overwrites
  the complete collection from its own memory. There is no storage-event
  reconciliation, revision check, or conflict policy. Two isolated sessions
  sharing one storage object reproduced the loss of a profile created in the
  first session when the stale second session saved.
- **Impact:** Using multiple app tabs can silently erase newer profiles or
  edits, particularly during counselor-assisted work.
- **Recommendation:** Introduce explicit store revisions and a conflict policy.
  Observe external storage changes and avoid blind writes from stale sessions.
  Merge independent profile changes by ID; resolve concurrent changes to the
  same profile explicitly. Test the event timing as well as the merge rules.
- **Standard:** Product data integrity.
- **Suggested command:** `$impeccable harden app/app.js`.

### 3. [P1] Backup validation accepts records that crash rendering

- **Location:** `app/app.js:77`, `app/app.js:332`, `app/app.js:120`,
  `app/app.js:660`.
- **Category:** Implementation integrity.
- **Evidence:** Top-level Map/Set checks do not validate general or military
  credential values. A credential map containing `null` passes
  `validateBackup`, then throws when `renderCredentialList` reads its label.
  Similar nested record shapes and value ranges are not comprehensively
  checked. The import handler can persist this invalid profile before it is
  selected. Startup validation also examines the collection as a whole.
- **Impact:** A damaged backup can be accepted and stored, then make profile
  selection or startup fail. Healthy profiles can become difficult to access
  through the collection-wide recovery path.
- **Recommendation:** Validate and normalize all nested records, IDs, enums,
  number ranges, and relationships before accepting an import. Stage imports
  atomically. Isolate bad records so one damaged profile does not prevent
  access to healthy profiles. Validate link schemes before rendering imported
  source links as part of this boundary.
- **Standard:** Robust input and persisted-state validation.
- **Suggested command:** `$impeccable harden app/app.js`.

### 4. [P1] Replacing the skill list removes the focused select

- **Location:** `app/app.js:529`, `app/app.js:546`, evidence change handler
  at `app/app.js:568`.
- **Category:** Accessibility.
- **Evidence:** Changing evidence triggers `refreshSkills`, which replaces the
  list containing the active select. The preceding rendered audit confirmed
  that ArrowDown on Programming evidence changed its value and left focus on
  `BODY`. The relevant source is unchanged in this audit.
- **Impact:** Keyboard users lose their place during repeated assessments.
- **Recommendation:** Preserve control nodes or restore focus by stable
  feature/control identifiers after updates. Verify status changes, removals,
  and course additions with keyboard navigation.
- **Standard:** WCAG 2.4.3 Focus Order.
- **Suggested command:** `$impeccable harden app/app.js`.

### 5. [P2] Deleting the final profile triggers false corruption recovery

- **Location:** `app/app.js:292`, `app/app.js:332`, `app/app.js:258`.
- **Category:** Implementation integrity.
- **Evidence:** Deletion can persist an empty profile collection. Startup
  reuses `validateBackup`, which rejects empty collections. The harness
  confirmed rejection of `{version:1, active:null, profiles:[]}`.
- **Impact:** A normal user action produces an unreadable-data warning on the
  next launch and disables normal persistence until recovery is acknowledged.
- **Recommendation:** Allow valid empty local stores. Keep import-specific
  restrictions separate if an empty backup is intentionally not importable.
- **Standard:** State consistency.
- **Suggested command:** `$impeccable harden app/app.js`.

### 6. [P2] Downloading a backup omits a never-saved draft

- **Location:** `app/app.js:303`, `app/app.js:205`.
- **Category:** Implementation integrity.
- **Evidence:** Export invokes `saveActiveProfile()` without its create flag.
  A new entry has no active profile, so that call returns without capturing
  the draft. With no previously saved profiles, export produces an empty
  collection that import rejects. The harness reproduced the uncaptured
  draft and rejected export structure.
- **Impact:** Users can download a file believing it contains their current
  work, especially after being advised to download a backup when storage fails.
- **Recommendation:** Include the current draft explicitly, or require and
  complete a successful named-profile capture before exporting. Clearly state
  which saved profiles and drafts the download contains.
- **Standard:** Accurate recovery behavior and status messaging.
- **Suggested command:** `$impeccable harden app/app.js`.

### 7. [P2] Some Add actions leave a previously not-held skill unheld

- **Location:** `app/app.js:495`; general skill picker and course-add callers.
- **Category:** Implementation integrity.
- **Evidence:** The existing-item branch adds course/direct links and can raise
  proficiency, but does not apply the incoming held status. A skill with
  `status:'not_held'` remains not held after `addSelection` receives a
  self-reported version. Some callers explicitly promote status; others do not.
  The harness confirmed this inconsistent behavior.
- **Impact:** A user can explicitly add a skill or course outcome yet receive
  no held-skill credit in matching.
- **Recommendation:** Define the status transition for each Add action and
  apply it consistently. Preserve provenance and never infer proficiency from
  a plain Add. Test unknown and not-held entries across all add paths.
- **Standard:** User intent and evidence consistency.
- **Suggested command:** `$impeccable harden app/app.js`.

### 8. [P2] Global autosaving performs collection-wide synchronous work

- **Location:** `app/app.js:326`, `app/app.js:205`, `app/app.js:174`,
  `app/app.js:190`.
- **Category:** Performance.
- **Evidence:** Input, change, and click events in the workspace all schedule
  saves, including nonmutating interactions. Saving decodes all profile states
  for menu labels, performs repeated duplicate-label filtering, serializes the
  entire store, and calls synchronous localStorage. A microtask is not a debounce.
- **Impact:** Work grows with both career size and number of profiles, directly
  on the interaction thread. No browser latency or Core Web Vitals failure is
  claimed; this is a verified scaling risk.
- **Recommendation:** Track actual mutations, debounce keystrokes, cache menu
  metadata, and flush dirty data at meaningful boundaries. Benchmark realistic
  counselor-sized collections before choosing a different storage mechanism.
- **Standard:** Interaction responsiveness; no measured threshold claim.
- **Suggested command:** `$impeccable optimize app/app.js`.

### 9. [P2] Generated search controls have incomplete results semantics

- **Location:** `app/app.js:399`.
- **Category:** Accessibility.
- **Evidence:** Inputs expose `aria-expanded`, but results lack an associated
  ID and the input lacks `aria-controls`. The collection is unlabeled.
  ArrowDown only enters the first button; there is no full combobox keyboard
  model. Most visible labels are not programmatically connected by ID/for.
- **Impact:** Assistive users have less context about search results and their
  owning field. See the preceding interface audit for the specific MOS
  visible-label/accessibility-name mismatch.
- **Recommendation:** Implement either a coherent search-and-button-results
  pattern or a full combobox pattern, with associated results, state
  announcements, and matching keyboard behavior. Do not add partial listbox roles.
- **Standard:** ARIA pattern improvement; missing `aria-controls` alone is
  not asserted to prove a WCAG failure.
- **Suggested command:** `$impeccable harden app/app.js`.

### 10. [P3] The general-credentials scroll ignores reduced-motion preference

- **Location:** `app/app.js:1727`.
- **Category:** Accessibility / motion.
- **Evidence:** `scrollIntoView` always requests smooth movement, despite the
  stylesheet honoring reduced motion for reveal animations.
- **Impact:** A user asking for less motion can still receive a long animated
  scroll through their career form.
- **Recommendation:** Use instant scrolling when reduced motion is requested,
  retaining the destination and focus transfer.
- **Standard:** WCAG 2.3.3 is AAA; no AA failure is claimed for this action.
- **Suggested command:** `$impeccable polish app/app.js`.

## Asynchronous behavior and positive findings

- Search debouncing and monotonically increasing request versions reject
  superseded responses. Profile resets advance the military/skill request
  counters. Results additionally check connectivity or result versions.
  No cross-profile response corruption was reproduced in this review.
- Missing-job-skills panels check that their section is still connected before
  applying fetched results. Posting JSON is sent for scorer validation before
  replacing the visible posting.
- The new title endpoint falls back only on 404, and typed titles remain usable
  when suggestions fail. Existing tests cover this path.
- Rendering primarily uses `textContent` and native controls rather than HTML
  string interpolation. This reduces markup-injection risk for text fields.
- Stable feature-ID aggregation deduplicates shared evidence and keeps the
  highest held skill level. Existing ownership and round-trip tests pass.
- Storage-write errors are caught and surfaced. The problem is recovery and
  conflict handling, not a complete absence of error feedback.

## Test and detector results

- `node --check app/app.js`: passed.
- `node tests/test_profile_state.cjs`: passed.
- `node tests/test_title_picker.cjs`: passed.
- `node docs/app-js-audit-repro.cjs`: six defects reproduced successfully.
- Bundled detector: exit 0, empty findings array in `docs/app-js-detector.json`.

The harness deliberately isolates state logic from DOM/browser details. It
does not benchmark rendering, replace real keyboard testing, or establish
cross-browser compatibility. Focus evidence and visual-dimension scores come
from the preceding audit; no new browser session was run for this file audit.

## Systemic pattern

Persistent store mutation, UI rendering, and temporary demo/draft state share
one broad set of mutable globals. Validation stops before the nested records
that rendering assumes are well formed. Consequently, the happy path works
while collection-level transitions and recovery paths fail.

Separate those responsibilities incrementally: explicit draft/demo identity,
validated profile records, conflict-aware persistence, and focused rendering
updates. Preserve the existing product workflow while doing so.

## Recommended actions

1. **P1/P2 — `$impeccable harden app/app.js`:** protect demos and active
   profiles, handle tab conflicts, validate nested imports, preserve focus,
   fix empty-store/draft export handling, and unify Add status transitions.
2. **P2 — `$impeccable optimize app/app.js`:** benchmark and reduce global
   serialization and rerender work.
3. **P3 — `$impeccable polish app/app.js`:** finish reduced-motion behavior
   after correctness changes.

You can run these one at a time, all at once, or in any order you prefer.
Re-run `$impeccable audit app/app.js` after fixes to compare results.
