# Military Career Match: interface audit

Date: November 12, 2026. Target: `app/index.html`, its stylesheet, and its
JavaScript-driven form states. This is a technical audit; no application code
was changed.

## Implementation integrity verdict

**Pass for product-specific coherence; reliability fixes are needed before
broader user testing.** The implementation expresses the actual product:
job-first military history, MOS corrections, per-job qualifications, general
credentials last, local profiles, and deduplicated skills. The main weaknesses
are state transitions and accessibility, rather than generic visual styling.

## Audit health score

| Dimension | Score | Key finding |
| --- | ---: | --- |
| Accessibility | 2/4 | A skill-status change removes the focused control; input contrast and MOS labeling also need work. |
| Performance | 3/4 | Lean assets, but ordinary clicks and keystrokes synchronously serialize all saved profiles. |
| Theming | 3/4 | Coherent dark theme with useful tokens; several control and state colors remain literal values. |
| Responsive design | 3/4 | Checked states fit at 320px; common controls are smaller than the 44px touch comfort target. |
| Implementation integrity | 2/4 | Loading sample data can overwrite an active saved profile; an empty profile store fails validation. |
| **Total** | **13/20** | **Acceptable: significant work needed** |

These are scoped audit scores, not WCAG certification or performance benchmarks.

## Executive summary

Ten findings: **0 P0, 4 P1, 4 P2, 2 P3**.

Prioritize preserving saved user data, keeping keyboard focus through edits,
fixing input contrast, and aligning the MOS field's visible and accessible
names. The recent dropdown layout fix works in the inspected mobile state:
the menu stays in document flow and does not cover the following rank field.

## Scope and evidence

- Bundled detector rendered the initial page at **1280×800** and **390×844**
  in Chromium. Desktop produced no findings. Mobile produced one advisory
  about a final single-word line in the introductory hint.
- An isolated in-app browser tab exercised sample results and the military
  title-first flow, including a typed title and an expanded `00G` search.
- Narrow-screen inspection used a **320×844 emulated viewport**, not a
  physical device. Both sample and military-entry states had document
  `scrollWidth` of 305px within the 320px viewport, with no page-level
  horizontal overflow observed.
- Keyboard ArrowDown on the Programming evidence select changed its value
  and left `document.activeElement` at `BODY`.
- In the mobile military-entry state, the open MOS menu measured about
  **101px tall**, used `position: static`, and had a 190px maximum height.
- DOM inspection supplied actual input, border, and placeholder colors.
  Contrast ratios below were calculated from those sRGB values.
- Both existing JavaScript check suites passed. They do not cover all of the
  issues below, especially real browser focus and active-profile sample loading.
- Source inspection traced profile persistence and rendering behavior.
  Source detector diagnostics are retained, but that invocation returned exit
  code 1 without an explanation; it is not treated as a successful complete
  static scan. The rendered detector runs exited successfully.
- No physical touch gestures, screen-reader session, browser zoom matrix,
  large-profile latency benchmark, or cross-browser validation was performed.
- The existing local server was used; historical title-endpoint compatibility
  was exercised through the app's fallback. This was not validation of a freshly
  restarted server process.

Raw detector output: `audit-desktop-detector.json`,
`audit-mobile-detector.json`, and `audit-source-detector.json` in this directory.

## Detailed findings

### 1. [P1] Sample loading can replace an active saved career

- **Location:** `app/app.js:1739`, `app/app.js:838`, `app/app.js:1259`,
  `app/app.js:205`.
- **Category:** Implementation integrity.
- **Evidence:** The sample handler calls `loadProfile(setup.sample)` without
  detaching the active saved-profile ID. `loadProfile` clears career roles,
  courses, and credentials. `showMode` and the delegated click handler then
  save that replacement state to the active profile. The entered name survives.
  This is a source-traced finding; no real saved user profile was overwritten
  during this audit.
- **Impact:** A counselor or veteran trying a demonstration can lose a saved
  career history through an apparently harmless action.
- **Recommendation:** Preserve the active profile and load sample data as an
  explicitly separate, unsaved demonstration. Add a regression covering an
  already-saved career before sample loading.
- **Standard:** Product data-integrity requirement; no WCAG claim.
- **Suggested command:** `$impeccable harden app/index.html`.

### 2. [P1] Editing skill evidence drops keyboard focus

- **Location:** `app/app.js:568`, `app/app.js:529`, `app/app.js:546`.
- **Category:** Accessibility.
- **Evidence:** A select change calls `refreshSkills`, which replaces the
  entire skills list, including the active select. Browser testing confirmed
  focus moved to `BODY` after changing Programming evidence with ArrowDown.
  Other render functions use the same replacement pattern.
- **Impact:** Keyboard and assistive-technology users lose their place while
  assessing several skills. Subsequent navigation no longer proceeds from
  the control they were editing.
- **Recommendation:** Update affected content in place or restore focus to
  the replacement control using the stable feature ID and control type.
  Verify adding, removing, and changing skills with keyboard-only navigation.
- **Standard:** WCAG 2.4.3 Focus Order; preserve a meaningful focus sequence.
- **Suggested command:** `$impeccable harden app/index.html`.

### 3. [P1] Placeholder text and input boundaries have insufficient contrast

- **Location:** `app/styles.css:48`, `app/styles.css:50`; generated picker inputs.
- **Category:** Accessibility.
- **Evidence:** The rendered input background was `#1b2025`, placeholder
  text was `#757575`, and border was `#46515a`. Placeholder contrast was
  **3.56:1**, below 4.5:1 for normal text. Border contrast was **2.02:1**
  against the input interior and **2.21:1** against the `#14171b` card.
  The input fill itself provides little separation from the card.
- **Impact:** Search hints and unfocused input boundaries are harder to
  distinguish, especially for people with low vision.
- **Recommendation:** Define explicit placeholder and control-border tokens
  meeting 4.5:1 text and 3:1 boundary contrast in normal, hover, and focus states.
- **Standard:** WCAG 1.4.3 Contrast (Minimum), 1.4.11 Non-text Contrast.
- **Suggested command:** `$impeccable harden app/index.html`.

### 4. [P1] MOS accessible name differs from its visible label

- **Location:** `app/index.html:57`, `app/app.js:399`, MOS picker initialization.
- **Category:** Accessibility.
- **Evidence:** The visible label is “MOS / military occupation for this job
  (optional)” while the accessibility tree names the field “Search military
  code or title.” The label has no `for`, and the generated input has no
  corresponding ID. Other picker labels use the same unassociated pattern,
  although some accessible names do contain their visible label's wording.
- **Impact:** A speech user referring to the displayed MOS label may not find
  the field; clicking the label does not provide the usual associated-input
  behavior.
- **Recommendation:** Give each generated input a stable ID, associate its
  visible label, and keep the visible label in the accessible name. Treat
  example/search instructions as descriptions or placeholders.
- **Standard:** WCAG 2.5.3 Label in Name, 1.3.1 Info and Relationships.
- **Suggested command:** `$impeccable harden app/index.html`.

### 5. [P2] Deleting the final profile creates a store rejected on reopening

- **Location:** `app/app.js:292`, `app/app.js:332`, `app/app.js:258`.
- **Category:** Implementation integrity.
- **Evidence:** Deleting the final profile persists `{profiles: [], active:
  null}`. `validateBackup`, reused for local-store loading, rejects an empty
  profiles array. The next startup enters unreadable-storage recovery for a
  valid user action.
- **Impact:** A user who intentionally removed all profiles sees a misleading
  recovery error and cannot resume ordinary saving without the recovery path.
- **Recommendation:** Validate a local empty store as valid. Separate local
  state validation from import rules if empty backups should remain disallowed.
- **Standard:** Product state-consistency requirement.
- **Suggested command:** `$impeccable harden app/index.html`.

### 6. [P2] Ordinary interactions rewrite and reparse every saved profile

- **Location:** `app/app.js:326`, `app/app.js:205`, `app/app.js:174`,
  `app/app.js:190`.
- **Category:** Performance.
- **Evidence:** Every input, change, and click in the workspace schedules
  saving, including dropdown browsing and disclosure toggles. Saving captures
  the active career, decodes every saved profile to build menu labels, performs
  repeated label filtering, serializes the complete store, and synchronously
  writes localStorage. A microtask delays this work but does not debounce it.
- **Impact:** Large career histories and multiple counselor-managed profiles
  increase main-thread work while typing. The actual latency threshold was
  not benchmarked; this is a verified scaling risk, not a measured slowdown.
- **Recommendation:** Save only mutations, debounce input changes, cache profile
  display metadata, and flush dirty data on explicit save or page exit. Benchmark
  realistic large histories before changing the persistence architecture.
- **Standard:** No claimed Core Web Vitals failure.
- **Suggested command:** `$impeccable optimize app/app.js`.

### 7. [P2] Common controls are below the 44px touch comfort target

- **Location:** `app/styles.css:53`, `app/styles.css:63`, `app/styles.css:76`,
  summary styling.
- **Category:** Responsive design.
- **Evidence:** Standard buttons measured about **37.3px** high, text buttons
  about **27.3px**, and some one-line disclosure summaries about **21.3px**.
  This is especially relevant to a long form with repeated add/remove actions.
- **Impact:** Small targets make precise selection harder on touchscreens.
- **Recommendation:** Provide a 44px minimum interactive area for primary form
  controls and disclosures; keep compact text visually compact with padding.
- **Standard:** 44×44px corresponds to WCAG 2.5.5 Target Size (Enhanced), AAA.
  This audit does **not** claim all these controls violate the AA 24px rule:
  applicable spacing and native-control exceptions must be checked individually.
- **Suggested command:** `$impeccable adapt app/index.html`.

### 8. [P2] Search suggestions lack an explicit input-to-results relationship

- **Location:** `app/app.js:399`.
- **Category:** Accessibility.
- **Evidence:** The input exposes `aria-expanded`, but the displayed suggestions
  have no ID, the input has no `aria-controls`, and results are an unlabeled
  collection of buttons. Keyboard support provides entry to the first result,
  but not a complete advertised combobox navigation model.
- **Impact:** Assistive users receive less information about which results
  belong to which search, especially when multiple skill pickers are present.
- **Recommendation:** Choose a consistent accessible search-results or combobox
  pattern. Associate the results container, announce loading/results, and make
  keyboard behavior match that pattern. Retain normal button semantics if using
  a simple search-and-results model instead of adding partial listbox roles.
- **Standard:** ARIA interaction-pattern improvement; the missing attribute
  alone is not asserted to establish a WCAG failure.
- **Suggested command:** `$impeccable harden app/index.html`.

### 9. [P3] Semantic colors are partly hard-coded

- **Location:** `app/styles.css:19`, `app/styles.css:48`, `app/styles.css:55`,
  `app/styles.css:98`, `app/styles.css:115`; logo path in `app/index.html:16`.
- **Category:** Theming.
- **Evidence:** Useful surface/text/accent tokens coexist with literal input
  borders, button foreground, error/warning colors, and progress-track colors.
- **Impact:** Future contrast corrections or state changes require editing
  scattered values and can diverge between equivalent components.
- **Recommendation:** Consolidate semantic control, error, warning, and progress
  tokens while preserving the existing dark identity. A light theme is not a
  confirmed requirement and is not treated as missing functionality.
- **Suggested command:** `$impeccable polish app/index.html`.

### 10. [P3] One smooth-scroll action ignores reduced-motion preference

- **Location:** `app/app.js:1727`, `app/styles.css:42`.
- **Category:** Accessibility / motion.
- **Evidence:** The CSS correctly disables reveal animation for reduced motion,
  but “Finished military career” always requests smooth scrolling in JavaScript.
- **Impact:** Users who requested less motion still receive a potentially long
  animated movement through the form.
- **Recommendation:** Select instant scrolling for reduced-motion users while
  preserving the destination and focus transfer.
- **Standard:** WCAG 2.3.3 Animation from Interactions is AAA; no AA failure is
  claimed for this isolated action.
- **Suggested command:** `$impeccable polish app/index.html`.

## Detector interpretation and false positives

- **Overused font:** Source diagnostics flag Inter. The app does not download
  Inter, and uses Segoe UI/system fallbacks. Familiar sans typography is
  appropriate for this task-oriented form. This is not a technical defect.
- **Flat type hierarchy:** Source diagnostics describe a 1.20 ratio among
  body/h3/h2 sizes but omit the substantially larger h1. A compact product
  scale is intentional here; no failure is assigned from that rule.
- **Mobile straggler:** A one-word final line in introductory copy is an
  advisory, not an accessibility, integrity, or responsive-layout failure.
- Rendered detector silence on the initial page does not cover interactive
  states, data replacement, or actual keyboard focus behavior.

## Patterns and strengths to preserve

The systemic risks are broad subtree replacement, undifferentiated global
autosaving, partial semantics on generated controls, and scattered state
colors. Fix these shared mechanisms instead of patching each picker or skill.

Maintain these existing strengths:

- Product-specific career ordering and explicit military/general ownership.
- Native selects, real buttons, visible focus outlines, and labeled skill
  evidence/proficiency controls.
- Strong primary/muted text contrast: muted text on the card is **8.55:1**,
  and the accent is **12.78:1**.
- Dropdowns participate in layout, wrap long names, and scroll internally.
- Reduced-motion CSS preserves the revealed content without animating it.
- Lean local assets: JavaScript about **74KB**, HTML **11KB**, CSS **7KB**,
  with no external font downloads or raster-image payload on this screen.
- Versioned local records, backup import validation, storage-error messaging,
  and meaningful regression tests.

## Recommended sequence

1. **P1/P2 — `$impeccable harden app/index.html`:** protect active profiles
   from sample replacement, preserve focus, fix input contrast and label
   associations, and handle an empty profile store correctly.
2. **P2 — `$impeccable adapt app/index.html`:** enlarge touch areas and test
   filled histories, long credential names, and real touch scrolling.
3. **P2 — `$impeccable optimize app/app.js`:** measure and reduce profile-save
   and rerender work during typing and menu browsing.
4. **P3 — `$impeccable polish app/index.html`:** consolidate semantic colors
   and respect reduced motion in the final-step scroll.

These commands can be run one at a time, all at once, or in any preferred
order. Re-run `$impeccable audit app/index.html` after fixes to compare results.
