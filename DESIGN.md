---
name: Military Career Match
description: Readable public-service visual language for military-to-civilian career exploration.
colors:
  navy: "#112e51"
  accent: "#005ea2"
  accent-hover: "#004b82"
  pale: "#e8f1f8"
  gold: "#f4c145"
  ink: "#1b2938"
  muted: "#47566a"
  line: "#c4cdd7"
  page: "#f5f7f9"
  surface: "#ffffff"
  field: "#ffffff"
  border: "#64748b"
  error: "#b50909"
  success: "#24613b"
  warning: "#775413"
  focus: "#9c4300"
  guide-muted: "#354d66"
  guide-rule: "#a7bacb"
  track: "#dce5ee"
  disabled-fill: "#e4e8ec"
  disabled-line: "#b5c0cb"
  disabled-text: "#516172"
  scrollbar-thumb: "#7b8c9e"
  scrollbar-track: "#edf1f5"
typography:
  display:
    fontFamily: '"Public Sans", "Segoe UI", sans-serif'
    fontSize: "2.65rem"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-.025em"
  headline:
    fontFamily: '"Public Sans", "Segoe UI", sans-serif'
    fontSize: "1.55rem"
    fontWeight: 700
    lineHeight: 1.25
  lead:
    fontFamily: '"Public Sans", "Segoe UI", sans-serif'
    fontSize: "1.2rem"
    fontWeight: 400
    lineHeight: 1.5
  title:
    fontFamily: '"Public Sans", "Segoe UI", sans-serif'
    fontSize: "1.08rem"
    fontWeight: 700
    lineHeight: 1.25
  body:
    fontFamily: '"Public Sans", "Segoe UI", sans-serif'
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: '"Public Sans", "Segoe UI", sans-serif'
    fontSize: ".94rem"
    fontWeight: 700
    lineHeight: 1.4
  small:
    fontFamily: '"Public Sans", "Segoe UI", sans-serif'
    fontSize: ".88rem"
    fontWeight: 400
    lineHeight: 1.6
rounded:
  control: "4px"
  card: "12px"
spacing:
  compact: "8px"
  inline: "12px"
  section: "24px"
  card: "28px"
  welcome: "44px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "11px 16px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.accent}"
    rounded: "{rounded.control}"
    padding: "11px 16px"
  button-text:
    backgroundColor: "transparent"
    textColor: "{colors.accent}"
    padding: "10px 6px"
  input:
    backgroundColor: "{colors.field}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "10px 12px"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.card}"
    padding: "28px"
  navigation:
    backgroundColor: "{colors.navy}"
    textColor: "{colors.surface}"
  pill:
    backgroundColor: "{colors.pale}"
    textColor: "{colors.navy}"
    rounded: "{rounded.control}"
    padding: "6px 9px"
  primary-link:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.surface}"
    rounded: "{rounded.control}"
    padding: "12px 20px"
---

# Design System: Military Career Match

## Overview

**Creative North Star: "A welcoming career-preparation guide"**

The user-approved VA-inspired direction uses a navy masthead, white work surfaces, pale-blue guidance and familiar controls. Readable type and clear grouping support service members, Veterans and counselors working through career evidence.

The stepped route from a gold starting dot to a forward/upward arrow is this product's authored geometric identity. Military Career Match is an independent capstone prototype; VA inspiration must never imply official affiliation. The implementation uses inline SVG and locally hosted fonts, with no photography or external visual assets requested at runtime.

**Key Characteristics:**
- Readable public-service typography.
- Familiar, clearly labeled controls.
- Flat surfaces with restrained borders and tonal grouping.
- A geometric career-transition mark.

## Colors

### Primary

Navy anchors the masthead, headings and active actions. Action blue identifies links and primary controls; its deeper variant supplies hover feedback. Pale blue groups guidance, selected tabs and supporting tags.

### Secondary

Gold marks the logo's starting point and keyboard focus in the navy masthead. Error red, success green and warning brown distinguish evidence states alongside text.

### Neutral

Ink carries body copy; muted slate carries hints and status text. White surfaces and fields sit on a light page background. Fine rules separate sections; the stronger border color defines editable fields. Warm brown outlines keyboard focus outside the masthead. On the pale-blue welcome guide, secondary text uses the blue-tinted guide-muted tone and the dividing rule uses guide-rule. Disabled controls use the disabled fill, line and text trio; progress bars sit on the track tone; scrollbars use the scrollbar thumb and track tones.

## Typography

Public Sans serves display, body and labels, with Segoe UI and sans-serif fallbacks. Regular and Bold WOFF2 files in `app/fonts/` load locally with `font-display: swap`, supporting offline use without a font-service request. `app/fonts/LICENSE.md` carries the Public Sans/Libre Franklin SIL Open Font License 1.1 and GSA modification notices; retain that license when distributing the font files.

The frontmatter records seven type roles, exposed in `app/styles.css` as `--text-*` custom properties: display, headline, lead, title, body, label and small. Every font size uses one of them. Lead serves the welcome introduction, the brand name and the welcome guide's heading; title serves all h3/h4 headings; label serves field labels, buttons, navigation and result text; small serves hints, statuses, notes, pills, metric labels and the footer. Form fields use the body size so text stays at 17px, above iOS Safari's 16px focus-zoom threshold. Body paragraphs use a maximum measure of 72ch; welcome copy narrows to 49ch. At the mobile breakpoint the main headline becomes 2.1rem, and the brand and welcome introduction drop to the title size. The posting textarea uses Consolas with a monospace fallback.

## Layout

The centered main container is 1232px including 24px side padding. Guidance uses a two-column grid with a dividing rule. The working grid places a 350–440px profile column beside flexible results with a 28px gap; when results are hidden, the profile area caps at 780px.

At 980px and below, guidance padding and gaps tighten, and the profile column becomes 310–390px. At 760px and below, guidance and workspace stack in reading order, main side padding becomes 16px, cards use 22px padding, and the main welcome action spans the available width. Flexible action rows and wrapping labels accommodate long content. Picker menus remain in document flow with bounded vertical scrolling.

## Elevation & Depth

There are no box shadows. Background tones, thin borders, section rules and whitespace establish grouping. Menus expand in flow rather than floating over neighboring work. The stylesheet defines no animated transitions; reduced-motion preferences retain automatic scrolling.

## Shapes

Controls, tags and empty-state panels have modest control-radius corners; work cards use the larger card radius. Thin straight rules organize dense evidence. The logo's right-angle route and arrow express movement without institutional seals or photographic decoration.

## Components

### Buttons

Primary buttons are solid action blue with white bold text; secondary buttons use white, blue text and a blue border. Text buttons are transparent and underlined. Buttons have a 48px minimum height. Hover deepens the primary fill or adds pale blue to secondary/text actions; active buttons use navy. Disabled buttons use subdued gray fill, border and text. Keyboard focus uses a 3px outline with a 3px offset.

### Cards / Containers

White, bordered work cards use the card radius and generous padding. Results use 26px padding on desktop. Empty states use a page-colored fill and dashed border. Section dividers replace nested ornamental panels.

### Inputs / Fields

Native inputs and selects use a strong 1px outline, white fill, control radius and a 48px minimum height. Labels appear above controls. Textareas begin at 180px high and resize vertically. Search options are white, full-width text buttons with pale-blue hover/focus feedback in a scrollable bordered list. Errors and evidence states use explicit text as well as color.

### Navigation

The masthead uses white links on navy; these links have a 44px minimum height and gold focus outlines. It wraps at the mobile breakpoint. Matching-mode tabs wrap, with pale-blue fill, blue text and a 3px bottom rule for the pressed state. A keyboard-revealed skip link and the main welcome action lead to the career workspace.

### Tags

Supporting tags use pale-blue fill, navy text, compact padding and the control radius. They wrap as a group and are informational rather than action buttons.

### Career-transition mark

The masthead uses a 48px inline SVG: a white stepped line ending in an arrow with a gold start dot. The browser icon repeats it on a navy rounded square. Preserve the authored path rather than substituting a VA seal or externally hosted logo.

## Do's and Don'ts

### Do:
- Do use local Public Sans files and retain their license notices.
- Do preserve visible keyboard focus and familiar native form controls.
- Do keep military evidence labels distinct from general civilian credentials.
- Do preserve the independent product name and geometric route mark.

### Don't:
- Don't imply VA affiliation or replace the mark with an institutional seal.
- Don't replace readable controls with decorative military dashboard motifs.
- Don't add external font or image dependencies to this local visual system.
