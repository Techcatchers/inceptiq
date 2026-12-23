---
name: INCEPTIQ
description: "Business logic conformance & simulation — design system v1"
colors:
  canvas: "#F5F3EF"
  card: "#FFFDFB"
  surface: "#FAF7F3"
  surface-muted: "#F0EBE3"
  hairline: "#E8E2D8"
  border-strong: "#8A837A"
  ink: "#1C1A17"
  ink-muted: "#57514A"
  ink-subtle: "#6E675E"
  accent: "#1F6F5C"
  accent-strong: "#17584A"
  accent-tint: "#E9F4F0"
  success: "#2E7030"
  success-tint: "#ECF4E6"
  warning: "#9E4A0A"
  warning-tint: "#FAF0E2"
  danger: "#B91C1C"
  danger-tint: "#FBEEEC"
  risk-very-low: "#2E7030"
  risk-very-low-tint: "#ECF4E6"
  risk-low: "#4C6D0D"
  risk-low-tint: "#F0F4E1"
  risk-medium: "#8E5707"
  risk-medium-bar: "#B57B04"
  risk-medium-tint: "#FAF2E2"
  risk-high: "#AC3A0B"
  risk-high-tint: "#FBEDE0"
  risk-very-high: "#B91C1C"
  risk-very-high-tint: "#FBEEEC"
  agent-logiq: "#5E5485"
  agent-logiq-tint: "#F1EFF6"
  agent-protolab: "#3D6670"
  agent-protolab-tint: "#EAF1F2"
  agent-pactiq: "#7A4D6E"
  agent-pactiq-tint: "#F4ECF1"
typography:
  display:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  headline:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 600
    lineHeight: 1.3
  title:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  meta:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.4
  tag:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 500
    lineHeight: 1.3
  figure:
    fontFamily: "Geist, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.5
    fontFeature: "'tnum' 1"
  mono:
    fontFamily: "Geist Mono, ui-monospace, SFMono-Regular, monospace"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: "0.375rem"
  md: "0.5rem"
  lg: "0.875rem"
  full: "9999px"
spacing:
  "1": "0.25rem"
  "2": "0.5rem"
  "3": "0.75rem"
  "4": "1rem"
  "6": "1.5rem"
  "8": "2rem"
  "12": "3rem"
  "16": "4rem"
  card-x: "1.25rem"
  card-y: "1rem"
  card-gap: "1.5rem"
  touch: "2.75rem"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.card}"
    typography: "{typography.title}"
    rounded: "{rounded.md}"
    padding: "0.5rem 0.875rem"
    height: "2.25rem"
  button-primary-hover:
    backgroundColor: "{colors.accent-strong}"
  button-secondary:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0.5rem 0.875rem"
    height: "2.25rem"
  field:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: "2.25rem"
  composer:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "1rem 1.25rem"
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "1rem 1.25rem"
  card-muted:
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "1rem 1.25rem"
  question-option:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.75rem 1rem"
    height: "{spacing.touch}"
  question-option-selected:
    backgroundColor: "{colors.accent-tint}"
  tab:
    textColor: "{colors.ink-muted}"
    typography: "{typography.body}"
    height: "3rem"
  tab-selected:
    textColor: "{colors.ink}"
  avatar-person:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.tag}"
    rounded: "{rounded.full}"
    size: "1.75rem"
  agent-mark-logiq:
    backgroundColor: "{colors.agent-logiq-tint}"
    textColor: "{colors.agent-logiq}"
    typography: "{typography.tag}"
    rounded: "{rounded.md}"
    size: "2rem"
  agent-mark-protolab:
    backgroundColor: "{colors.agent-protolab-tint}"
    textColor: "{colors.agent-protolab}"
    typography: "{typography.tag}"
    rounded: "{rounded.md}"
    size: "2rem"
  agent-mark-pactiq:
    backgroundColor: "{colors.agent-pactiq-tint}"
    textColor: "{colors.agent-pactiq}"
    typography: "{typography.tag}"
    rounded: "{rounded.md}"
    size: "2rem"
  org-mark-placeholder:
    backgroundColor: "{colors.accent-tint}"
    textColor: "{colors.accent-strong}"
    typography: "{typography.meta}"
    rounded: "{rounded.sm}"
    size: "1.5rem"
  count-badge:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.card}"
    typography: "{typography.tag}"
    rounded: "{rounded.full}"
    height: "1.125rem"
  chip-integration:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.meta}"
    rounded: "{rounded.full}"
    padding: "0.25rem 0.625rem"
  status-chip:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.meta}"
    rounded: "{rounded.full}"
    padding: "0.125rem 0.5rem"
  risk-badge-high:
    backgroundColor: "{colors.risk-high-tint}"
    textColor: "{colors.risk-high}"
    typography: "{typography.tag}"
    rounded: "{rounded.full}"
    padding: "0.125rem 0.5rem"
  conformance-pass:
    backgroundColor: "{colors.success-tint}"
    textColor: "{colors.success}"
    typography: "{typography.meta}"
  conformance-fail:
    backgroundColor: "{colors.danger-tint}"
    textColor: "{colors.danger}"
    typography: "{typography.meta}"
  conformance-not-run:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-subtle}"
    typography: "{typography.meta}"
  diff-line-added:
    backgroundColor: "{colors.success-tint}"
    textColor: "{colors.ink}"
    typography: "{typography.mono}"
  diff-line-removed:
    backgroundColor: "{colors.danger-tint}"
    textColor: "{colors.ink}"
    typography: "{typography.mono}"
  table-header:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.meta}"
  toggle-group:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    height: "2rem"
  toggle-group-selected:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
  payout-bar:
    backgroundColor: "{colors.ink-subtle}"
    height: "0.75rem"
  payout-bar-approved:
    backgroundColor: "{colors.ink}"
  evidence-row:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.mono}"
    rounded: "{rounded.md}"
    padding: "0.5rem 0.75rem"
  threshold-slider:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.75rem 1rem"
  signature-line:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
  conformance-cell:
    typography: "{typography.meta}"
    rounded: "{rounded.sm}"
    height: "2rem"
  fingerprint-chip:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink}"
    typography: "{typography.mono}"
    rounded: "{rounded.sm}"
  reveal-sums:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.headline}"
    rounded: "{rounded.md}"
    padding: "0.75rem 1rem"
  exploration-row:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem"
  function-row:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem"
  state-mark:
    textColor: "{colors.ink-muted}"
    typography: "{typography.meta}"
    width: "7.5rem"
  state-mark-likely:
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
  area-row:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem"
  file-band:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.mono}"
    padding: "0.5rem 1.25rem"
  size-ledger-row:
    textColor: "{colors.ink-muted}"
    typography: "{typography.body}"
    padding: "0.625rem 1.25rem"
  from-the-code:
    textColor: "{colors.ink-muted}"
    typography: "{typography.body}"
  data-model-row:
    textColor: "{colors.ink-muted}"
    typography: "{typography.body}"
    padding: "0.5rem 1.25rem"
  request-panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.75rem 1rem"
  agreement-mark:
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
  agreement-mark-agreed:
    textColor: "{colors.ink-muted}"
  provenance-badge:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.meta}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.375rem"
  provenance-badge-added:
    textColor: "{colors.ink}"
  field-provenance:
    textColor: "{colors.ink-muted}"
    typography: "{typography.tag}"
    rounded: "{rounded.sm}"
    padding: "0 0.375rem"
  role-chip:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.375rem"
  role-chip-consumer:
    textColor: "{colors.ink-muted}"
  system-row:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "1rem 1.25rem"
  code-compare-header:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.meta}"
    height: "2.5rem"
  code-compare-body:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
  proposed-structure:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "1rem 1.25rem"
  try-record-form:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "1rem"
  parameter-list:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.5rem 0.75rem"
  left-out-note:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.75rem"
  drafts-section:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem 1rem"
  draft-kind-tag:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink}"
    typography: "{typography.tag}"
    rounded: "{rounded.sm}"
    padding: "0.0625rem 0.375rem"
  flat-tag:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink}"
    typography: "{typography.tag}"
    rounded: "{rounded.sm}"
    padding: "0.0625rem 0.375rem"
  flat-tag-quiet:
    textColor: "{colors.ink-muted}"
  run-chip:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
    rounded: "{rounded.sm}"
    padding: "0.125rem 0.5rem"
  run-chip-unpicked:
    textColor: "{colors.ink-muted}"
  section-bar:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.lg}"
    padding: "0.25rem"
  section-link:
    textColor: "{colors.ink-muted}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    padding: "0 0.625rem"
    height: "2rem"
  section-link-current:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink}"
  section-heading:
    textColor: "{colors.ink}"
    typography: "{typography.title}"
  system-card-block:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "1rem 1.25rem"
  score-meter:
    backgroundColor: "{colors.hairline}"
    textColor: "{colors.ink}"
    width: "2.75rem"
    height: "0.5rem"
  reading-pane:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "1rem"
  run-filter-option:
    textColor: "{colors.ink-muted}"
    typography: "{typography.body}"
    rounded: "{rounded.sm}"
    height: "2.5rem"
  run-filter-option-selected:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
  touched-row:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem"
  conformance-wait:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink-subtle}"
    typography: "{typography.meta}"
  flow-canvas:
    backgroundColor: "{colors.surface}"
    padding: "1.5rem 1.25rem"
  decision-tag:
    backgroundColor: "{colors.surface-muted}"
    textColor: "{colors.ink}"
    typography: "{typography.tag}"
    rounded: "{rounded.sm}"
    padding: "0 0.375rem"
    height: "1.5rem"
  decision-tag-open:
    backgroundColor: "{colors.hairline}"
  assumed-tag:
    textColor: "{colors.ink-muted}"
    typography: "{typography.tag}"
    rounded: "{rounded.sm}"
    padding: "0 0.375rem"
    height: "1.5rem"
  flow-rule-step:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
  flow-rule-step-today:
    textColor: "{colors.ink-muted}"
  code-path-band:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem"
  code-path-row:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem"
  change-tag:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.tag}"
    rounded: "{rounded.sm}"
  flow-trace-body:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "1rem 1.25rem"
  held-card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "1rem 1.25rem"
    width: "52rem"
  held-next:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.75rem"
  neighbourhood-canvas:
    backgroundColor: "{colors.surface}"
    padding: "1.25rem 1.25rem"
  neighbourhood-node:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
    rounded: "{rounded.md}"
    padding: "0.375rem 0.625rem"
  neighbourhood-node-centre:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.625rem 0.75rem"
  neighbourhood-more:
    textColor: "{colors.accent}"
    typography: "{typography.meta}"
    rounded: "{rounded.md}"
    padding: "0.375rem 0.625rem"
  kind-table-header:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink-muted}"
    typography: "{typography.meta}"
    padding: "0.5rem 1.25rem"
  sources-row:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.75rem 1.25rem"
  timeline-row:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    padding: "0.625rem 1.25rem"
  timeline-wait-band:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
  timeline-stage-time:
    textColor: "{colors.ink}"
    typography: "{typography.body}"
  timeline-call-lane:
    backgroundColor: "{colors.surface-muted}"
    height: "0.75rem"
  timeline-call-bar:
    backgroundColor: "{colors.ink-subtle}"
  timeline-call-bar-off:
    backgroundColor: "{colors.card}"
    textColor: "{colors.border-strong}"
---

# Design System: INCEPTIQ

> `web/design-system/tokens.css` is the source of every value here: change a token there, never in this file. Contrast is measured against WCAG 2.2 AA (§Colors).

## Overview

**Creative North Star: "The Calm Ledger"**. INCEPTIQ is where a business proves what its logic *should* do before a change goes live, so the interface behaves like a well-kept ledger:
- calm, precise and evidence-first;
- every number traceable;
- nothing decorative competing with the data.

**Density:** low and focused.
- **Each view leads with one focus card,** and keeps detail one tab or one "Show more" away.
- **The front door is one centred, chat-style box** under "What should we change in <project>?", on the warm paper canvas, in the spirit of nextjs.org. The project's name in that headline is where the project is chosen.
- **App pages sit on warm paper,** with near-white cards lifted off it.

**Key Characteristics:**
- Near-white cards on warm paper, warm neutrals, and **one** accent: green.
- **Cards carry the structure:** a large radius and an edge drawn as a 1px ring inside their shadow (level 1). The composer and the focus card lift a level higher, and floating layers sit on level 3 (see **Elevation & Depth**).
- **Every view leads with one focus card,** and every CR opens on **For you**: what needs the person looking at it.
- Geist for type, with tabular numerals for every money, percentage or count.
- **Status and risk are reserved colours,** and always come with an icon plus a label.
- **Agents are told apart by quiet tints, never saturated fills.** People stay neutral grey.
- Motion is functional only: hover, focus and panel transitions, never entrance animations on app screens.

## Core layout principles

These hold on every screen, in every design artifact and in every build. Each comes from work that was rejected. A component spec below that breaks one is a bug in the spec: fix the spec, don't follow it. Where a rule already lives elsewhere, the principle points there. `docs/prd/12-frontend-guidelines.md` §13 checks them before every handover.

**1. Align to a shared grid.** Repeated rows share one set of columns, so every row's cells start at the same x. Edges are measured, not eyeballed.
- **Do:** one grid on the list, with each row on `grid-cols-subgrid` (or the same fixed track list on every row); `minmax(0,1fr)` and fixed `rem` tracks; an e2e that measures the shared edges (`web/e2e/request-rows.spec.ts`). A page's cards start on its header's and tab bar's left edge: a tab panel adds no padding of its own (`ui/tabs` `TabPanel`).
- **Don't:** size a repeated row's columns to its content (`auto`, `max-content`, an inline flex), so the stage, risk or badge starts at a different x on each row.

**2. One primary per view, and the next step at the top.** A view has at most one filled button, and the next step shows without scrolling, on every tab. See **Do's and Don'ts**, the **Stage bar** and the **Action slot**.
- **Do:** put a CR's next step in its stage bar, above the tab bar, named for what it does ("Approve the behaviour").
- **Don't:** leave the next step at the bottom of a long tab, or show two filled buttons in one view.

**3. Quiet by default.** Mark only the exception. What's true of most rows is the default and gets no mark. A row carries at most one emphasis.
- **Do:** mark the exception once and quietly: on Requests, the one flat **Needs you tag** on a row that needs you, with the **Needs you toggle** to gather them (26 Nov 2026, replacing Requests' Needs you group, which grew long enough to push the rest out of reach; Home's Recent keeps its groups); keep the common case in ink-muted, as the **Agreement mark** does with 3/3.
- **Don't:** repeat a chip or pill on most rows ("provisional" on nearly every row), stack marks on a row (pips, Needs you, risk and provisional together), give a tagged row a second emphasis (the Needs you tag's stage words stay ink-muted), or set a filled badge beside a title.

**4. The title first.** The title leads, at body 500 in ink. Metadata is quieter (meta, ink-muted) and sits on one line joined by `·`, ordered by what the reader acts on.
- **Do:** "Approve the behaviour · 2 hours ago · CR-1042", one meta line under the title.
- **Don't:** let metadata outweigh the title (with a fill, weight or colour), or spread it over several lines or columns.

**5. No layout shift.** Nothing moves when the tab, the state or the data changes. The header and tab bar stay at `cr` on every tab (see **Layout**), and skeletons match the real layout (12 §2, Skeletons).
- **Do:** give an optional cell in a repeated row a fixed track, so a row with no risk keeps the same columns.
- **Don't:** widen the page or the header per tab (Simulate's header jumping between tabs), or drop a missing value so the rest of the row slides over.

**6. Space follows content.** One-off layouts (a flow, a card grid, a form) hold no empty tracks and use the width they have. In repeated rows, principle 5 wins: an empty cell keeps its width, for the alignment.
- **Do:** drop a flow column that has no nodes and close the gap; let nodes grow up to the card's width.
- **Don't:** keep a column for an empty stage, so nodes sit far apart on long wires, or cap nodes narrow while the card has room.

**7. Density and wrapping.** Long text clamps; short marks never wrap alone. Test with the longest real strings, at every width.
- **Do:** `line-clamp` (titles at 2 lines) with `text-pretty`, and the full text in the link's name or a `title`; give a badge or mark a track of its own.
- **Don't:** let a badge or chip wrap onto a line of its own ("Needs you" under long stage words), or let text push a fixed column. Let a `·` start or end a line: bind it to the words beside it with no-break spaces, or, where a segment drops to its own line under a narrow container, hide its `·` there (the request row's time and ID). A relative time ("6 days ago") never breaks inside.

**8. One component per pattern.** The same thing looks and lines up the same everywhere. A pattern used twice lives in `web/ui/` (12 §2).
- **Do:** render Requests' lists and Home's Recent with the one **Request row**, inside the one **Row list**.
- **Don't:** build a page-local row, card or badge variant with its own spacing or columns.

**9. Plain, specific copy.** A label names the outcome in the user's words. No "…" in labels (see **Do's and Don'ts**); times are relative, exact on hover (see **The Relative Time Rule**); figures are rounded, exact on hover and exact where compared (see **The Rounded Figure Rule**).
- **Do:** "Approve the behaviour", "LOGIQ is reading the request".
- **Don't:** name the mechanism or a position ("Compare the readings", "At Understand"), or add a hint nobody needs (the key hint Home's composer once had).

**10. Float, don't push.** Pickers, menus and choosers are anchored popovers at level 3; below 55rem they become sheets. See **Pickers and choosers**.
- **Do:** open a `ui/popover` anchored to its trigger.
- **Don't:** expand a chooser in place, so the page moves down.

**11. Elevation, not borders.** Depth comes from tonal layers and the three levels, and a shadowed layer's edge is its shadow's ring. See **Elevation & Depth** and **The Ring Rule**.
- **Do:** separate with surface tone, spacing or a hairline rule between rows.
- **Don't:** give a layer a border and a shadow together, or draw a border round every box.

**12. Accessible and responsive.** WCAG 2.2 AA throughout; risk and status always show an icon plus a label (**The Never Colour Alone Rule**). A component reflows on its container's width, not the viewport's.
- **Do:** use container queries for a component that sits in cards of different widths; give controls a 3:1 boundary (fields, secondary buttons) and phone targets 2.75rem (`touch`).
- **Don't:** let the page scroll sideways in a 390px-wide viewport (only a box built to scroll may: the tab bar, a diff, the flow canvas), or use a viewport media query for a component's own layout.

## Colors

The palette is warm paper and quiet ink. Neutrals carry the structure, one green marks interaction, status and risk colours appear only where state is being communicated, and three muted tints name the agents. **26 Nov 2026, "Design 3 · warm paper":** the page became paper, cards took a near-white paper tone of their own, and the accent went from blue to green.

**Contrast, measured against WCAG 2.2 on 26 Nov 2026** (every pairing below is checked by `web/ui/tokens.test.ts`, so it can't drift):
- every text token reaches at least 4.5:1 on all four grounds: canvas, card, surface and surface-muted. The tightest is `ink-subtle` on surface-muted, 4.70:1; every status, risk and agent colour is 5.03:1 or better everywhere;
- tinted badges reach at least 4.76:1. The tightest are the accent and `risk-low` on their tints, 5.35:1;
- `border-strong` reaches 3.38:1 on canvas and 3.69:1 on card, enough for input boundaries (it's the field border);
- agent initials on their tints reach 5.51–5.97:1, and ink on any agent tint more than 14.9:1;
- the card tone on the accent (a primary button's label, the count badge) is 5.94:1, and accent-strong on the accent tint (the org mark) is 7.37:1;
- ink on canvas is 15.67:1, and accent on canvas 5.43:1, on card 5.94:1.

### Primary
- **Ledger Green** (#1F6F5C): links, primary buttons, focus rings, the selected state and unread counts. 5.43:1 on canvas, 5.94:1 on card.
- **Ledger Green, deep** (#17584A): hover and pressed states, and accent text on the accent tint (#E9F4F0): selected options and the org-logo placeholder. 7.49:1 on canvas.

### Neutral
- **Canvas** (#F5F3EF): warm paper. The page background on every screen, Home's included, and the colour `body` takes.
- **Card** (#FFFDFB): cards, the top bar, popovers, menus, modals, fields, and every raised or selected fill. It is the lightest tone in the system; the paper is below it.
- **Surface** (#FAF7F3): bands inside a card — table headers, diff hunk headers, evidence rows, the flow canvas.
- **Surface muted** (#F0EBE3): chips, hover rows, skeletons and people's avatars. It is the darkest neutral tone, below the paper.
- **Hairline** (#E8E2D8): dividers (rows, tables, the top bar, the tab bar and inside cards). It's decorative, so it isn't relied on for meaning. Cards and floating layers no longer take a hairline border: their edge is the shadow's ring.
- **Border strong** (#8A837A): input and control boundaries, the focus card's outline and the dashed placeholder card.
- **Ink** (#1C1A17), **Ink muted** (#57514A), **Ink subtle** (#6E675E): primary, secondary and tertiary text.

The four tones run **card, surface, canvas, surface-muted**, lightest first: a card is lighter than the paper it sits on, and the muted tone is darker than both.

### Status (reserved for lifecycle states)
| Status | Colour | Tint | Colour on its tint |
|---|---|---|---|
| Success | #2E7030 | #ECF4E6 | 5.36:1 |
| Warning | #9E4A0A | #FAF0E2 | 5.42:1 |
| Danger | #B91C1C | #FBEEEC | 5.71:1 |

Success and warning darkened on 26 Nov 2026. On the old white page they cleared 4.5:1 with 0.03 to spare and failed on surface-muted; the paper and its muted tone are darker grounds, and a warm tint is a darker ground again. They now sit in the same lightness band as danger, which was already there and is unchanged.

### Risk (five ordinal levels, always shown with an icon, label and level number)
| Level | Colour | Tint |
|---|---|---|
| 1 · Very low | #2E7030 | #ECF4E6 |
| 2 · Low | #4C6D0D | #F0F4E1 |
| 3 · Medium | #8E5707 | #FAF2E2 |
| 4 · High | #AC3A0B | #FBEDE0 |
| 5 · Very high | #B91C1C | #FBEEEC |

Level 1 is the success colour, as before. The ramp's hues are unchanged apart from level 2, which moved 4° warmer to keep its distance from level 1; every level darkened to the status band for the paper ground. The bar colour for level 3 (#B57B04) is a mark, not text, and holds 3.27:1 on canvas. The tints are warm, so they sit on paper instead of reading as cold grey patches.

### Agent identity (muted, identity only)
| Agent | Initials | Tint | Hue · saturation | Initials on tint |
|---|---|---|---|---|
| LOGIQ, dusty violet | #5E5485 | #F1EFF6 | 252° · 23% | 5.97:1 |
| PROTOLAB, slate teal | #3D6670 | #EAF1F2 | 192° · 29% | 5.51:1 |
| PACTIQ, soft plum | #7A4D6E | #F4ECF1 | 316° · 23% | 5.82:1 |

The three hues are at least 60° apart, at 23–29% saturation. The accent, status and risk colours run higher, so the agent hues never read as clickable or as a state. Only the tints changed on 26 Nov 2026: they warmed, because the old ones were paler than the paper and a mark on them vanished into the page.

### Named Rules
**The One Accent Rule.** Ledger Green covers at most about 10% of any screen. It's used only for interaction, selection and unread counts, never for decoration.

**The Action Green Rule**. The accent is green and `success` is green, so they are told apart by treatment, not by hue:
- **Only the accent is ever filled.** A solid, saturated block of colour means "you can act on this": a primary button, a count badge, a selected toggle. Nothing else in the product takes one.
- **A state is never filled.** Every status, risk level and conformance result is its own colour on its own tint, with an icon and a word beside it (**The Never Colour Alone Rule**). No status chip, stage step or run cell takes a solid fill.
- **The accent never marks a state,** and `success` never marks an action: `success` is not a link colour, a button fill or a focus ring.

Hue alone cannot carry this. Measured in OKLCH, the old blue accent sat ΔE 29.7 from `success`; no green reachable from the approved accent gets past about ΔE 10 without either turning into a traffic-light green or colliding with PROTOLAB's slate teal, which is closer to a teal accent than `success` is. The split above is what the reader actually uses.

**The Never Colour Alone Rule.** Risk levels, statuses and conformance results always pair the colour with an icon and a text label. Adjacent risk hues aren't reliably distinguishable under colour-vision deficiency, so the level number is mandatory.

**The Reserved Status Rule.** Status and risk colours never stand in for a chart series, a category or decoration. **The one exception is diff lines:** added lines sit on `success-tint` and removed lines on `danger-tint`, always with their `+` or `−` sign.

**The Quiet Identity Rule.** Agent colours are identity only:
- **the mark:** the agent's tint behind initials in its muted hue, with a hairline border;
- **always the name beside it,** in ink;
- **never** on numbers, statuses, risk or a whole card;
- **never as a saturated fill.**

People's avatars stay neutral grey, so agents and people are told apart at a glance.

## Typography

**Body font:** Geist, falling back to the system sans. **Mono:** Geist Mono, for IDs (CR-1042, D-0142), question keys, file paths, code and formula snippets.

**Character:** a neutral, precise grotesk that reads as tooling, not marketing. Inter is deliberately not used.

### Hierarchy
| Role | Weight | Size | Line height | Used for |
|---|---|---|---|---|
| Display | 600 | 1.75rem | 1.2 | The Home prompt, "What should we change in <project>?", and Home's first-visit and none-yet headlines. One per screen. |
| Headline | 600 | 1.25rem | 1.3 | Page titles, such as the CR title, and the focus card's title |
| Title | 600 | 1rem | 1.4 | Section and card titles |
| Body | 400 | 0.875rem | 1.5 | Default text, at most 62ch wide in cards. Card text is never set smaller. |
| Meta | 400 | 0.75rem | 1.4 | Timestamps, chips, table headers |
| Tag | 500 | 0.6875rem | 1.3 | Tiny badges and initials only |
| Figure | 500 | 0.875rem | | Every money, percentage and count |
| Mono | 400 | 0.8125rem | 1.5 | IDs, keys, paths and code |

**Figure** uses tabular numerals, so columns of numbers line up.

### Named Rules
**The Tabular Money Rule.** Every currency, percentage and count uses tabular numerals and is right-aligned in tables. Money always shows its currency symbol and stays consistent in precision within a table.

**The Full Text Rule.** Long paths and function names truncate with an ellipsis, directory before filename. The full text stays in the DOM, in a `title`, and behind a copy button that announces "Copied".

**The Relative Time Rule.** Never show a raw timestamp (an ISO stamp). A time reads relative ('read 3 days ago'), with the exact date and time in a title. A short commit SHA stays as it is, and a clock time is fine for today's events where this file already uses one.

**The Rounded Figure Rule** (CR-1063, 24 Nov 2026). A sandbox output arrives as an exact decimal (up to 28 significant digits, or `0E-26`). It reads rounded: two decimals or three significant digits, whichever keeps more, grouped from five digits ("791.49 units", "0.0183", "2026", "12,345"); money in cents to the cent. The exact value stays reachable: in screen-reader text (", exactly …") and, for a pointer, in a tooltip on hover (`ExactValue`, `web/ui/exact-value.tsx`; never a tab stop, and the tooltip is hidden from screen readers so the value is read once). **Exact where compared:** wherever two figures are compared or chosen between and would read alike while their exact values differ, both show their exact values outright: Today and After, Signed and After, runs and systems side by side. The figures the business signs against or chooses between are always exact: the Contract's Evidence and its expected figure, a close call's or a guess's option, and Show runs' table (which is also the keyboard's way to every run's exact figure). Rule params are shown as written, and so is an output code already rounded by its declared rule (`outputs[].rounding`): it is at the decided precision. A value Intl can't hold (finer than 1E-100, past 1E+300) shows as written, in compact scientific form ("1.5E-101").

## Layout

| Container | Max width | Used for |
|---|---|---|
| `thread` | 48rem | Home's composer column |
| `cr` | 52rem | The CR and Contract pages' **header and tab bar on every tab**, the page's banners, and the reading tabs' cards, centred |
| `form` | 62rem | The business profile |
| `flow` | 66rem | The connect flow: vertical stepper plus body |
| `data` | 72rem | **The content of the CR and Contract pages' data tabs** (the header stays at `cr`): the `shell` inset by `space-16` each side, `calc(var(--container-shell) - 2 * --spacing(16))`, so no new token (`ui/page` `pageWidth("data")`). **Also the whole Requests page**, header included: its list has four columns |
| `shell` | 80rem | Integrations, connection detail, tables and the Knowledge base: pages outside a CR |

- **Pages:**
  - app pages sit on `canvas` (warm paper), with `card` cards;
  - Home sits on the same paper as every other page, and the top bar stays on the card tone everywhere.
- **Card rhythm:**
  - 1.5rem (`card-gap`) between cards;
  - inside a card, 1.25rem on the sides (`card-x`), and 1rem at the top and bottom (`card-y`).
- **Spacing** uses a 0.25rem base: 1, 2, 3, 4, 6, 8, 12 and 16 steps.
- **Breakpoints:**
  - 40rem, 55rem (`tablet`) and 80rem;
  - below 55rem, the nav moves behind Menu, popovers become full-width sheets and two-column card grids become one;
  - phone option rows and the phone's primary action are 2.75rem (`touch`) high.
- **CR screens use tabs:** For you · Conversation · Impact · People · Risk · Simulate · Contract · Timeline. **Data tabs** (Simulate; the contract's Overview, Scenarios, Conformance and Drafts: any tab with a flow, a table of four or more columns, or a code view) widen only the content under the tab bar, centred, to 72rem (`data`), every one by the same rule, so headings and cards share one left edge. At 1440 that leaves 9rem each side; below about 75rem the frame's own 1.5rem padding takes over (1rem under 40rem). The header and the tab bar stay centred at 52rem on every tab and never move; the page's own banners (Live updates paused, a superseded version) follow them at 52rem, and reading tabs' cards keep 52rem. Everything shares one centre axis. A data tab with nothing wide to show (Simulate not started, or failed or no logic with no results that finished, the approve card with them, and a tab's error) keeps 52rem too.
  - **For you comes first,** and every person lands there.
  - There's no right panel; on phones the tab bar scrolls sideways.
  - Every CR has Simulate, whatever its change type (PROTOLAB simulates any requirement, ADR 0012); the retired Change tab's links open Simulate.
- **No sidebars on Home.**

## Elevation & Depth

Flat by default, with three named levels (19 Nov 2026, replacing "cards only"). Depth comes from tonal layering (a card-toned card on the paper page), and each level draws its edge as a 1px ring inside its shadow (`0 0 0 1px`), never a CSS border, so the edge adds nothing to layout and follows the radius exactly. **26 Nov 2026:** the shadows deepened and their colour became the ink (`rgb(28 26 23)`), so a card reads as lifted off paper rather than outlined on it; black shadows went grey and dirty on a warm ground.

### Shadow Vocabulary
| Level | Token | Value | Used for |
|---|---|---|---|
| 1 · Raised | `--shadow-raised` | `0 0 0 1px rgb(28 26 23 / 0.07), 0 0.0625rem 0.125rem rgb(28 26 23 / 0.06), 0 0.5rem 1.25rem -0.625rem rgb(28 26 23 / 0.18)` | Cards at rest, the stage bar |
| 2 · Lifted | `--shadow-lifted` | `0 0 0 1px rgb(28 26 23 / 0.08), 0 0.125rem 0.25rem rgb(28 26 23 / 0.06), 0 0.75rem 1.75rem -0.75rem rgb(28 26 23 / 0.22)` | The composers at rest (Home's and the reply box) |
| 2 · Lifted, strong ring | `--shadow-lifted-strong` | `0 0 0 1px var(--color-border-strong), 0 0.125rem 0.25rem rgb(28 26 23 / 0.06), 0 0.75rem 1.75rem -0.75rem rgb(28 26 23 / 0.22)` | The focus card; a composer while focused |
| 3 · Floating | `--shadow-floating` | `0 0 0 1px rgb(28 26 23 / 0.09), 0 0.25rem 0.5rem rgb(28 26 23 / 0.06), 0 1.25rem 2.5rem -0.875rem rgb(28 26 23 / 0.26)` | Menus, popovers (a decision tag's too), pickers and their phone sheets, dialogs, the command palette |

- **The focus card** is level 2 with its ring in `border-strong` (`--shadow-lifted-strong`), so its outline reads as before.
- **A composer while focused** keeps level 2 and turns its ring `border-strong` (3.38:1 on canvas; `--shadow-lifted-strong`), plus the 2px focus ring. At rest it has no 3:1 edge: Home's headline labels it, and its placeholder and its own Mention, Attach and Send controls identify it (WCAG 1.4.11).
- **Edges, measured:** the rings are about 1.15 to 1.20:1 against paper and card, as the hairline is (1.16 and 1.27:1). A card isn't a control, so 1.4.11 doesn't ask for 3:1. Fields keep their 3:1 border, and the focus ring (5.43:1 on canvas) sits outside every shadow.

### Named Rules
**The Flat-By-Default Rule.** Surfaces at rest have no shadow, with three named exceptions: cards rest on level 1 (Raised), the composers and the focus card on level 2 (Lifted), and floating layers on level 3 (Floating). Nothing else gets a shadow: not rows, chips, fields, buttons, option rows, the request panel or a card's inner boxes.

**The Flat Tag Rule**. A label is never shaped like a button. Every role, kind, source, provenance or status label is a flat tag (`ui/flat-tag` `FlatTag`, or its classes `FLAT_TAG`): `surface-muted`, no border and no ring, radius sm, tag size at 500, ink (or ink-muted, `quiet`), no hover, `cursor: default`, an optional 0.75rem icon leading. Buttons keep their outline or fill, radius md and 2.25rem height, so the two never look alike.
- **It covers:** Requests' Needs you tag; the role chip, the need chip and Signs off; the draft kind tag; the provenance badge and the case tags ("Run 1's case", "Run 2's case"); Higher; and the run chips. The role chip, the provenance badge and the run chips are flat tags at meta size, because they hold words or two parts.
- **Not tags:** an agreement or verdict mark ("Runs differ on 1 case") is an icon plus words with no box; a decision or scenario ID keeps the decision tag's look (mono on `surface-muted`), underlined when it's a link.
- **Still outlined:** the code path's Changed and New step tags keep their inset `border-strong` ring, as the later 2026-11-21 design drew them, and the field provenance marker stays dashed.

**The Ring Rule.** A layer with a shadow draws its edge as the shadow's 1px ring and never also takes a border. Controls (fields, secondary buttons, the toggle group) keep their 1px `border-strong` border and no shadow.

**The No Nested Cards Rule.** A card never contains a card.
- **Inside a card,** structure comes from its header, body and footer, hairline-ruled rows, and controls such as option rows.
- **A placeholder card** is dashed and unfilled, with no shadow.

## Shapes

- **Radius:**
  - 0.875rem (lg) for cards and the composer;
  - 0.5rem (md) for buttons, fields, option rows and agent marks;
  - 0.375rem (sm) for the org mark and tags;
  - full rounding for chips, badges and people's avatars.
- **Borders:**
  - 1px only. The default is hairline, for dividers; `border-strong` is for fields, secondary buttons, the toggle group and the dashed placeholder.
  - **Cards and floating layers have no border:** their edge is the 1px ring in their shadow (see **The Ring Rule**). The focus card's `border-strong` outline is that ring.
  - No coloured side borders on cards or alerts.
- **Focus:** a 2px Ledger Green ring with a 2px offset on every interactive element, always visible on keyboard focus.

## Components

- **Card:** the card tone, radius lg, and Raised (level 1) at rest, its edge the shadow's ring; no border.
  - **Parts:** a header (title, status and time), a body (one idea; detail goes behind "Show more"), and an optional footer above a hairline, holding the card's actions.
  - **The focus card** is the one per view: level 2 (Lifted) with its ring in `border-strong`, and a headline-size title. At most one primary action per view, usually there.
  - **Exception: list tabs have no focus card**. On Decisions, Scenarios, Drafts and History the cards are peers, and outlining the first would rank it above the others for no reason.
  - **The muted card** is dashed and unfilled. It's used for placeholders and "not involved" entries.
- **CR tabs:** a 3rem tab bar on the card tone, with a 2px accent underline on the selected tab.
  - **For you** shows a count when something needs the person.
  - **Navigation:** arrow keys, Home and End move between tabs, and the selected tab lives in the URL.
- **Top bar:** the card tone with a hairline under it: the org mark and name (linking Home), the destinations (Home, Requests, Integrations; behind Menu below 55rem), the bell and the avatar menu. **It holds no project switcher**: the project is chosen only on Home (see **Home's project picker**).
- **Composer (Home):** a large rounded box with placeholder text, Enter to send and Shift+Enter for a new line (19 Nov 2026: no hint spells the keys out), and the project's integration chips underneath (never the project's own name: the headline holds it). Its label names the project ("Describe a change in Comp plan FY27"). It's Lifted (level 2) with no border at rest; focused, its ring turns `border-strong` and the focus ring shows (see **Elevation & Depth**). Its footer leads with **@ Mention** (see **DepartmentPicker**): up to 3 departments and people, as chips above the text, "N of 3 mentioned" beside the button, the picker's footer "Up to 3 in one request · N chosen. A person you mention signs this request themselves." Under the box, in ink-muted meta: "A department you mention gets its rule questions straight away; a person you mention gets their department's rule questions and signs the request. Typing @ opens the list." A pick from a typed @ drops that @; choosing another project clears the mentions and keeps the text.
  - **With no system connected** (LOGIQ has nothing to read a request against). Any connection counts, healthy or not, as on the server: `create_cr` answers 409 while the project has none, and a connection's row exists until Disconnect deletes it.
    - **The box stays** at the same size, place and level (Lifted), so nothing shifts when a connection arrives. The text area is disabled, its placeholder in ink-subtle; **Mention** and **Send** are disabled too, and Attach keeps "Text only for now". Nothing inside the box says why: the line under it does.
    - **The line under the box** replaces the mention hint, in meta and in **ink** (not ink-muted), because it's the reason the box can't be used. It's the text area's `aria-describedby`.
    - **Admins**, who can connect one, read "Connect a system so LOGIQ has something to read. **Open Integrations**", where Open Integrations is a text link to `/integrations/`, not a button.
    - **Editors and viewers** read "Ask an admin to connect a system, so LOGIQ has something to read.", with no link: they can't connect one. This line is the one place an access role changes Home, because connecting is an admin action; roles still never change routing, signing or what a row shows.
    - **Nothing else from the project's systems shows:** the integration chips and their "More integrations arrive one at a time · Integrations" line are left out (the line above already points to Integrations), and so are the suggestions (see **Home suggestions**). Recent still shows when the project has requests.
    - **Until the connections are known,** the box renders enabled and the chips' slot stays empty, so a disabled box never flashes. If the read fails, the box stays enabled and the server's 409 guards a send: its reason shows as the send error.
    - **When a connection arrives** (the next refetch, or back from Integrations), the box enables in place, the mention hint returns and the chips appear.
- **Buttons:**
  - **primary**, in the accent green, at most one per view;
  - **secondary**, card-toned with a strong border;
  - **ghost**, for icon actions.

  All are 2.25rem high. A disabled button shows its reason beside it, for example "Open a PR · Needs Pull requests: write".
- **Fields:** the card tone, a `border-strong` 1px boundary (3:1), radius md, 2.25rem high. Errors show inline under the field with an icon.
- **Pickers and choosers are anchored popovers**: choosing a department, a person, an assignee or a mention opens a `ui/popover` (Floating elevation) anchored to its trigger. It floats over the page and never expands in place to push content down.
  - **Searchable by keyboard:** a filter field (combobox) over a listbox, with arrow keys, Enter to pick and typing to filter (on names and the login before any @, not meta).
  - **Closing:** Esc or a click outside closes it, and focus returns to the trigger.
  - **Below 55rem** it's a full-width sheet.
  - **In-place expansion stays only for revealing content** (Show all, the code compare, the table preview), and confirm in place stays.
- **Chips:** integration chips carry a status dot plus a label. Status chips carry a relative time, e.g. `Needs clarification · 3 hours ago`, with the exact time on hover (`formatRelative`, `formatExact`). **The CR header and Requests rows carry no status chip**: the stage replaces it (see **The CR stage**), and the lifecycle status stays on the Timeline.
- **Question card:**
  - a focus card with the question in headline size;
  - option rows 2.75rem high, each with its consequence in money from the engine, plus "other";
  - "why it matters" behind "Show more";
  - who it's routed to.

  A selected option shows on the accent tint with an accent outline and the radio checked, not colour alone. Only answer times are shown, never when someone opened a question or on which device.
- **Agent mark:** a 2rem (or 1.5rem) square, radius md, in the agent's tint, with initials in its muted hue in tag-size mono and a hairline border mixed from the hue (about 18%). The agent's name always sits beside it in ink.
- **Person avatar:** initials on surface-muted, in ink-muted, fully round.
- **Org mark:** the uploaded logo. Until there is one, an initial in accent-strong on accent-tint.
- **The bell:** per project, grouped by request. It lists only the tab's project's updates, its count and name say the project ("Updates in Commission FY27, 2 waiting"), and its anchored popover has one group per CR, newest activity first: the CR's ID (mono) and title linking its For you, with "N waiting" as meta, then its questions, each linking its answer view with a relative time (exact on hover); a read-only question is marked (`Eye`, "Read only"). A single question still has its CR's header. With no project chosen there's no count, and it says "Choose a project on Home to see its updates".
- **Count badge:** an unread or waiting count, in the card tone on the accent, fully round, anchored to the top right of the bell or nav item, with the count also given in words for screen readers.
- **Risk badge:** icon, level number and label (e.g. "4 · High") on its tint. A provisional level adds a "provisional" tag. Used on the CR page; a request row uses the **risk level mark** instead and never shows "provisional".
- **Risk level mark** (request rows, 19 Nov 2026): five bars, 0.1875rem wide with 0.125rem gaps, rising from 0.375rem to 0.75rem, filled up to the level, the rest hairline. Then the level number and label in meta ("3 · Medium"). From Medium up the colour rises yellow, orange, red (Medium `risk-medium` words with `risk-medium-bar` bars, High `risk-high`, Very high `risk-very-high`), the words at 500; Very low and Low fill ink-muted, with words in ink-muted at 400. The bars are `aria-hidden`; the words carry "Risk" in screen-reader text, with "Risk 3 of 5 · Medium" in the `title`. With no risk yet it reads "Not assessed" in ink-subtle. The number and label always show, so it is never colour alone.
- **Diff:** one card per file. The header holds the truncated path, a copy button and +/− counts; the body is a mono block that scrolls sideways.
  - Lines show `+` on `success-tint` and `−` on `danger-tint`. Hunk headers sit on surface.
  - A suggested change is labelled "Not applied".
- **Conformance cell:** pass ✓, fail ✗ (naming the decision it breaks) or not run (–). Every cell links to its evidence.
- **Tables:** sticky meta-styled headers, right-aligned figures, hover rows on surface-muted. Inside a card they run edge to edge. A **dense** table (`ui/table` `dense`: meta type, 0.375rem by 0.5rem cells) sits inside a row's detail, as a Timeline step's models; **`stack="compact"`** folds each row under 40rem into wrapping lines, the first cell and the last on line one and the rest in ink-muted under them, a cell labelled only where its figure needs it ("in 40,000", "out 20,000").
- **Timeline**:
  - **One grid for every row:** time (6.5rem) · who (1.5rem) · what (the rest) · **stage time** (6.5rem, right-aligned, body 500, tabular). Only a stage fills the right column, so reading down it shows where the request's time went; a stage still open adds "so far" in meta under its time, and its exact start and end are on hover. Under a 34rem card the time moves above the line (`1.5rem · 1fr · 5.25rem`), and the stage time keeps its column. Durations read "1 min 10 s": whole seconds, two units at most ("8 h 9 min", "1 d 4 h"), "under 1 s" (`formatDuration`); screen readers hear them in words. The stage bar's run timer keeps m:ss.
  - **The time** shows only where its relative words change from the row above; a repeated one stays for screen readers (`sr-only`), and the exact moment is on hover.
  - **Who:** a person's avatar, an agent's mark, or for a stage the agent that worked in it; a stage that waited on people more than it worked has a **Clock** (labelled "Waiting on people") and the **wait band**: the whole row on `surface`. The icon and the words ("waiting on answers from Sofia Lindqvist and Finance") carry it; the band only helps the eye find the waits.
  - **A stage** is its status at 500, then one meta line: the work and the wait ("11 min 34 s simulating · 7 h 54 min waiting on someone to try again"), what started it, and the passes under a second it folded ("after Impact mapped and Risk assessed").
  - **An agent step** shows to everyone: "PROTOLAB simulated · 13 min 24 s", with "· est. $2.42" for admins, whose line is the disclosure (`ui/show-more` `quiet`: the line in ink, its label underlined on hover, a muted chevron). A step that went on says so quietly ("1 reply refused, the run went on"); a step that stopped says why, what failed and what to do, with a warning-coloured TriangleAlert and the words in ink: no danger tint, no banner. A running step has a spinning LoaderCircle (still under reduced motion); a running one whose calls are recorded only when it finishes says so ("Running · any calls are recorded when it finishes"; a re-run with no model, such as a Keep, has none) and has nothing to open; never "queued". Once both runs' calls are in and the evaluator scores (ADR 0012 §12.15), a running PROTOLAB step says "Evaluating which run to pick · the evaluator's calls are recorded when it finishes", and the calls so far open.
  - **An open step:** the models as a dense table (Model · Calls · Time · Tokens in · Tokens out · Est. cost; a model's time is the wall time it was busy, so calls side by side count once), then **the calls bars**, "Calls, on the step's own clock": per call its name (an inline button that opens its input and output), its alias in mono, a 0.75rem lane on `surface-muted` with the call's bar in `ink-subtle` placed on the step's window, and its time, right-aligned. A refused or failed call's bar is outlined (`card` with a `border-strong` inset ring) and its time has the TriangleAlert, with "refused" or "failed" for screen readers. The bars are decoration; each call's name and time are its text. **A step or a model that wasn't timed is never drawn:** its models read "not recorded" and one note gives the step's total.
  - **Totals:** one meta line under "Events": "Open for 8 h 29 min · Model work 26 min 41 s · Waiting on people 8 h 2 min · Est. model cost $4.46 at list prices" (the cost for admins only), the figures in ink at 500; one figure a line under a 34rem card. The footer, with Info, says what model work counts.
  - **Folding:** one person's messages inside a minute are one row ("4 messages from Sofia Lindqvist"); empty findings and `explored` are left out; a stage leaves out its reason when another row at that moment says it.
  - **A call's input and output** (25 Nov 2026, a minimal change without an artifact): `ui/modal` titled with the call ("Run 1 · logic, workhorse"): its line (alias, time, tries, outcome; tokens, cost, prompt hash), then "What it was given" (the request, decisions, params as a dense table with `ExactValue`, code and model refs with their commit or version, the record count, cases) and "What it returned" by purpose (a frame's params, outputs and scenarios; a program in source lines and a draft as a diff; an evaluation's scores; questions, findings, areas or the title), never a raw dump. A call from before inputs were stored says so in one line.
  - **States:** a skeleton of the card on the row grid; "Nothing has happened on this request yet." in the card; the timeline's error card with Try again.
- **Skeletons:** surface-muted blocks matching the real layout, as skeleton cards on CR screens. No spinners for whole pages.
- **Contract header:** version, fingerprint (mono), and signatures, each with role, time and status.

**Simulate and Contract components** (no new tokens):
- **Toggle group** (HeroUI `ToggleButtonGroup`):
  - items on `surface`, inside a hairline border;
  - the selected item is on `card` with a `border-strong` ring and a check icon, so selection isn't colour alone.

  Used for Normal · Boundary · Exception.
- **Payout bars:** the readings table is the payout-by-interpretation chart, a single series in one neutral hue.
  - **Marks:** an `ink-subtle` bar, 0.75rem high, grows from a hairline baseline, with a 0.25rem rounded data-end that's square at the baseline.
  - **Labels:** the value sits at the tip, as a link to its evidence. There's no legend.
  - **The approved reading** turns `ink` and carries an "Approved" label.
  - **Never** an accent, agent or status colour on the marks.
- **Evidence row:** the formula in mono, then its sources (icon and link) and the engine's run line, on `surface` while it's the target. Every payout links to one.
- **Threshold slider** (HeroUI `Slider`):
  - a labelled range with a live output and a "Reset to" ghost button, on a `surface` panel;
  - moving it is a what-if: the column is relabelled and a warning says that keeping the value reopens the decision and resets approvals.
- **Signature line:** per signer, an icon (✓ signed, dashed circle waiting, speech bubble consulted), then role, name, and time or "waiting". It sits in the contract header next to the fingerprint it's pinned to.
- **Conformance matrix** (HeroUI `Table`):
  - scenario × system, with each cell a 2rem button holding a conformance cell;
  - the selected cell is ringed in `currentColor` and fills an evidence card below the matrix;
  - on phones, each scenario stacks into a block.
- **Fingerprint chip:** a short hash in mono on `surface-muted`, radius sm, with a copy button. The full hash is in its title.
- **Reveal sums:** two rows, each a label, a sum (rate × basis) and a headline-size total, which links to its evidence, inside a hairline box. Used for "right number, wrong reason".

**Exploration components** (no new tokens):
- **Exploration card:** the health-check list, on Impact after the areas and the size (19 Nov 2026: it was the first card; see **Impact areas**):
  - one row per repo: the state as an icon plus words (Queued, Syncing, Explored at `commit`, Sync failed, No access), with the time;
  - then **LOGIQ · links your words to the code** (ADR 0016's Linker): "Linked 3 areas", and which of the code's words it searched with ("None of your words is in the code, so it searched with the code's own: **search**, **request**…", the words in ink at 500), or "Linked 1 area: <label>. LOGIQ read it as no change" when nothing linked, or, as a Finding, "Couldn't link your words to the code, so it searched with them as written";
  - then LOGIQ's read as the last row.

  A row's time shows only when it differs from the card header's, and every time is relative (exact on hover). The card is the focus card only when LOGIQ failed; Try again is in the stage bar. Explore again re-runs the stage.
- **Function row:** a hairline-ruled row on the area rows' grid (`minmax(0,1fr)` and the 7.5rem state column, 1rem apart), inside an area's code (or a text-only file card), never a card in a card. It has:
  - the name in mono at 600, breaking only after `.`, `(` or `,` and before `_` (`ui/breakable`), and the **state mark** in the state column;
  - LOGIQ's note in body text, "LOGIQ:" at 500;
  - "Cited `file` L58 L61–L64", the lines linking to the file at the snapshot commit through the API's `url` (each a 1.5rem-tall inline target); with no `url`, they're plain text;
  - one meta line: the function's lines, then why it matched: "Matched by meaning: **search**, **request**" (the `concept` why with its terms) and/or "Matches your words: **commission**" (`text_hit`), the terms in ink at 500, joined by `·`.

  No source text is ever shown.
- **State mark** (19 Nov 2026, replacing the reading chip; `ui/state-mark`): LOGIQ's reading of a function, or an area's rollup, as a 0.875rem icon plus words in meta. **It is flat:** no fill, no ring and no pill, so it never makes a row a row of pills (Core principle 3). It sits in a fixed 7.5rem column, so it lines up at one x down area rows, function rows and word hits; in a card under 30rem it drops under the label onto the text edge, still one x. Never a status colour:
  - Likely changes (`Pencil`): ink at 500, the row's one emphasis;
  - Unclear (`CircleHelp`): ink at 400;
  - Read, no change (`Eye`): ink-muted;
  - before a note exists: Reading (`LoaderCircle`, motion-safe only) in ink-muted; Not read and Ranked, not read (`CircleMinus`) in ink-subtle.

  Nothing is labelled Likely until LOGIQ says so. Without notes, nothing is claimed.
- **From the code:** one line on a question card raised from the code, under the question: a code icon, "From the code:", the path truncated directory-first, and the cited lines as a link.
- **Data models card**: the data-model files (e.g. ERPNext doctype JSON) the index matched to the request, as one compact card after the exploration card and before "Not readable yet" (19 Nov 2026: the "Read, no change" card it followed is gone).
  - **The header** holds the title and a meta count, "5 files in erpnext". The repo sits there when every row is from one repo. A mixed list tags each row with the repo badge instead.
  - **One line of body** says what they are, and that LOGIQ doesn't read them.
  - **A data-model row** per file, ordered by rank but with no rank printed. It's hairline-ruled with 0.5rem by 1.25rem padding: the path, truncated directory-first, as a link with the external icon to the file at the snapshot commit through the API's `url` (plain text with no `url`), then why it matched in ink-muted body text: "Matches" plus the request's terms in ink at weight 500, or "Close in meaning to the request". There are no chips and no copy button, and source text is never shown.
  - **More than 3** go behind "Show n more".
  - **None found** is a muted card with "None found" as meta and one line.
  - **No card at all** with no code connection, while syncing, or before a snapshot. It still shows while LOGIQ reads, because the list comes from the index.
- **Person picker:** an option group's per-person options fold into one "Yes" row whose person choice opens as an anchored popover (see **Pickers and choosers**), so the card doesn't grow with the profile. It's used by the author-membership question, which has no "Other" and no money line.

**Impact areas** (option A; ADR 0016 §3; no new tokens, no new icons). Requesters describe outcomes, never code: Impact leads with what changes behind the scenes in their words, with the code mapping folded under each area, and says plainly when nothing links. **It never asks the requester a code question.**
- **Order, in every state:** What changes behind the scenes (or Couldn't link), How much of a change, Also matched your words, the exploration card, Data models, Not readable yet. Cards fill in place as the stage moves; none appears above another later.
- **What changes behind the scenes:** one card (never a card per area). Its header holds the title and meta ("In `PyLyrics-Extractor` · read by LOGIQ 2 hours ago"; the repo only when there is one). Its body is one code-written line summing the rows: "1 area likely changes, 1 is unclear and 1 doesn't change." Then a hairline-ruled list, one **area row** per Linker area (at most 5), in the Linker's order.
  - **Area row:** on the shared grid (`minmax(0,1fr) 7.5rem`, 1rem apart, `card-x` by 0.75rem). The label is an `h3` (under the card's `h2`) at body 500 in ink (balanced, never clamped: labels are at most 60 characters); the **state mark** in the state column holds the rollup, computed by the server: Likely changes if any note is likely, else Unclear if any is unclear, else Read, no change; Not read when nothing was sent. Under the label, one line in ink-muted at most 62ch: the Explorer's note that set the state, as written (before notes exist, the Linker's why). Then the **Show the code** disclosure.
  - **Show the code:** a ghost button on the rows' text edge (`ChevronDown`, rotating when open), "Show the code" / "Hide the code", then " · 2 functions in lyrics.py" (or "in 2 files") in meta, with the area's label in screen-reader text, `aria-expanded` and `aria-controls`. It expands in place (revealing content, so not a picker). While open, the row's note hides, because the same words lead its first function row below.
  - **Area code:** inside the same card, under the row: per file, a **file band** (`surface`, a hairline under it, `card-x` by 0.5rem: the path truncated directory-first as a link with the external icon, a 1.75rem copy button, and the repo's short name in meta at the right, hidden under 30rem), then the area's own function rows, the file's facts as one meta line (the file card footer's facts: top author, authors not in the profile, tests, fix commits, decision tags), then "What it touches · n" for this area's functions. A file in two areas shows in both, with only that area's functions.
- **How much of a change:** a card of code-counted facts only, from `ImpactOut.size`. Never a model's estimate, never a big number.
  - **Header:** the title and "Counted from the code at `453686c`" in meta. **Body:** one code-written line from the counts: "3 functions in 1 file, called from 2 places, both of them tests."
  - **The ledger:** a `dl` of hairline-ruled rows on three fixed tracks (`10rem 2.5rem minmax(0,1fr)`, 1rem apart): the label in ink-muted, the figure at 500, tabular and right-aligned, then its detail in ink-muted with evidence links. The rows: Files, Functions ("4 LOGIQ expects to change, and 1 ranked but not read"), Call sites (a `called_by` hop into the set from a function outside it; "Both in `tests/test_lyrics.py`"), Files without tests, Owners (named people in ink at 500, then "1 author not in the profile · Who is this?"), and Risk, whose figure cell stays empty and whose detail is the **risk level mark** with "from the risk rubric, which reads these counts · Risk". Under a 30rem card the detail drops under the label and figure.
  - **Footer:** `Info` and "Every count is from the index. No model estimates the size."
  - **While linking or reading:** the card shows only "Counted once LOGIQ has read the code, so the numbers never shrink while you look." It isn't shown when nothing linked.
- **Also matched your words:** a card for the request's own text hits that fall in no area: header "Also matched your words" with "4 functions outside the areas" in meta, one body line, "Your own words found these too, outside the areas above.", then rows on the area grid: the function name in mono at 600 over its path (meta, truncated directory-first, a link), the state mark, LOGIQ's note (or "Ranked 13th. LOGIQ reads the top 12 functions of a request."), and "Matches your words: **commission**". The first 3, then `ui/row-list-more`. No card when there are none.
- **Couldn't link this to the connected code** (not linked: a code repo was read and no chosen function is left that LOGIQ didn't rule out): in the areas card's place, a default card (never a danger banner or a focus card; the stage bar's Edit request is the action). Its header has LOGIQ's mark, the title and "LOGIQ · <time>". Its body reads "INCEPTIQ searched for your words and for the code's own, and LOGIQ read what came closest. None of it does what your request describes."
  - **What it tried:** a `dl` of hairline-ruled rows (`8rem minmax(0,1fr)`; stacked under 30rem): Searched (the repo in mono, "at `453686c` · explored 2 hours ago"), Your words and The code's words (each word in ink at 500), and Looked at (each area label with its state mark and Show the code, as an area row).
  - **What it means:** two lines with icons in ink-muted: `ShieldAlert` "Risk is raised one step, to **3 · Medium**, and stays provisional until the request links to code: an impact INCEPTIQ can't see isn't a small one." and `Info` "PROTOLAB has nothing to simulate yet. To try again, edit the request and say what people should see change: what a customer gets, what a report shows." (the stage row's hint, word for word). No question is asked, of anyone.
- **Text only** (the Linker's reply refused twice): today's "Likely lands here" file cards, under one meta line with `Info`: "LOGIQ couldn't link your words to the code, so it searched with them as written."
- **Planning models** (ADR 0016 §7; no new tokens, no new icons, no new `ui/` component):
  - **Order:** a **model card** per chosen model right after What changes behind the scenes, in the stored order, then **Linked, with no line item chosen** when an area has none. The code cards hold only the areas the Linker named in code; an area named in both shows in both, with its own functions or line items. A planning-only project has no code cards, no Data models and no "Not readable yet" (nothing says only code is read once a model was), and never "No code system is connected".
  - **Model card:** the title is the model's name; meta "Planning model · version from 6 days ago · read by LOGIQ 2 hours ago" (the version is the model's last change, a relative time with the exact one on hover; ", synced since" when stale). Body: the rollup line over its areas (while reading, "LOGIQ linked your request to 2 areas in this model and is reading the line items behind them."; a removed model says so). Then area rows on the shared grid, the server's state in the state column, and **Show the line items** ("· 7 line items in 2 modules", or the module's name when there's one), then a row "Outside the areas" (no state) for line items the request's words or meaning chose alone.
  - **Line item row:** the function row's twin, on the same grid: "Module › Line item" (the module in ink-muted, the name at 600, the `›` hidden from screen readers), the state mark (Not read with no note: a line item with no formula is never read), "LOGIQ:" and its note, "Formula" and the formula's start in mono (wrapping anywhere), else "Notes:" and the notes' first line, then one meta line: the format in mono, "Reads 2 line items · read by 3 line items · 4 downstream in 2 modules". Never a cell or a list item. The first 5, then `ui/row-list-more` (one press shows the rest, focus on the first new row). **What it touches · n:** Reader or Input, the name at 500, "reads Selling Price · in Sales Forecast"; the first 10, then 50 a press.
  - **How much of a change, in the card:** an `h3` and one code-written line ("5 line items in 2 modules, read by 14 line items outside them, 482 downstream in all."), then the size ledger's rows (Line items, Modules, Read by, Downstream) and **Not measured**, whose figure cell stays empty: "Owners, tests, churn, fix history and coordination: a planning model has no measure for these yet. They're unmeasured, not failed." Footer: `Info` and "Every count is from the model's formulas. No model estimates the size." Before notes, one meta line says when the counts come.
  - **Linked, with no line item chosen:** "1 area" in meta, one body line ("…the model wasn't among those chosen, or no longer holds them."), then area rows with the server's state (Not read) and the Linker's why. No disclosure. It shows on a code request too, with no model's card beside it.
  - **States:** an area's mark and the rollup in a model card are that model's own (`PlanSystemOut.areas`), so one area can read Likely in one model and Unclear in another; the code card keeps code's. The tab's shape follows `kinds_connected`, so a planning-only project never shows code's words: before any model's line items are in, What changes behind the scenes holds "LOGIQ is linking your words to the models" with the spinner, in the models' cards' place; during Explore again each model card keeps its header and says "Areas show once LOGIQ has linked your words to the models again." ("· reading again" in meta). A stale or removed model makes the exploration Stale, with Explore again. One live region on the tab: the code card's line, else the first model's.
  - **Exploration card:** a row per model (its name, the plugin's name, "Explored at its version from 11 Nov 2026"; Stale or Removed), the Linker's row "links your words to the models" with the systems' terms, LOGIQ's "reads the line items" ("Read 17 line items in 2 models"); the title reads Code explored, Models explored or Code and models explored.
- **Loading:** skeletons for the areas card (title, line, 3 rows with the state column), the ledger and the exploration card. **Linking:** the areas card holds LOGIQ's mark and "LOGIQ is linking your words to the code" with a motion-safe spinner, polite. **Reading:** the rows with their labels, the Linker's why and Reading.

**CR header components** (no new tokens):
- **Request panel:** the request in full, in the owner's own words, in the header band under the status row, so it shows on every tab. The title above it stays short (its first sentence).
  - **Look:** `surface` with no border (a tonal layer; 19 Nov 2026), radius md, 0.75rem by 1rem padding, body text in ink at most 72ch wide, with the line breaks kept.
  - **Clamped to 3 lines,** with a "Show all" / "Show less" link-style button (`aria-expanded`). The button shows only when the text is actually clamped, and screen readers always get the full text.
  - **After an edit,** a meta caption: "Edited by <name> · <time> · the earlier text is on the Timeline".
  - **Omitted** when the title already is the whole request.
- **Run timer:** *(18 Nov 2026: it moved into the stage bar's running line, "LOGIQ is reading the request 0:42", with the same rules; see **The CR stage**.)* While LOGIQ works, the status chip shows the elapsed time, e.g. `Understanding · 0:42` or `Exploring · 3:15` (m:ss, then h:mm:ss), with the spinner (motion-safe only) and tabular numerals.
  - It's `role="timer"`, so it's never announced by itself. The start time sits in screen-reader text and the `title`. State changes (stopping, cancelled, saved) are announced once through a polite live region.
  - When nothing runs, the chip goes back to the status and its time. After a cancel it reads `Cancelled · <time>` with the circle-stop icon.
- **Header action:** *(18 Nov 2026: this is now the stage bar's action slot; the status row is gone, and the risk badge sits on the ID line. The read-only reason moves into the request panel, as its meta caption.)* One slot at the right of the status row; it's full width on phones.
  - **Stop LOGIQ:** a secondary button with the circle-stop icon, while a run can be cancelled. It sits only here, not on the running card.
  - **Confirm in place:** Stop LOGIQ is replaced by "**Stop LOGIQ?** Work so far is kept; nothing more is spent." plus **Stop now** (primary) and Keep running. Focus moves to Stop now. Esc or Keep running returns focus to Stop LOGIQ. While it stops, the button is disabled as "Stopping…".
  - **Edit request:** after a cancel or a failed run, a primary button with the pencil icon. It's the view's one primary. **While the request waits on clarification** (the stage's rows 9 and 9b, 19 Nov 2026) the requester gets it too: as the secondary beside the stage's primary ("See the question"), or as the action itself, not primary, when LOGIQ can't tell what kind of change it is. It's offered until the first approval request locks the request.
  - **Read-only reason:** once approvals have been requested, a lock icon plus one meta line in the slot, e.g. "Read-only since approvals were requested on 13 Nov. Raise a new request to change it."
  - **View-only people** get none of these, and never a disabled control: just the state.
- **Edit in place:** the request panel becomes a labelled text area (the field, at least 8.5rem high, resizing vertically), with a meta hint under it, in ink-muted, which is the field's description: "Saving reads it again from the start; open questions are closed, and answers given stand. The title becomes its first sentence, and the earlier text stays in Conversation." The same words on every path in (after a cancel, a failed run, or while waiting on clarification), so the editor never has to know why it opened. Then **Save and run** (primary) and Cancel edit.
  - **What the hint promises** is what the server does: a changed text closes the old wording's unanswered questions (superseded, and named on the `edited` event), keeps every answer already given, and runs LOGIQ from the start. No confirm: Cancel edit is the undo, and nothing is lost until Save.
  - **An unchanged text while waiting** isn't saved: the server's 409 ("The request reads the same: change it, or reply instead") shows under the field as the error, and the text stays. After a cancel, the same text is Run again as written.
  - **If editing stops being allowed while the editor is open** (an answer arrives and LOGIQ starts re-reading, or approvals are requested), the editor stays, never closing by itself with the text in it: the field turns read-only, Save and run is disabled, and one meta line in ink under the field says why and what's left, "LOGIQ started reading the answers, so the request can't be changed now. Your text stays here until you cancel the edit." It's announced once (polite). Cancel edit closes it.
  - **While saving,** the field is read-only, and the button shows the spinner and "Saving…".
  - **A failed save** keeps the text, gives the field a danger border and `aria-invalid`, and shows the error under the field with an icon and `role="alert"`.
  - No dialog.
- **Cancelled card:** For you's focus card after a cancel, with the LOGIQ mark, "LOGIQ stopped", who cancelled it and when, and that nothing more is spent. Its one action is **Run again as written** (secondary, or primary when editing is locked). Everyone else gets a plain card naming who can restart it. *(18 Nov 2026: Run again as written moved to the stage bar's slot; the card keeps its words and points there.)*

**Home suggestions** (ADR 0009; no new tokens):
- **Row list** (`ui/row-list`; a request's row is the **request row**, see **The CR stage**): Recent and the suggestions are one list. A card whose header holds the title (title size), meta and actions on the right, an optional line and one quiet note; then one hairline-ruled list running edge to edge, every row on the card's padding (`card-x` by 0.75rem), so the text edges of every list line up. A row's link or stretched button covers it: surface on hover, the focus ring round the row. Every row has the same padding and rhythm. A list whose rows have a fixed right column (request rows) gives that column one fixed width, so it lines up across rows and groups; a column never sizes to one row's content. **A column label strip** (26 Nov 2026; Requests only): the header's last line, on the rows' own tracks, holds the polite status at the left ("18 requests", "9 of 18 need you", with Clear filters) and each fixed column's label in meta at 500, ink-subtle, `aria-hidden`; the column the list is sorted by is in ink with `ArrowDown` (turned up for an ascending sort). It's not a table header: the rows stay links in a list, and there's no click-to-sort. The list's name is a visually hidden `h2`. A list may be split into groups: each group is a `surface` heading band (hairline above and below, `card-x` by 0.5rem, meta at 600 in ink with its count in ink-muted at 400) over its own hairline-ruled rows.
- **Suggestions section:** a row list after Recent, a peer card (`card-gap` between them).
  - **Heading:** "Suggestions", with "Last updated HH:MM" and a ghost "Refresh" on the right (19 Nov 2026: the section names it) (admins and editors only).
  - **Under the heading,** LOGIQ's mark and name: "Suggested by LOGIQ from your connected systems. Choose one to fill the box; nothing is sent."
  - **With no requests,** it sits right under the chips.
  - **Never general examples** (nothing that isn't drawn from the project's systems). The static examples are gone, in every state.
  - **With no system connected** the section isn't rendered at all, for anyone, and nor are the chips: there's nothing to draw from, and the composer's line says what to do (see **Composer (Home)**). It returns with the first connection.
- **Suggestion row:** a row-list row holding a stretched button, so the whole row fills the composer. It never creates a request.
  - **Under the text:** the change-type tag, "Touches", two cited entries, then a "+N more" button that expands inline.
  - **Entries:** a planning entry is "model · line item" with a layers icon; a file is the repo · the path in mono, truncated directory-first; a function is the file · the name in mono. On phones the line is two fixed, truncating lines.
  - **Never** a CR ID, a status chip, a risk badge or a date.
  - **Dismiss:** a 1.75rem ghost icon beside the row's button, never inside it. It turns the row into a still `surface` row, "Dismissed · Undo", for a few seconds.
- **Show more**: the first 3 suggestions show, then Recent's ghost **Show more** (`ui/row-list-more`, in the row list's footer, its label on the rows' text edge) adds 10 at a time until all show, and goes. Focus moves to the first new row, and the section's polite region says "Showing 13 of 15". A dismissed row holding its place with Undo counts as shown, so a dismiss pulls no hidden row up until the hold ends; then the limit stays, so the next row fills in and the list keeps its length. A refreshed set starts at 3 again when it arrives; the old set stays as it was while the new one is prepared.
- **Quiet notes:** preparing, a refresh that didn't finish, and "couldn't prepare" are one meta line with an info icon (or a motion-safe spinner while preparing). Never a banner or a status colour. With a connection but nothing stored (nothing synced yet), admins and editors see the section with "No suggestions yet. Prepare some from your connected systems." and Refresh; viewers see nothing until something is stored.

**The CR stage** (no new tokens, no new icons). Where a request is, and its one next step, on every tab and on every Requests row. The API computes it per person (`CrOut.stage`, `CrSummary.stage`); the web never derives a stage.
- **Stage bar:** in the CR header under the request panel, right above the tab bar, at the `cr` measure on every tab. A card-toned box, radius lg, Raised (level 1; `surface` while stopped or archived): the track, a hairline, then the now row. It's a group named "Where <CR> is".
- **Track:** four steps, **Understand · Simulate · Approve · Contract**, an ordered list with `aria-current="step"` and each step's state in screen-reader text. Answering questions is part of Understand: a new question (from the code, or from PROTOLAB's runs) takes the CR back there, because an answer re-runs Simulate. Contract covers building, the signatures and signed. There's no fifth step: later statuses (in development, released) go in the now row's meta.
  - **Step marks** (shapes and icons, never colour alone): done `CircleCheck` in ink-muted; ahead a 1rem hollow ring in `border-strong`, its label ink-subtle at 400; current at weight 600 in ink, its mark by state: your turn a ringed dot (a 2px ink ring round an ink dot), running `LoaderCircle` spinning (motion-safe), waiting `Clock`, failed `TriangleAlert` in `warning`, stopped or archived `CircleStop` or `CircleMinus`.
  - **Joins:** a 1px `ink-subtle` line after a done step, a 1px dashed `border-strong` line from the current step on. Meta size, 500.
  - **Below 40rem** each step stacks its mark over its label (tag size), and the joins run between the marks.
- **Now row:** a 2rem mark, then one title-size line at 600 and one meta line, then the action slot on the right (below it, full width at the touch height, under 40rem).
  - **The mark:** the agent's mark (with its name in the line) while an agent works or when its work is what you act on; otherwise a 2rem `surface-muted` square with the state's icon (`Clock`, `TriangleAlert` in `warning`, `CircleCheck` in `success`, `CircleStop`, `CircleMinus`).
  - **Running** lines name the agent and show the elapsed time beside the line ("PROTOLAB is simulating 1:12", the run timer's rules). They never get a next-step button. "PACTIQ is building contract v2" shows only while the person's own Approve is in flight.
  - **Waiting** lines say who it waits on ("Waiting on Finance and Engineering to sign", "Waiting on answers from Sales Ops"), with the count in meta ("0 of 2 signed · contract v2").
  - **Times** in the meta line are relative, exact on hover.
- **Action slot:** the stage's one button, and at most one secondary beside it (Edit request beside Try again; Run again as written beside Edit request), then More.
  - **Who gets what** comes from routing and signing only, never an app role: the requester gets Approve the behaviour; a signer gets Sign contract v2; a person asked gets Answer N questions; a person involved but not up gets a quiet ghost look (Review the simulation, Open contract v2); a person not involved gets nothing until the contract is signed, when Open contract v2 is secondary for everyone. Stop LOGIQ and Try again follow the existing steering rule (`may_steer`).
  - **Answer, Approve and Sign are committed on the card that shows the evidence** (the question card, Simulate's Approve card, the contract's Sign card). The stage's button opens it: it switches tab, scrolls the card into view (instantly under reduced motion) and moves focus to its heading (`&at=approve`, `&at=sign`, `&at=<question>`). It never approves or signs itself.
  - **One primary per view:** off the tab that commits the step, the stage's button is the primary. On that tab (For you for answers and stated rules, Simulate for Approve) it's secondary, and the card's commit is the primary. **Its words follow the tab:** a button that only opens where its step is committed never promises the action. Off that tab it names where it goes ("Review in Simulate", "Review in For you", "Review contract v2"); on it, beside the card's own control, it names the jump ("Go to approval", "Go to the question"). A button that acts here (Try again, Stop LOGIQ) or already only opens something ("View simulation", "Open contract v2") keeps the API's words (`labelOf`). A quiet look at the tab you're on is left out.
  - **Try again, Run again as written, Edit request and Stop LOGIQ** commit here, Try again and Stop LOGIQ confirmed in place (Stop LOGIQ's pattern). The cards that carried them (For you's failed and cancelled cards, Simulate's failed banner) keep their words and point here.
- **For you** keeps the cards you act on in place (questions, proposals, assigning) and the ones you need to know. A card for a step committed elsewhere (Approve the behaviour, Sign) keeps its words, what it does and who's next, and has no button; the stage's button does it.
- **Request row** (Requests' lists and Home's Recent; it replaces the stage cell, its pips and the Needs you badge on rows). One link per row, stretched over it, to the request's For you; there's no button inside a row. Two lines, on one grid per row: `minmax(0,1fr) 6.75rem` with a 1rem gap (6.25rem and 0.75rem when the card is under 30rem, a container query). There's no table header row, except Requests' **column label strip** (see **Row list**).
  - **Columns, from a 44rem list** (Requests; 26 Nov 2026; a container query): `minmax(0,1fr) 5rem 6.5rem 6.75rem`, 1rem gap. Column 1 holds the title (row 1) and the status line (row 2); the ID (mono at meta size in ink-muted, a Jira key under it in ink-subtle), the time and the risk level mark sit on row 1, baseline-aligned with the title, so each starts at one x down the list. The time and ID stay in the status line as screen-reader text only, so they're read once; the column cells are `aria-hidden`. Under 44rem the row is the two-line row below, unchanged. Home's Recent stays two-line.
  - **The time on Requests** is `updated_at` (the stage's time, else the status time), the field the list is sorted by; with **Newest** it's `created_at` and the column reads Raised. Its title is "Updated 25 Nov 2026, 10:35" (or "Raised …").
  - **The Needs you tag** (26 Nov 2026; Requests): a **Flat tag** (`FlatTag`), "Needs you", leading the status words after the hanging stage icon, inside column 1, so no track moves and it never wraps alone. Only where `needs_you`. It is the row's one emphasis: the words stay ink-muted. Screen readers hear it first in the row's description.
  - **Search hits:** `<mark>` on `accent-tint` with a 1px accent ring (never the tint alone), in the title and the ID. A hit only in the request's words adds line 3 in meta: "In the request: “…against Quarterly **Quota** for each rep.”", the API's snippet (`match.snippet`), never cut on the client.
  - **Line 1:** the title, across both columns, at body 500 in ink, clamped to 2 lines with an ellipsis (`text-pretty`); the link's name is the whole title. It underlines on row hover.
  - **Line 2, left:** the status, in meta, 0.25rem under the title: the stage's icon (0.875rem) hanging in a 1.25rem indent, then its words, `·`, the relative time (`updated_at`: the stage's time, else the status time; exact on hover) and `·` the CR ID in mono: "Approve the behaviour · 2 hours ago · CR-1042". The words are the row words (`rowWords`): the button's label when the step is yours, otherwise the stage line. They are in ink at 500 in Home's Needs you group and in ink-muted otherwise (always ink-muted on Requests, where the tag marks the row), and never truncate: they wrap on the hanging indent. The time and the ID never break inside. An archived row adds "· at Approve". Screen readers get "Step 3 of 4, Approve:" first. **Under 30rem** the time and ID drop to their own line under the words.
  - **Line 2, right:** the **risk level mark**, in the fixed 6.75rem column, starting on line 2's first line, so its bars sit at one x down the list. "provisional" never shows on a row; the CR page keeps it.
  - **Involved and Archived** add line 3, under the status on its indent, in meta: "Raised by <name> · Involves <departments>" (the departments joined as "A, B and C").
  - **The link's description:** `aria-describedby` names line 2's status and the risk, so tabbing down the list hears the stage.
  - **Requests' lists are flat**: one list on every tab, in the chosen sort (default **Last update**, newest first), 25 at a time, then Show more over the flat list. See **Requests**.
  - **Groups** (Home's Recent only, since 26 Nov 2026): **Needs you** first, then **In progress**, each a group heading with its count ("Needs you 2"; screen readers "Needs you, 2"), newest first inside each. A row is in Needs you when the next step is the caller's: `needsYou(stage)`, a primary action that isn't Stop. That takes in a failed run with Try again and a stopped one with Edit request. Everything else open is In progress: running, waiting, and failed or stopped where someone else steers. An empty group doesn't show. The same rule decides Requests' tag and toggle. The card's header says the list's name and "<n> requests"; the access roles never change what a row shows.
  - **Home's Recent** shows the first 3 rows in grouped order (so Needs you comes first). Then a ghost **Show more** on the rows' text edge adds 10 at a time, in the same order, until all show. A group's heading appears with its first shown row and always counts the whole group ("In progress 5" while 1 shows). Focus moves to the first new row, and a polite region says "Showing 13 of 20".
  - Lists refetch every 15 seconds only while a row is running; a row that changes group moves on the refetch, with no animation.
- **More:** a ghost "More" button with `ChevronDown` in the action slot, for the requester while `can_archive`; it opens an anchored menu (Floating) with **Archive request**. Esc or a click outside closes it, and focus returns to More. Never the primary.
- **Archive and Unarchive dialogs:** the first of two exceptions to confirm in place (the second is Retire and Supersede, see **Knowledge base**). A modal dialog, 30rem, the card tone, radius lg, Floating, a dimmed backdrop: the question as its title ("Archive CR-1042?"), what happens as a short list (a running agent stops; questions pause; a contract in sign-off can't be signed, and signatures so far are kept; it moves to Archived for everyone involved; it can be unarchived any time), then the safe choice (Keep it open, secondary) and the commit (Archive, primary). Focus starts on the safe choice; Esc closes it and focus returns to the trigger. On phones the buttons stack, the commit on top. Unarchive's dialog says where the request comes back.
- **Archived:** the stage reads "Archived by you" or "Archived by <requester>", "<time> · nothing runs or asks while it's archived · it was at Approve", with the track muted at that step and **Unarchive** (secondary) for the requester. A page banner at the `cr` measure under the tab bar (the card tone, `border-strong`, radius lg, `Info`) says what's paused and who can unarchive it, and where it went: "Moved to Archived in <project>", the request's own project. Lists follow the tab's project and opening a request never changes it, so when the request's project isn't the tab's, the banner adds a link, "Open <project>'s Archived": the click chooses that project (as Home's picker does) and opens Requests on Archived. The stage bar's polite region says "Moved to Archived in <project>" after an archive and "Back in <project>'s requests" after an unarchive. After Unarchive, a stage the archive stopped reads as stopped (LOGIQ) or didn't finish (PROTOLAB), with Run again as written or Try again. Requests has a fourth tab, **Archived**, after Completed.

**Requests** (revision 2; no new tokens; new icons `Search` and `ArrowDown`). Finding a request fast. The page sits at `data` (72rem), header included.
- **Tabs:** My requests · Involved · Completed · Archived, the scopes, each with its count in meta, ink-muted, tabular, held at 2ch so the tabs don't move as counts change ("My requests, 18" to a screen reader). Counts follow the search.
- **Toolbar** under the tab bar, a wrapping row with 0.5rem gaps: the search, the **Needs you toggle** and **Waiting on** (My requests and Involved only), **Raised by** (Involved, Completed and Archived, only when the list holds two or more requesters), a flexible gap, then **Sort** at the right, over the columns it orders. Under a 40rem page the search takes its own line.
- **Search:** a field (border-strong, 2.25rem) with `Search` in ink-subtle at its start, "Search by title, CR ID, Jira key or words", a 1.75rem clear button once it holds text, `aria-keyshortcuts="/"`. It searches the server across all four lists after a 300ms pause (as Browse): every word must match the title, the CR ID (digits alone match), the request's own words, the Jira key or who raised it. **/** focuses it outside a field; Esc clears it. Search and Sort carry across tabs; the filters belong to their tab.
- **Needs you toggle**: Knowledge base's checkbox-in-a-control (a native checkbox in a 2.25rem labelled control, border-strong, radius md; checked, the accent tint, accent border and `accent-strong` words, the tick saying it's on), "Needs you" and its count in tabular meta, ink-muted: the tab's requests that need you, as searched, before the other filters. Checked, the list keeps only those. In the URL as `needs_you=1`. The control never changes width.
- **Filter buttons** (`ui/filter-popover`): "Waiting on: Anyone". **Active**, the button is the chip: `accent-tint`, an `accent` border and `accent-strong` words with the value at 500, plus a joined 2rem remove button ("Remove the Waiting on filter") that returns focus to the button. No separate chip row. **Waiting on**'s options: Anyone, An agent working ("LOGIQ or PROTOLAB is running"), then a "Departments" group (and "People" when any), each with its count; a zero is disabled. You is the toggle's, never an option. **Sort** is the same button with no active look: Last update (default), Oldest update, Newest, Highest risk, over the whole list; ties by the latest update, then the ID.
- **Status line** (the list header's polite region): "18 requests"; filtered, "9 of 18 need you", "2 of 18 match “safety” and need you", "6 of 18 waiting on finance", then a ghost in ink at meta size: Clear search, Clear filters or Clear all. "Searching" while a search is out; the old rows stay.
- **URL:** `?list=&q=&needs_you=1&waiting=&by=&sort=`, defaults left out; a tab change is a push, the rest a replace.
- **States:** loading keeps the toolbar working, holds the tab counts as 2ch skeletons and draws five skeleton rows on the real tracks. An empty tab keeps today's empty states and the toolbar. No match here but in another tab: "No matches in My requests", "“1048” matches 1 in Completed.", and "Show it in Completed" (secondary, keeps the search). No match anywhere: "Nothing matches “payroll tax”", what search covers, Clear search. The toggle with nothing: "Nothing needs you", where the rest are, "Show every request". A filter hiding everything: "None waiting on finance", how many match without it, "Remove the filter". An error keeps the toolbar and shows the error alert with Try again.

**Home's project picker** (no new tokens, no new icons). The project is chosen on Home and nowhere else; sign-in asks nothing.
- **Headline trigger:** Home's display headline reads "What should we change in <project>?", and the project's name is a native button that opens the project picker.
  - **Look:** the name in ink at the headline's size and weight, with a 0.125rem dotted underline in `border-strong` (3.38:1) at a 0.22em offset. On hover and while open it sits on `surface-muted` (radius sm) and the underline turns solid `ink-muted`. The 2px focus ring. **No chevron:** it would part the name from the "?".
  - **The "?"** sits inside the button, aria-hidden and out of the underline (an inline-block), because a button lays out as one atomic box and would otherwise strand the "?" on its own line. A long name wraps inside the trigger and never truncates; names are capped at 60 characters.
  - **Names:** the h1's accessible name is the whole sentence; the button's is "Project: <name>, change", with `aria-haspopup="dialog"` and `aria-expanded`.
  - **No control without a choice:** with exactly one project and no New project to offer (anyone but an admin), the name is plain text.
- **Project picker:** `ui/picker` in `choose` mode, anchored under the name and centred on it, 20rem wide (a sheet across the width below 55rem), titled "Choose a project".
  - **The search field always shows** ("Search projects"; focus lands there on open), over one group, "Projects in <org>": every project in the org, A to Z, by name only, the current one on the accent tint with a check. The access roles never change what is listed.
  - **Footer:** New project (ghost, `Plus`), for admins only, opening NewProjectDialog; the new project becomes the current one and the admin lands on the Business profile with Add a person focused. No match reads "No project matches “<text>”." (plus "Create it with New project." for admins), and the group label hides.
  - **Choosing** closes it, keeps focus on the trigger, scrolls Home to the top, and announces "Now in <project>." politely. Choosing the current project only closes it. Esc or a click outside closes it and returns focus to the trigger.
- **First-visit ask:** with nothing chosen and more than one project, Home's display headline is "Which project are you working in?", with one centred line in ink-muted ("Requests, integrations and people belong to a project. Choose yours to start. You can change it here on Home at any time."). The composer, the chips, Recent and the suggestions wait until a project is chosen.
  - **The list** is a row list, "Projects in <org>" with "<n> projects" as meta: a stretched button per project (the name at 500 and a `ChevronRight` in ink-subtle), A to Z, no focus card and no primary. Above 6 projects a "Filter projects" field sits over it. Admins get a footer: "Not listed? Create it." and New project (secondary).
  - **Choosing** shows Home for that project and moves focus to the composer.
  - **A stored choice that's gone** asks again, with one meta line and the info icon above the list: "<project>, the project you had last time, isn't in <org> any more."
  - **Exactly one project** is chosen without asking.
- **None yet:** an admin gets "Create your first project", a line ("Requests, integrations and people all belong to a project. Name it after the plan or process that's changing, like Comp plan FY27.") and **New project** as the view's one primary. Anyone else gets "There's no project yet" and "Requests belong to a project, and only an admin can create one. Ask <admin>. It shows here as soon as it exists."
- **Loading and failure:** a skeleton matching the chosen layout (the headline line, the composer, a card); a failure is the error alert "Your projects didn't load", with Try again, and keeps the stored choice.
- **Project line:** project-scoped pages (Requests, Integrations, the connect and connection pages) carry one meta line under the page title (`PageHeader`'s `project`): `Folder` in ink-subtle, "Project:" in screen-reader text, the name in ink at 500, a dot, then the link **Change on Home** (`/?choose=project`, which opens the picker on arrival). The Business profile names the project in its People card's title instead ("People in <project>"), because its Organisation card is shared, and its link reads "choose it on Home". The CR and Contract pages keep naming the CR's own project and never change the choice.
- **Rename project**: on the Business profile's People card header, after the count, admins only (nobody else sees it). **Rename** (ghost, `PenLine`; "Rename <project>" to a screen reader) swaps the header for the name's labelled field in place, never a dialog: "Project name", prefilled, focused and selected, with **Save** (primary) and Cancel (ghost) beside it from 40rem and under it, full width, on phones, and the meta hint "Its requests, integrations and people stay with it." Enter saves and Esc cancels. It is refused as New project refuses (empty, over 60 characters, a name the org has in any case), inline under the field with `CircleX`, keeping the text and the focus. An unchanged name just closes. After a save, focus returns to Rename and "Renamed to <name>" is announced politely; Home's headline, the project lines and the tab title follow, and the slug never changes.
- **Nothing chosen on a project-scoped page:** a muted card, "Choose a project first", "Requests belong to a project, and you haven't chosen one in this browser yet.", and **Choose a project** (secondary), which goes to Home's ask.
- **Keeping the choice:** per signed-in person in this browser, so it survives signing out. Each tab keeps the project it loaded with; new tabs and sign-ins start from the last choice. Opening a CR from another project never changes it. The browser tab's title on Home and the project-scoped pages leads with the project: "<project> · Home · INCEPTIQ".

**Requester-first routing** (ADR 0010; no new tokens, one new icon, `AtSign`):
- **DepartmentPicker:** the one component for mentioning departments and people on Home's composer and in a reply (**@ Mention**; typing @ opens it too) and asking from a question card ("Ask a department"). Home's "Send questions straight to" was replaced by the reply's mentions.
  - **The same everywhere:** one 2.75rem option row per department, never per role, with the name and, as meta, who is in it ("Nobody yet" when empty) and what choosing it will do. The chosen departments show as chips (`Building2`, the name, a 24px remove button). It's an anchored popover (see **Pickers and choosers**) with a filter field above the rows. Done, Esc or a click outside closes it and returns focus to the trigger. Where a person can be asked or mentioned (ADR 0014), it lists people too.
  - **What varies:** the cap is 3 on Home's composer ("Up to 3 in one request") and per reply, and 1 on a question card (radio rows, the proposed department tagged Suggested and preselected); the composer's mentions are stored on the CR when it's sent, a reply's ask when the reply is sent, or asks at once ("Ask Finance").
- **Routing strip:** one neutral strip between a question and its options: `surface`, a hairline border, radius md, an ink-muted icon, a 500 first line and a meta line, actions at the right (stacked full width on phones, in the sticky bar on the answer view). Never a status or accent colour. Used for the proposal ("This needs Finance (comp-owner) to decide. Ask Priya?", with **Ask Priya** and I'll answer), "You're answering for Finance (comp-owner)", "Waiting on Priya since 17:02. You can answer it yourself." and the approval ("Sofia answered this for Finance. Approve it, or choose another answer."). The strip may name a role, because it names the authority.
- **Stated state:** a decision the requester answered for a department, in force for this request until that department approves it. Everywhere a decision shows, it reads `CircleDashed` (the signature line's waiting icon) plus "Stated by Sofia · not yet approved by **Finance (comp-owner)**" in meta, ink-muted, the department in ink; "Stated by you" on the requester's own cards. Never a status colour. A stated card's status reads "Stated" or "Not yet approved" in place of a decision ID.

**Generic Simulate and the contract** (ADR 0012; no new tokens). On a CR with no seeded examples, these replace the readings table, the payout bars, the sliders and the reveal sums, which stay for seeded projects. Simulate's order is: the run summary (the focus card), the system rows with the proposed structure, the flow, the scenarios, Try your own, then Approve, last, with the view's one primary. Every figure comes from a sandbox run; never compute one in the web. **A two-run simulation** (one with picks or the evaluator's scores, ADR 0012 §12) is laid out as **Simulate's two runs** below; the entries here hold for an old k = 3 row, and for the parts both share.
- **Run summary:** the Simulate tab's focus card. The PROTOLAB mark, then "PROTOLAB ran 3 times · results agree on 9 of 11 scenarios" in headline size.
  - **Run chips** (an old k = 3 row; a two-run row's are flat tags, see **Simulate's two runs**): one per run (a hairline box, radius md, 2rem high) with `CircleCheck`, the run and its model alias, e.g. "Run 1 · workhorse · sets the figures", "Run 3 · crosscheck". **Only the alias** the API sends as `model`, never a vendor's or a model's name. The run that sets the figures has a `border-strong` outline. A run that didn't run everywhere is dashed on `surface`, with the `Ban` icon and "didn't run everywhere".
  - **Then:** the agreement tally (agreement marks), a structure line when the runs disagree on the proposed structure, a LOGIQ question pointer or findings when there are any, and the provenance line.
  - **Footer:** the simulation ID, the sandbox calls and the time, plus "Every figure is from running the code; no model states a number." It has no button: Re-run is the stage's, beside Approve the behaviour, confirmed in place there.
  - **Plain words:** "run 1 sets the figures", never "canonical".
- **Agreement mark** (`ui/agreement-mark`; a two-run row's four marks are in **Simulate's two runs**): icon, count and words, never colour alone. On a k = 3 row, 3/3 agree is ink-muted with `CheckCheck`, kept quiet so the exceptions draw the eye. 2/3 agree (`TriangleAlert`) and Runs disagree (`Split`, weight 600) are in ink, with the icon alone in `warning`. "2 of 3 ran · agree" (`Box`) is for a refused or timed-out run. Under the mark goes one meta line of why ("Run 2 read “repeat” as 2+ earlier orders"), and a link when LOGIQ asked about it.
- **Findings, not errors:** a refused run, a time-out and "No logic found for this requirement" are neutral rows on `surface` (hairline, radius md) with an icon and plain words. Never a danger banner. No logic found is the focus card, listing what was read, with Connect a system and Re-run.
- **Provenance badge:** a flat tag (**The Flat Tag Rule**) at meta size: `surface-muted`, radius sm, no border, ink-muted, with its icon; the long form is its `title`.
  - **Kinds:** Generated (`FlaskConical`, titled "Generated by PROTOLAB"); From <model> (`Layers`, e.g. "From IQ Revenue Plan"); From <connection> (`Database`, e.g. "From uat-db"); Added by <person> (`PenLine`, in ink) for a kept record; Tried by you (`Pencil`), for a what-if; From <contract> (`FileText`) for a signed contract's case.
  - **Placement:** one per scenario row. The run summary's provenance line spells out the mix: "6 from IQ Revenue Plan · 3 from uat-db · 2 generated", the more relevant source first. On a two-run row every case also carries who wrote it, as a quiet flat tag under the badge ("Run 1's case", "Run 2's case", titled "Written by Run 2"), then the record ID; a kept record has no case tag.
  - **Planning records** are keyed by list-item codes (`C-0418`, `O-24117`), never names.
- **Field provenance:** when an expanded record holds a field from somewhere other than the record, that field gets a dashed tag-size marker. "proposed · generated" marks a field of the proposed structure; its title and accessible name are ADR 0012's "Generated for proposed <object>". "generated" marks a field the source lacks.
- **System row:** a hairline row in "How it works today, and after the change", never a card in a card. It's an old k = 3 row's system; a two-run row gives each picked system its own **system card**, and keeps system rows only for a system with no pick (a data source), in one card after the system cards, with the proposed structure.
  - **Header line:** the system icon and name, its source truncated directory-first (`…/pricing_rule.py L412–L447 @ a41c9e2`, or "IQ Revenue Plan · REV01 · `Net Price` · formulas read 2 hours ago"), then its role chip and any need chip.
  - **Body:** a Today / After definition list in body text, tied to decision tags or "(the request)".
  - **View code / View formula** (secondary, `aria-expanded`) opens the system's change inline, below the row: the run's draft as a diff, or why there's none, for everyone. There's no tab bar.
  - **View sandbox code** (ghost, `aria-expanded`; "Hide sandbox code" when open) sits under the change, for everyone, and opens two tabs, one at a time, full width: **Cited source** first (the cited lines) and **Sandbox code** (the code compare). Cited source is the default while the picked run has a draft; with none (a consumer, no change, a draft set aside, or a simulation from before drafts) the change already lists the cited sources, so it opens on Sandbox code. `&sandbox=<system>` opens it on the default (`&view=` is the Combined · Evaluation switch); `&pane=source` or `&pane=code` picks a tab, and the default drops `&pane`. The button carries `FileCode` and a chevron; its tabs are `ui/tabs`' tab bar inside the card, under a hairline. The Sandbox code tab leads with one meta line: "The functions the sandbox ran to compute the figures, today and after. They aren't a change to <system>: that's above."
- **Role chip:** a flat, non-interactive tag: an icon and the role in meta on `surface-muted`, radius sm, no border, no hover, so it never takes a button's shape. Never a status colour. The kinds are Change target (`PenLine`), Consumer · must match (`ArrowRight`, ink-muted), Data source (`Database`) and New structure (`Box`). A system can hold several. The Signs off chip shares the look. Need chips (the same tag, ink-muted, no icon) say "Needs a model change" or "Needs a schema change". Drafts are suggested only where the rule lives; a consumer gets no draft.
- **Code compare:** the Sandbox code tab, one pane full width inside the card; the cited source is the Cited source tab before it, never a second pane.
  - **Sandbox code:** the generated function as one diff, today against after (− on `danger-tint`, + on `success-tint`), with a run picker (a native select) and the code hash; no Today | After toggle. On a k = 3 row the run picked follows the change's picker above it. On a two-run card it defaults to the shown run, and the option says so: "Run 2 · crosscheck · picked", or "Run 2 · crosscheck · until D3" on an open close call; the change above it shows that run's draft alone.
  - **Cited source:** each slice as PROTOLAB was sent it, at the snapshot commit, with line numbers and the cited lines on `surface-muted`. Simulate shows source text because the generated code is judged against it; Impact still never does.
  - **Both:** a 2.5rem `surface` header, meta-size mono, each body a focusable, labelled region that scrolls sideways. The footer meta line reads "The only numbers in the code are 0, 1 and −1. Every other value is a parameter with a source."
- **Proposed structure:** the last row of the system list, on `surface`. It says why the objects exist and that their values are generated, then a compact schema table: new object (mono) and its kind, shape, where, and an agreement mark. View DDL / View model change open inline code. The structure disagreement uses the same agreement mark.
- **Scenarios table:** edge to edge. Each row has the scenario (ID · title, the kind tag, "exercises" with decision tags, and Show runs), the record (a provenance badge and the customer or its code), Today (both systems, unless they differ), After (with "−$214.00 loyalty" or "unchanged"; a left-out row reads "–" and "Left out"), and Runs (the agreement mark).
  - **Show runs** opens a detail row on `surface`: the record's fields with their field provenance, an After table per system × run with differences from run 1 underlined, then Edit a copy, or Remove for a kept row.
- **Try your own:** a card with "N of 10 kept" in its header.
  - **Add your own record** (secondary) opens a labelled inline form on `surface` (radius md), never a dialog. The fields come from the record schema. Run in the sandbox (secondary) shows "Running…" on the button only, then a result row with Tried by you. A user's record runs every run's code, so it shows agreement too.
  - **Keep this scenario** (secondary, owner and editors) sits on the result. It adds the record as S12 onwards, which moves the fingerprint: PROTOLAB runs again ("Re-running after Keep", 30 seconds or more), and the owner approves again. The kept row then reads "Kept as S12" with `CircleCheck`.
  - **While a contract is in sign-off,** Keep is confirmed in place in the card's footer, like Re-run: "**This adds S12 to the contract.** Contract v1 is in sign-off: signatures reset, and PROTOLAB runs again", with Cancel (ghost) and Keep S12. Focus moves to Keep S12; Esc or Cancel returns it to the row. With no contract in sign-off, Keep re-runs straight away.
  - **Remove** on a kept row always confirms in place, because it moves the fingerprint and drops a scenario someone chose: "**Remove K-1a2b3c4d?** PROTOLAB runs again", with Cancel (ghost) and Remove K-1a2b3c4d. While a contract is in sign-off it says so: "**This removes K-1a2b3c4d from the contract.** Contract v1 is in sign-off: signatures reset, and PROTOLAB runs again". Focus and Esc work as Keep's. Keep and Remove show only in business review or sign-off, once the current run has finished.
  - **At the cap,** Keep is disabled with its reason beside it: "10 of 10 kept. Remove one from Scenarios to keep another."
- **Approve again** (19 Nov 2026; the stage's row 14a): the behaviour was approved, but no contract is live, because the version was superseded while the fingerprint stayed (a department or tagged person joined during sign-off), or the approval predates Approve building contracts. Only a second Approve builds the next version, so the card asks again instead of showing the approved card.
  - **One line, first in the card body,** above PROTOLAB's statement: body, ink, at most 62ch, no icon, no banner and no status colour (it's the next step, not an error). It's the reason, then what to do: "Finance was brought in, so contract v1 was superseded. Approve again to build the next version." The reason is the stage's `detail` (the `contract_superseded` event's reason), its first letter capitalised and its full stop kept once; with no reason, the requester reads "No contract was built from your approval. Approve again to build the next version."
  - **Anyone else** reads the reason and "<Requester> approves it again to build the next version.", and gets no button, as on the normal card.
  - **The rest of the card is the normal Approve card,** with the same title, parameter list, left-out note and footer, so approving again commits to exactly what's shown. The stage bar reads "The behaviour needs your approval again" for the requester, and "Waiting on <requester> to approve the behaviour again" for everyone else.
- **Parameter list:** in the Approve card, under PROTOLAB's one- or two-sentence statement. A hairline box (radius md) of rows: the parameter with its value at weight 500, then its source in meta, with the request's quote (`Ticket`), the decision tag, who and when, or the cited lines (`Code`). An undecided parameter reads "Not decided · LOGIQ asked D1" with `CircleHelp`, and Approve is disabled with "Approve waits for D1" beside it. Below it, the **left-out note** (dashed `border-strong`, radius md, `Split`) names a scenario the runs disagree on, says it isn't part of what is approved, and that it doesn't block. Approve waits while PROTOLAB drafts, saying so.
- **Drafts card:** on the contract's Drafts tab, one card per system, in a list tab (no focus card).
  - **Header:** the system with its role chip and source. Then "Why:" with decision tags.
  - **Changes:** a section, separated by a hairline and headed in body 600, with each draft as a draft kind tag (Code patch, Schema change, Model change, Formula change: generic, never a vendor's name; a flat tag, **The Flat Tag Rule**), the system's own name beside it, and "Not applied". Then its content: the diff, the DDL, the model change table (the proposed structure) or the formula table.
  - **Assertions:** a second section, in the app's own terms, with expected values from the runs' majority (one run breaks ties). Unit tests for code; a check query that must return 0 rows for a database; a Boolean check line item and expected cell values named by list-item codes for planning ("Net Price · C-0418 · O-24117 · $4,066.00", figures right-aligned and tabular).
  - **A consumer** gets a muted card: "No changes suggested: the rule lives in <system>."
- **Conformance, changed:** the matrix columns are systems, labelled with their role and source ("change target · code @ a41c9e2", "consumer · expected to match", "formulas read 2 hours ago").
  - **A system waiting on new structure** reads "Not checked · needs the model change first" (`CircleDashed`, the not-run look, wrapping to two lines) instead of failing. The evidence card names the object: "waits for proposed Loyalty Eligible?".
  - **A left-out scenario** is a `surface` row: "Not checked · the runs disagree", with Why.
- **Systems this change touches:** a card on the contract's Overview, after the behaviour statement.
  - **One touched row per system,** in three columns (two under 55rem, one on phones):
    - **the system:** its icon, name, source label and role chips;
    - **what's touched:** plain words with counts ("1 function changes: the discount rule. It reads 3 columns of earlier invoices."), with the change kinds and assertion count in meta;
    - **its status:** its column's conformance line at weight 500 ("4 of 10 pass · 6 need the model change first"), with links to Drafts, Its column and In the flow.
  - **Untouched systems** are one collapsed disclosure: "Not touched: HubSpot, Microsoft 365, Jira (request only)".
  - **The same summary, compactly:** one meta line in the contract header ("Touches 3 systems · changes all 3 · not touched: …" with See them), and on each Sign card (`Box` and "You're signing for changes in …").
- **History, changed:** a version's card says what superseded it ("v2 · S12 added by Sofia Lindqvist"), the fingerprint move, that signatures reset, and What changed behind Show more. The old version is tagged Superseded.
- **How the change flows** (no new tokens, one new icon, `CornerDownRight`): on Simulate after the system rows, and on the contract's Overview from its pinned simulation, the same card: `ui/flow-card` (the header, the switch, the lede, the panel and its skeleton), given the simulation's views by `features/simulate` `ChangeFlowCard`. It replaces the node canvas and its dry run there; `ui/flow-canvas` stays for the Knowledge base's Neighbourhood only.
  - **The header:** "How the change flows" (title), then the view switch at its right (`ui/tabs` `SegmentedTabList`: the toggle group's look on tab semantics, so the arrow keys, Home and End move and select; the selected tab has `Check` on the card tone, drawn invisible on the other so the switch keeps its width; full width at 2.5rem under 40rem). **The rule** is the default; **The code path** is `&flow=code` in the URL. Before the API sends a code path the switch hides and The rule shows alone. One lede line per view under the header, ink-muted, at most 72ch, naming the picked run ("run 1", or "each system's picked run") and the cited file or the commit once, in mono.
  - **The rule** (`ui/flow-rule`): Today and After the change side by side, `5fr 7fr` from a 44rem card (a container query) and stacked below, divided by a hairline. Each is an `h3` over an `ol` of the picked run's own lines. A step is a 1.5rem number track (meta, ink-subtle, tabular, right-aligned), then its text (Today's ink-muted, After's ink) at 62ch, then a meta row: its tags and its cite as line numbers only ("L413–L414", the file in screen-reader text). A branch step (`Line.when`, PROTOLAB 0.4.0) leads with its condition at 600 with `CornerDownRight` (ink-subtle), its text and tags on a 1.25rem indent. Several systems get one pair each under a `surface` band with the system's name and role chips. A system with no lines says "PROTOLAB didn't describe this system's logic in words. The code path and the trace still show it." Each step has an id (`rule-<system>-t3`, `-a2`) and tabIndex -1, so the code path can focus it.
  - **Decision tag** (`ui/decision-tag`): a button in the decision tag's look (mono on `surface-muted`, radius sm) with a dotted `border-strong` underline, solid on hover and while open; at least 1.5rem high (1.75rem under 40rem). Its name is "D4: <the answer>". It opens an anchored popover (Floating, radius lg; a sheet across the viewport below 55rem): the label as its title, the question in meta, the answer in body, then "Answered by <name> · <relative time> · Open in Conversation" (on the Contract page, from the version's own decisions, "Open in Decisions"). It is `ui/popover` with a title. Focus goes to Close; Esc, Close or a click outside closes it and returns focus to the tag. Until the conversation loads, the tag is plain.
  - **Assumed tag:** the same popover for a param nobody decided, on the step it shapes (`Line.params`): `CircleDashed` and "Assumed: <the param in words>", a dashed `border-strong` 1px border, ink-muted, never a status colour. The popover reads "Assumed, not decided", the value in words, that nobody has decided it, and the param in mono with the scenarios that exercise it.
  - **The code path** (`ui/flow-code-path`): one section per system. A `surface` band (the system icon, the name at 600, "file @ commit" in mono meta, the role chips), then a `role="table"` grid: from a 44rem card its columns are `minmax(14rem,4fr) 3fr 5fr` with a 1.5rem column gap, and the head row and every row are on `grid-cols-subgrid` with the same padding and gap, so each column starts at one x down the table (principle 1; `e2e/simulate-flow.spec.ts` measures it). The head reads "In the code, in call order · Today · After the change". Below 44rem each row stacks: the function, then a `4.5rem 1fr` grid with Today and After labels. Rows are hairline-ruled.
    - **The function** is a `rowheader`: its name in mono at 500 (wrapping anywhere), indented 1.25rem per depth with `CornerDownRight`, and "pricing_rule.py L412–L447" in meta, or "Not in the code yet" for a step the draft calls but doesn't define.
    - **Today:** "Where the path starts.", "Called at L174 and L177." or "Doesn't exist today" (ink-muted). **After:** "No change" (ink-muted), or the **Changed** tag (`PenLine`) with "Takes `x` too, changes at L415, and calls a new step at L415.", or the **New step** tag (`Plus`) with "Called at L415 by the draft, which doesn't define it: a developer writes it." and "Reads the new `loyalty_tier.customer`" in meta. A line item's formula shows in mono. Changed and New step are on `card` with an inset `border-strong` ring, tag size, icon plus word.
    - **Each cell ends with a link** to the rule steps that cite it ("Rule steps 2–4", no-break; named "…, today" or "…, after the change"). It switches to The rule, brings the step into view with the least scroll (`nearest`, instantly under reduced motion) and focuses it.
    - **Where the draft lands:** under the table, above a hairline: "**Where the draft lands:** `pricing_rule.py`, in `apply_price_discount_rule`, at L415 and L417. It isn't applied." with **View the draft** (`ArrowRight`): on Simulate it opens the system row's change (`&code=<system>`) and moves focus to the row; on the Contract page it opens Drafts. With no draft from the picked run: "The run that sets the figures wrote no draft", and no link.
    - **"In the flow"** (a systems-touched row on the contract) switches to The code path and outlines that system's section in the accent.
  - **Trace one scenario** (`ui/flow-trace`): under both views, a ghost disclosure on the card's text edge (`ChevronDown`, rotating; `aria-expanded`), closed by default, with "For checking the figures: the value each step of the code took for one record, today and after." in meta. Open (`&trace=s5`), a `surface` body with the card's bottom radius: a labelled native select ("S5 · <title>"), then Today and After (`5fr 7fr` from 44rem), each an `ol` of steps (number, the label sentence-cased, the value at 500, right-aligned and tabular, at most 30rem wide) and then the outputs as a `dl` above a hairline. A system with no trace for the scenario says "This scenario didn't run for <system>, so there's no trace." The meta line: "Every value is from running the code in the sandbox: run 1's trace." It doesn't step, move or scroll; the lists sit in a polite live region.
  - **States:** the skeleton is the header with a two-segment switch, two lede lines, then two columns of four text lines (no canvas). With neither lines nor a code path (an old simulation): "Nothing to show yet" with "The rule and the code path show here once PROTOLAB's run carries them." All the words on the code path are code's (`PathRow`), never a model's.
- **The simulation didn't hold** (the same design): when the API says so (`held.held` false; the web never derives it), Simulate's focus card at 52rem (`features/simulate` `HeldCard`, `#simulate-held`) replaces the run summary, the system rows, the flow, the scenarios, Try your own and Approve. The stage row and For you's card are the CR loop's (`mark: "unheld"`); on Simulate the stage's Run again is secondary beside the card's primary.
  - **Header:** the PROTOLAB mark and "The simulation didn't hold" (headline). **Why**, one body line at 62ch, by the API's reason: "Only 1 of PROTOLAB's 3 runs finished, so its figures can't be checked against another run.", "All 3 runs finished, but they agree on none of the 6 scenarios, so no reading can be trusted.", or, on two-run rows, "Neither of PROTOLAB's two runs passed its checks for <systems>, so there's nothing to show.", each then "No result is shown, and nothing goes into the contract."
  - **One row per run** (a hairline-ruled `ul`, the icon in a 1.25rem track): "**Run 1** `workhorse` · Didn't finish" (`Ban` in warning), "· Refused before it ran" (`Ban`), or "· Ran" (`CircleCheck`, ink-muted): icon plus words, never colour alone. Then one sentence from the run's structured failure ("Today's code stopped with an error on every record it was given: it looked up a field the record doesn't have.") and a meta line ("Today's code · 8 of 8 records · `KeyError`"). The class name and the object are the only technical words, in mono; never an exception's message or a trace.
  - **What happens next** (`surface`, radius md): "Run again writes all three runs afresh and takes about 2 minutes. The 2 decisions you've answered stay as they are." for whoever may rerun; anyone else reads "<Requester>, who raised this request, or an admin can run it again." Admins also get **What the checks said**, a `details` disclosure in meta with each failed run's check lines in mono on `surface`.
  - **Footer:** "SIM-0027 · 360 sandbox calls · <relative time>", then **Run again** (the view's primary; `can_rerun` only), confirmed in place: "**Run PROTOLAB again?** It calls the models again, about 2 minutes." with Not now (ghost) and Run again (primary, focused). Esc or Not now returns focus to Run again. On accept the drafting card replaces the card and takes focus; when the run ends this way again, focus moves to the card, announced "PROTOLAB finished, but the simulation didn't hold." Under 40rem the buttons are full width at `touch`.

**Simulate's two runs** (revision 2; ADR 0012 §12; no new tokens; three new icons, `ArrowLeftRight` for differ, `ArrowDownUp` for a score that changed with the order, and `FileCode` for View sandbox code). PROTOLAB runs twice, each run on its own model alias, and a blind evaluator scores both; code picks a run per system, or asks when no score settles it. The web never derives a pick, a verdict or a figure: every count, score and reason is the API's (`picks`, `evaluation`, `matrix`, `runs[].systems`). **Never a vendor's or a model's name:** a run is "Run 1" and its alias in mono (`workhorse`, `crosscheck`); never "canonical", "substance", "majority" or "evaluation failed" either. An old k = 3 row (no picks and no scores) renders the **Generic Simulate** layout, with no section bar and no view switch.
- **The page:** a column of sections at the `data` width, under the stage and the header at 52rem. First the failed banner when the last re-run didn't finish, then the **section bar**, the shared **Summary** section (the run summary, still the focus card), then the view's sections. The URL holds the view (`&view=evaluation`; Combined is the default and drops it).
- **Section bar** (`SimulateSectionBar`): sticky at `top: 0` on a `canvas` (page) backing with 0.5rem above and below, so content passes cleanly under it, at every width (bleeding to the screen's edges on phones). A card-toned bar, radius lg, Raised, 0.25rem inside: the **view switch**, a 1px hairline divider 1.5rem tall, then the section index, a `nav` "Sections on this view" over an `ol` of real in-page links (`#s-systems`), so Back, middle-click and Copy link work.
  - **Links:** 2rem tall, body at 500, ink-muted, radius sm, `surface-muted` on hover, a count after the label in ink-subtle and tabular ("Systems 3"). **The current section** is `aria-current="true"`: `surface-muted`, ink and a 2px ink underline inset at the bottom, shape as well as tone, never the accent (the CR tabs own it). It's the last section whose top has passed 130px from the viewport's top, or the last link at the page's end, read by one scroll listener on `requestAnimationFrame`.
  - **Index:** Combined lists Summary · Systems · Close calls · Flow · Scenarios · Try · Approve (Close calls only while one is open); Evaluation lists Summary · Scores · Systems · Coverage.
  - **A jump** scrolls the section's heading to just under the bar (smooth only without reduced motion), focuses it and records the hash. Every anchored heading has `scroll-margin-top` 4.75rem, and 7.75rem on Evaluation under 55rem, for the run filter that sticks under the bar.
  - **Narrow:** when it doesn't fit, the whole bar scrolls sideways (one scroller for the switch and the links, scrollbar hidden), the current link scrolls into view inside the bar, and the page never does. The bar hides while PROTOLAB runs again.
- **View switch** (`ViewSwitch`): **Combined · Evaluation**, the first control in the section bar: `ui/tabs` `SegmentedTabList`, the toggle group's look on tab semantics (arrow keys, Home and End), the selected tab on the card tone with `Check`. Each view is its tab panel. Switching clears the run filter.
- **Section** (`SimSection`): a `section` labelled by its `h3`: the heading at title size, 600, with tabindex -1, an optional count after it in ink-subtle, an optional meta at the right (ink-muted), then **one purpose line** in body, ink-muted, at most 72ch. 1rem above a heading plus `card-gap` (2.5rem in all) and 0.75rem below it: more space above a heading than under it. **A single-card section's card has no title of its own**, since the heading is its title (Scenarios, Try your own, Approve, the flow and the evaluator's scores). Headings run h3 for sections, h4 for each system or close-call card, h5 for a card's blocks.
  - **Combined:** Systems ("Each system today and after the change, from the run the evaluator picked, and the change it needs."), Close calls ("Where the two runs read the request differently and no score settles it. You decide; nothing is picked until then."), How the change flows (meta: whose trace each system's is, "Run 2's trace for IQ Financial Plan · Run 1's for ERPNext", or "Run 1's trace" when one run shows everywhere, with ", until D3 is answered" on an open close call), Scenarios (meta: "4 from Run 1 · 3 of Run 2's cases"), Try your own (meta "N of 10 kept"; "Run a balance sheet of your own through both runs' code.", the record's noun from the frame) and Approve the behaviour ("What you're approving, and what it still waits for.").
  - **Evaluation:** The evaluator's scores (meta "scored blind, in both orders", or "Scored in one order only; the swap check didn't come back"), Systems ("Each section's score for Run 1 and Run 2, with the reasons and each run's own work.") and Cases and coverage (meta "8 cases · 1 duplicate"; "Whether each case adds something, or repeats another. Advisory: a case the runs disagree on is never dropped.").
- **Run summary, two runs:** the PROTOLAB mark and the headline from `matrix`: "Two runs · agree on 18 of 21 results · 1 close call, asked" ("results" are cells, scenario × system; one run's cells are left out of "of"), with "· ERPNext from one run" or, with no close call, "· the evaluator picked Run 2 for IQ Financial Plan"; one run alone reads "One run, not cross-checked · Run 2 didn't finish". After a failed re-run it adds "· from the last finished run" and the Stale chip. Then two facts on one 4.5rem label column (meta 500, ink-muted): **Runs**, the run chips, and **Results**, the tally as agreement marks ("18 agree · 1 differs · 2 in a close call · asked as D3", the question linked to For you). Then the **findings** (neutral `surface` rows with a hairline and radius md, `Ban` or `CircleDashed` in ink-muted, a 600 lead): the evaluator's scoring didn't come back; every figure is from one run alone; a system from one run because the other was refused there. The footer adds "· every figure is from running the code".
  - **Run chips, two runs:** flat tags at meta size (`surface-muted`, radius sm, 0.125rem by 0.5rem, no border): "**Run 1** `workhorse` · picked for ERPNext", "· picked for nothing yet", "· sets every figure" (one run), "· wrote the frame" when the runs swapped. A picked run's text is ink, an unpicked one ink-muted; a run that didn't finish adds `Ban` and why, in code's words.
- **Agreement marks, two runs** (`ui/agreement-mark` `TwoRunMark`): icon plus words at meta size, never colour alone.
  - **agree:** `CheckCheck`, ink-muted, kept quiet: "Runs agree", "Runs agree on every case".
  - **differ** (verdict `clear`): `ArrowLeftRight`, ink at 500: "Runs differ · Run 2 picked", "Runs differ on 1 case".
  - **close call:** `Split`, ink at 600, the icon alone in `warning`: "Close call · asked as D3"; answered, "Close call · Mei Tanaka chose · D3"; left out, "Close call · left out".
  - **single:** `Box`, ink-muted: "One run" in cells and on cards, "One run, not cross-checked" in the summary and the pick.
  - **A scenario's mark** is its worst cell's: close call, then differ, then one run, then agree.
  - **k = 3 marks:** an old row renders its own marks (above). Screens that count k = 3 marks read two-run cells as them: agree as 3/3, differ as 2/3, close call as a split, and single as the weakest (`partial`), never as agreed.
- **System card** (`SystemCard`; replaces the system row on a two-run row): one `article` card per picked system, labelled by its `h4`. The card-in-card rule holds: its blocks are hairline-ruled rows, not cards.
  - **Header:** the kind icon (`Code`, `Layers`, `Database`) in ink-muted, the name at 600, the role chips, and at the right the system's agreement mark ("Runs differ on 1 case", "Runs agree on every case", "One run", or "Close call · asked as D3" as a link to its close-call card). Under it one meta line in mono, truncated: the source ("BS01 Balance Sheet · formulas read 2 hours ago", or the path and commit, the full commit in its `title`).
  - **Three blocks**, each 1rem by `card-x` with a hairline above, on one 4.5rem label column (the label an `h5` or `dt`, meta 500, ink-muted, on the body's line height so baselines line up; stacked above the content under 40rem): **Picked** (the pick block), **Today** and **After** (a `dl` of the shown run's lines with their decision tags; on an open close call After adds "Not decided: it waits for D3. Until then the flow and the change follow Run 2's reading."), and **Change** (the change block).
  - **Then View sandbox code**, its own hairline-ruled row, for everyone, as the system row's, with the shown run selected in its picker.
- **Pick block** (`PickBlock`): no box. Line 1 at 600, "Run 2 · higher on logic, params and edge cases", then " · scored 11.5 to 7, of 12" in meta (titled "Logic, params and edge cases: the sections that decide figures"). Its variants: "Run 1 · code's choice: both passed every check"; "Run 1 · one run, not cross-checked", with a finding naming the gate the other run failed there ("**Refused: out for ERPNext.** Trace: never reached the cited lines L112–L118, after its retry. The evaluator didn't see that run here."); an answered close call, "Run 2 · Mei Tanaka chose · D3"; an open one, "Nothing yet · scored too close to choose · 11 to 10.5, of 12" with "The runs read it differently on 2 cases. Compare the two readings" (a link to its close-call card); with no scores, "Nothing yet · no scores to choose by" and "Run 2's lines show for now, because it passed more checks." Then at most 3 reasons as a list, each followed by its scenario IDs as linked decision-tag-look tags to their Scenarios rows (`#sc-S7`; an ID never sits inside the reason's text). Then **See both runs' scores** (a text button with `ArrowRight`, only when scored): it switches to Evaluation, brings that system's scores under the bar and focuses its heading.
- **Change block** (`ChangeBlock`): the change first, the code under it.
  - **A change target with a draft:** the draft kind tag (Code patch, Formula change) as a flat tag, then in meta whose draft and "Not applied" ("Run 2's draft for IQ Financial Plan, until D3 is answered · Not applied"). Then **View code** or **View formula** (secondary, `aria-expanded`, a chevron that turns; `&code=<system>`), which opens the change itself under it: that run's before/after diff in a hairline box, radius md. No tab bar.
  - **A change target with no draft:** one meta line, `CircleDashed` and "No draft: the change is described above" (the Today and After lines are the description).
  - **Not a change target:** one meta line and no View button: "None suggested. A consumer only reads the rule; it lives in IQ Financial Plan." (or "None suggested: <system> stays as it is.").
- **Close-call card** (`CloseCallCard`): in the Close calls section, one `article` per open close call. Header: the kind icon, the system (`h4`, the target of the card's links) and, at the right, "Close call · asked as D3". Then LOGIQ's question at 500 ("Does OCI hold the translation difference?") with one meta line on how far apart the runs are ("The runs differ on 2 cases and scored 11 to 10.5, of 12: too close to choose.", or "…and there are no scores to choose by."). Then the **readings**. Footer: "Until D3 is answered, the flow, the trace and the change follow Run 2." and **Answer D3** (secondary), to For you's question. Nothing is picked here.
  - **Readings** (`Readings`): two panes in one hairline box (radius md), side by side from 55rem with a hairline between them and stacked under it. Each pane, 1rem inside, is a `section` named "Run 1's reading": an `h5`, "**Run 1** `workhorse` reads" (the shown run adds "· the higher score" when scores chose it), that run's own After line for the system, then a small table of the differing cases' figures, "S3 · OCI" in meta and the figure at 500, tabular and right-aligned.
- **Scenarios, two runs:** the union of both runs' cases (and kept records) in one table, Scenario · Record · Today · After · Runs. The Record cell has the provenance badge, the case tag and the record ID (see **Provenance badge**). After is the picked run's figure, one per system unless they differ; a close-call cell adds both runs' figures in meta ("Run 1 −$468,300.00 · Run 2 −$420,000.00"). Runs is the scenario's mark: a differ adds **Show Run 1's figure** (a text button with a turning chevron, `aria-expanded` and `aria-controls`; "Hide Run 1's figure" when open), revealing "Run 1: Balanced"; a close call adds the system and "asked as D3" linked to For you. A footer meta line counts the coverage duplicates held out of Combined, linking to Evaluation's coverage. No more 3/3 or 2/3 here.
- **Score meter** (`ui/score-meter` `ScoreMeter`): the evaluator's 0–4 level. Four pips, 2.75rem by 0.5rem in all, ink for the score and hairline for the rest, half a pip for .5, `aria-hidden`. The text carries the meaning: "3.5 of 4" at 600, tabular, then the level word in meta, ink-muted (4 Right, 3 Mostly right, 2 Partly right, 1 Mostly wrong, 0 Wrong), or, where the two orders' scores differ, "the two orders gave 3 and 4". Never colour.
- **Higher tag** (`HigherTag`): a flat tag with `Check`, "Higher", beside the higher side's score in a section. None on a tie or when both are good.
- **Evaluator card** (`EvaluatorCard`): a peer card (the run summary stays the focus card), untitled under its section. One line on blindness ("The evaluator saw the two runs as A and B, never their models, and scored each section on fixed levels, twice, with the order swapped. Each score is the mean of the two. It writes no code and no figures: every figure is from the sandbox."), "**Overall: Run 2 scored higher** · 54 to 49.5, of 60" (the higher total first), up to 3 reasons, then "Show n more", and a **How the levels read** `details` with the five levels. With no scores it's one `CircleDashed` line: "**The evaluator's scoring didn't come back.** Below are each run's code checks and its own work, not scored. Where the runs' figures differ, nothing is decided until you answer."
- **Evaluation system card** (`EvalSystemCard`): one `article` per system that has a pick or scores (the target of See both runs' scores, `#e-<system>`). The header as the system card's, its mark reading "Run 2 picked · scored 11.5 to 7, of 12" (or "Runs agree · Run 1 picked", or the close call's), then the evaluation table. An open close call adds a footer: "Close on the sections that decide figures, and the figures differ: the business decides, not the evaluator." and **Answer D3** (secondary).
- **Evaluation table** (`EvalTable`): a native table, edge to edge in the card, with a screen-reader caption. Columns Section (28%) · Run 1 · Run 2; a column header is "Run 1 `workhorse`" and the picked run's adds "· picked". The header row is `surface`, meta at 500, ink-muted; rows are hairline-ruled, cells 0.75rem inside, top-aligned.
  - **Rows:** **Code checks** first ("Gates, before any score"), then the API's sections in its order: Logic, Params, Edge cases, Explanation, and Draft when either run wrote one. A row header has the section at 600, what it judges in meta ("Faithful to the request and the cited formulas", "Uses the decided parameters", "Sensible results on every case, its own and the other run's", "Clear today and after lines") and its pick in meta ("→ Run 2 higher", "Both good", "Tie", or `ArrowDownUp` with "Tie · the score changed with the order"), so a screen reader hears the pick before the cells.
  - **A cell:** the score meter with Higher on the higher side, that run's reasons as a list (at most 48ch) and its scenario IDs, then **its own work**: Code checks, "4 of 4 passed" (`CircleCheck` in `success`) with a failed gate as a finding row in code's words and **Show the checks** (a `details`, one line per check in plain words, each icon plus words); Logic, "Cites `REV01.Net Price`" and **Show the code** (a `details` holding that run's to-be as a focusable, labelled mono block on `surface` that scrolls); Params, each param it read (mono) with its value and source, or "read, not used"; Edge cases, a small table of only the cases where the runs differ, then "The same as Run 1 on the other 7 cases"; Explanation, its After line (and Today when the runs' Today lines differ); Draft, its kind tag and "Not applied", or "No draft from this run".
  - **With no scores**, every score, reason, Higher and pick hides, and each cell reads "Not scored" (`CircleDashed`) over the run's work. **With one run passing** on a system the scored rows collapse to one line, "Not scored: only one run passed the checks for ERPNext"; with one run alone everywhere, only its column shows ("Nothing to score: only Run 1 passed.").
  - **Under 55rem** it re-lays as blocks: the head row hides, each row stacks its header over its cells, each cell is led by its run's label, and the explicit `role="table|row|rowheader|cell|columnheader"` keep the table's semantics. The styles are scoped to the table's own cells, never the nested edge-case tables.
- **Run filter** (`RunFilter`): under 55rem only, under the Systems heading, a labelled group ("Show the scores of") of two `aria-pressed` buttons, "Run 1 · `workhorse`" and "Run 2 · `crosscheck`", 2.5rem high, ink-muted, the pressed one on the card tone with a `border-strong` ring and `Check` (drawn invisible on the other, so neither shifts). It shows only the pressed run's cells, sits in the URL as `&run=2` (Run 1 drops it), and sticks right under the section bar (`top: 4.25rem`) on a `canvas` (page) backing, its group lifted to Floating while the view scrolls. It filters columns; it isn't a tab.
- **Coverage card** (`CoverageCard`): untitled under its section. A table, Case · Written by · Coverage · In Combined: the case (ID · title, at 500), the case tag as a quiet flat tag ("Your record" for a kept one), "Adds a case" (`Check`) or "Repeats S1" (`Copy`) with up to 2 of the evaluator's reasons in meta at 48ch, and "Yes" or "No: a duplicate with the same results". With no coverage: "No coverage came back: every case shows in Combined."
- **Running and stale:** while PROTOLAB runs again the section bar and the view switch hide, and the summary and Combined stay. After a failed re-run the last finished results stay, interactive, under the failed banner, and the summary says they're from the last finished run.
- **Evaluating (provisional)** (ADR 0012 §12.15, accepted 25 Nov 2026; built directly, no artifact; no new token, icon or mark): once both runs finished and the evaluator scores (`phase: "evaluating"`, `state` still running), the drafting card stays on top, titled "PROTOLAB is evaluating which run to pick", both runs done and the evaluator's step reading "Scoring both runs"; the stage line says the same, with the API's "Both runs finished · they agree on 31 of 31 results" and no button. Below it Combined shows the runs' results: figures both runs agree on are final; everything that depends on the pick carries the **Provisional** flat tag (`ProvisionalNote`, in the Stale chip's place: the tag then "The evaluator is choosing which run to use" once per system card and on the flow, the tag alone under each block label: Picked, Today, Change). Picked reads "Run 2 for now · the evaluator is choosing". A cell the runs differ on (a close call or a difference code picked) shows both runs' figures and no single After, marked "The evaluator is choosing" (`ArrowLeftRight`), never "Close call"; an agree cell whose figures aren't identical reads "Runs agree · provisional". The summary reads "Two runs · agree on 15 of 18 results · the evaluator is choosing which run to use", and its run chips "finished · the evaluator is scoring it". **Hidden while it evaluates:** the section bar and the Evaluation switch, the close calls and their questions, "The evaluator's scoring didn't come back", the didn't-hold card, Try your own, Keep, Remove and the approve slot: **Approve is never reachable**. At the finish the view swaps in place, Approve returns, and focus nobody owns goes to the run summary's heading.
- **Approve, two runs:** an open close call's question waits like any open question: "Approve waits for D3."

**For you's close-call question** (the question card's variant, ADR 0012 §12.8; a question keyed `reading.<system>`): the requester's alone, as a For you focus card with the question card's header.
- **Headline:** code's template, "The two runs read IQ Consolidation Plan differently on 2 cases. Which is right?"
- **Routing strip** (`Split`, ink-muted): "**A close call between PROTOLAB's two runs.** Their figures differ and no score settles it, so you decide. Figures are from the sandbox."
- **Option rows** (2.75rem or taller): **Run 1's reading** and **Run 2's reading** as each row's title, then, at 400, that run's After line in ink and its sandbox figures in meta, tabular: "2 of 7 cases change · OCI −$468,300.00 on S3 · −$61,200.00 on R2-02" (the output named where it changes, "on S3" never split). Other is **Neither: say how**, with "PROTOLAB runs again with your answer as a decision."
- **Why it matters,** behind Show more, without "Figures come from the engine."
- **Footer:** "Asked you, the requester · see both runs on Simulate" (Simulate a link), no Ask a department, and **Answer** (primary). Choosing a run's reading re-uses that run's figures with no model call; the system card's Picked block then reads "Run 2 · Mei Tanaka chose · D3".

**The contract's picks card** (`PicksCard`): on a contract pinned to a two-run simulation, the Overview's simulation card is **How the figures were chosen**, in place of How sure the simulation is. The PACTIQ mark, the title and "from SIM-0031" in meta; the run chips as flat tags ("**Run 1** `workhorse` · picked for ERPNext", "· picked for nothing"); then a table under a hairline, System · Run · How · Why, from `ContractOut.picks`, read from the pinned simulation and never copied: the system at 500; the run's label at 600 and its alias in mono, or "None"; How as an agreement mark ("Runs differed · the evaluator", "Runs agreed · higher total", "Close call · Mei Tanaka chose · D3", "One run · not cross-checked", "· code's choice") with "scored 11.5 to 7, of 12" under it in meta; Why, the first reason, or "Close call: the runs read it differently and nobody chose". The footer's meta note says a close call nobody chose leaves its differing cases out of the contract with "Close call" as the reason, shown to every signer.

**Database connect** (ADR 0013 §9; no new tokens, one new icon, `Table2`):
- **Connect flow:** the same three steps. "Connection details" (hint "Saving tests it") replaces "Sign in with …"; then "Tables for <project>" and Connected.
- **Credentials form:** the step's focus card, "Which database does <project> read?". Its parts, in order:
  - **Intro lines** (icon plus body, like Sign in): it reads structure now and rows only when PROTOLAB simulates; use a read-only user, because saving checks it; everyone in the project uses it.
  - **A script disclosure:** "Show the script for a read-only user".
  - **Engine:** the toggle group (Postgres · MySQL · SQLite, native radios, the check icon on the selected one), with "MariaDB connects as MySQL. SQLite is a file you upload." as meta. On phones it's a 3-column grid at the touch height.
  - **Server fields:** host and port on one row (port 8rem), database and user on the next, then the password (at most 28rem). Host, port, database and user are mono with `translate="no"`, no autocomplete and no spellcheck. The port follows the engine's default until someone types their own. The password is write-only (`autocomplete="new-password"`); on edit, its placeholder reads "Leave blank to keep the stored password".
  - **TLS:** a fieldset of three question-option rows, each with its meaning in meta: Verify (tag "Recommended"), Require, Off. Then "Add a CA certificate (optional)", a disclosure holding a mono PEM text area, shown only with Verify.
  - **SQLite:** a dashed drop zone (Upload icon, "Choose a file" as a secondary button over a visually hidden file input, whose focus shows on the button). A chosen file becomes a `surface` file row (file icon, name in mono, size, a remove icon button). Under it: "Up to 20 MB…".
  - **Footer:** a meta line ("Nothing is stored until the test passes."), then Cancel (ghost) and **Test and save** (primary).
  - **Testing:** the button shows the spinner and "Testing…" (`aria-disabled`, so focus stays). Fields go read-only and the footer line says what's checked ("Up to 15 s").
  - **Refusals:** one danger banner per refusal, the card body's last element, right above the footer. Focus moves to it, the fields it names get `aria-invalid` and `aria-errormessage`, and nothing typed is cleared. `invalid_field` and the file's refusals show inline under their field instead. `role_can_write` lists the privileges found as mono tags and opens the script inside the banner.
- **Script block:** a `surface` box with a hairline border, radius md: a header row (meta: the engine and "run it as an admin, then enter `iq_reader` here", a copy icon button that announces "Copied"), then a mono `pre` that scrolls sideways and is focusable. The script is filled with the database name from the form.
- **Account card (database):** "Connected as `<user>` · `host:port/database`", with rows for database user, server, engine (with the server's version), encryption and read-only. On Require, the encryption row is a warning line: TriangleAlert plus "**Encrypted, not verified.**", in the warning colour, followed by ink text. Postgres's `CREATE` on `public` is the same kind of warning, with the `REVOKE` line in mono. SQLite reads "Connected to `<file>` · <size>". The footer says "Wrong database?" and offers Change details (ghost).
- **Table picker:** the grouped checklist, grouped by schema (the group header is the schema in mono, with "<n> tables"). A filter field ("Filter tables", with a "Showing n of m" status) sits above it.
  - **Rows:** the table name in mono, then right-aligned meta: "view ·", "about 3,240 rows" (exact on SQLite), and, once read, "14 columns · 2 marked personal", plus a **Columns** expand button (chevron, `aria-expanded`). Before a table is read there's no expand button; one meta line with the info icon says columns show once it's read.
  - **Footer:** "8 of 17 selected · at most 200 · change this any time", plus "· 1 mark changed · saving reads <table> again" when marks changed. **Use N tables** saves the tables and the marks together.
- **Table preview:** opens in place under its row after a dashed hairline; never a dialog or a card. It holds:
  - **Columns table:** column (mono name, a "Primary key" tag with KeyRound, meta lines for "→ refers to `table.column`", the comment and "<n> codes: A · B"), type (in words, with the database type in mono `ink-subtle` under it; on phones it moves under the name), and Personal data (a checkbox per column, its label "Personal data: <column>", with "Suggested" or "Changed by you" as meta). An `other` column is `ink-subtle`, with "Never read" and no checkbox. A marked column shows no codes.
  - **Sample rows** (admins only): "5 rows from the last read · admins only · never sent to a model". It's a scrolling table (a focusable region) with mono cells, right-aligned numbers and a "personal" tag in a marked column's header. **Rows aren't masked**: values show as read, and a personal-data mark means that column's values never go to a model (its code list isn't kept).
- **Connection details card** (connection page, admins only): engine, server, database user, "Password · Stored · never shown again", and encryption (with the Require warning line). **Change details** (secondary, pencil) turns the card into the credentials form in place: the engine is fixed and shown as text, and Cancel is secondary.
- **Table status line:** the ResourceItem row with the `Table2` icon, the name in mono, and the meta "erp_demo · 14 columns · about 3,240 rows · read 10:41". Clock time, because a database is read only on save and "Read them again". The status labels are Up to date, Reading…, Schema changed (warn) and Failed, with the reason as body text under the meta. Failed reads use ReadsFailedBanner ("Read them again" for admins and editors). A health failure ("INCEPTIQ can't read the database", "The database user can now change data") takes the reconnect banner's place, with **Change connection details** as its primary action. Editors and viewers see the status lines only.

**Knowledge base** (ADR 0017 §9; no new tokens, one new icon, `Network`). What INCEPTIQ has stored, for admins: the index, the org's decisions and the signed contracts, read-only apart from Sync now, Re-index, Purge, and Retire or Supersede. It says "entry", "source" and "link", never "node" or "edge".
- **Entry point:** "Knowledge base" with `Network` (Lucide, through `ui/icons`; `Layers` and `Database` already mean planning and a connection) in the avatar menu's Settings section, after Business profile, for admins only. Anyone else who opens `/knowledge/` gets a muted (dashed) "For admins only" card that says to ask an admin (a non-admin can't list the admins, so it names none); the page never renders data it wasn't sent.
- **The page:** the `shell` width (80rem, like Integrations), the headline "Knowledge base", the project line with Change on Home, a one-sentence lede, then `ui/tabs`: **Sources · Browse · Decisions · Contracts**, the tab in the URL. Detail views (an entry, a decision, a contract version, a source's health) are `flow` width (66rem), reached by query string, with crumbs "Knowledge base › <tab>".
- **Sources row** (the Sources card, and each source's resource list): a row-list row on one fixed track list, `1.25rem minmax(0,1fr) 6.5rem 11.5rem`: the system icon (`Code`, `Layers`, `Table2`) in ink-muted; the name at 500 with " · 2 repos" in meta at 400; the entry count right-aligned in meta with tabular figures; the status as a **Status label** (icon plus words, never colour alone: Healthy `CircleCheck` success, "1 needs attention" `TriangleAlert` warning, Refused `Ban` danger, Read `CircleCheck` ink-muted). Line 2, full width under the name: the version in mono and its age ("`erpnext` at `0993447` · read 2 days ago"). An optional line 3 in body says what's wrong in the stored reason's fixed words, never a plugin's message. The name links to the source's health page; the whole row is the link. Under a 40rem card the two right columns fold under the name, status first.
  - **Freshness is the stored version and its age**, plus the last sync's own result. Never "Up to date" or "changed since read": there's no live probe (ADR 0017, resolved question 3). **Sync now** (secondary, `RefreshCw`) sits in every health page's header, right of the title, as the live check, with its polite status beside it ("Queuing…", then "Queued: 7 models sync in turn. This page follows them."). A warning banner keeps only its own fix (Change models).
- **"What's stored" kind table** (`ui/table` inside a card, edge to edge): columns Kind (a link to Browse filtered to that kind, the kind's plural label, never the raw kind), From (Code, Planning, Database; hidden when the table is under 34rem, a container query), Entries and Embedded, both right-aligned with tabular figures. The header row is `surface`, meta at 500 in ink-muted; rows are hairline-ruled, surface on hover, the first and last cells on `card-x`. Embedded reads "Text index" (code), "3,157 of 3,158" with a "1 failed" link to the Index checks, or an en dash named "Not embedded" to a screen reader. The card header's meta gives the totals ("37,082 entries · 120,703 links"); the footer's meta gives the links by kind in one line. A screen-reader caption, "Entries by kind".
- **Browse:** the search field (server search over names, paths, signatures and formulas; results follow a 300ms pause, "Searching…" in the status line) with **Kind** and **Source** as filter buttons that open anchored `ui/popover` radio lists (sheets below 55rem), each option with its count. The status line, `role="status"`: "214 matches for “commission” · showing 12". Results are row-list rows on `1.25rem minmax(0,1fr) 6.5rem`: the system icon, the name (mono for code), the links count in the fixed right column ("9 links", "No links"), and one meta line (kind, where, path, breaking only at `/`). **Show more** (`ui/row-list-more`), 50 at a time, focus moving to the first new row. "Show all N" from an entry arrives as a removable filter chip, "Called by `flt`'s 3,412 callers". No match says what search covers and suggests a shorter word or All kinds.
- **Entry page:** the name as the headline (mono for code) and one meta line (kind · repo at commit, or model · module). Then, in order: a **finding** when its links look wrong (Simulate's **Findings, not errors**: neutral `surface-muted`, `Info`, "Links to check", code-made counts); the Signature (a mono block that scrolls sideways, the docstring, and a link to the lines at the commit; no source body) or the Formula (with "4 of 4 references resolved" and its embedded text behind a disclosure); **Where it came from** as a definition list (connection, repo or model, commit with a copy button, path, lines, indexer, read time); the **Neighbourhood**; **Links**, grouped by edge kind with `surface` group bands ("Called by 4"), 10 a group, then "Show all N in Browse"; and Used in.
- **Neighbourhood graph** (`ui/flow-canvas`, the change flow's canvas and node): one hop round the entry, never the whole graph.
  - **The canvas:** edge to edge on `surface`, hairlines above and below, grown to its content's height. Three columns, `minmax(10rem,17rem) minmax(11rem,17rem) minmax(10rem,17rem)`, 2.5rem gaps, spread across the card: what links in on the left, the entry in the middle, what it links to on the right. **An empty side takes no column** (Core layout principles, 6): the remaining two pack to the start with a 4rem gap.
  - **A node** is a link to that entry: the card tone, hairline, radius md, `0.375rem 0.625rem`; its kind in meta ("Method"), its name in mono meta at 500 (sans for planning names), and where it lives in meta, truncated on one line. Hover takes `border-strong` and underlines the name. Each side's nodes sit under a group label in meta at 500, "Called by · 4".
  - **The centre** is the entry itself, not a link: `border-strong`, `0.625rem 0.75rem`, its kind with "· this entry", its name at body size and 600.
  - **The cap is 6 a side,** across that side's groups. Past it, a dashed "N more" node (no fill, `border-strong` dashed, the count in accent, sans) goes to Links below, or to Browse when its side's biggest group has more than 50, naming that group's own count and kind, as Browse opens it ("Show all 3,412 callers in Browse").
  - **Edges:** SVG, orthogonal, rounded corners, an arrowhead the way the link reads (caller to called, formula to what it reads), all 1.25px `ink-subtle`: **solid** for a resolved link, **dashed** (4 3) for one matched by name only (`edge.attrs.heuristic`). The card footer's legend says so in words, and lists "Matched by name only" only when one shows. Edges are `aria-hidden`; each node carries sr-only text ("calculate_taxes_and_totals called by calculate_commission, matched by name only"), so neither the line style nor the layout carries meaning alone.
  - **Under a 40rem card** it stacks as lists, in to out: the edges and legend hide, group labels gain ← on the in side ("← Called by · 4") and → on the out side ("Calls · 4 →"), and a matched-by-name node says "Matched by name only" in italic meta.
- **Decisions tab:** the org's decisions, since a decision is reused across projects. The card header holds a **Toggle group**, In force · Superseded · Retired, each with its count. The filter row: the search (key, words or request) and a **"This project's requests"** checkbox in a 2.25rem control (border-strong boundary, radius md, accent tint when checked), which keeps the decisions decided or reused on the project's requests; the toggle's counts follow it, and the status line says the scope ("43 in force across Kestrel Components' projects", "24 in force decided or reused on Comp plan FY27's requests"). Rows are row-list rows: the decision in words as the title, one meta line (ID · key in mono · who for which department · when, in CR · "reused in 2 requests" or "superseded by D-0142"). No groups and no per-row badges. The tab's own count is the org's total. Sources' "From requests" summary row counts the project's, and names the org's total.
- **Decision page:** the decision as the focus card (question, answer at 500, engine rules in mono, key and scope, decided by, valid); **What it relied on**, the versions it was decided against, as stored (no then-and-now status); **Reused in N requests** (each with its stage); **History** (decided, superseded, retired, each with who, when and the reason in quotes); then a **Retire or supersede** card whose footer holds Supersede and Retire, both secondary.
- **Retire and Supersede dialogs:** the second exception to confirm in place, because each needs a required reason and its consequences don't fit in place. `ui/modal` `size="sm"`, as Archive's: 30rem, the card tone, radius lg, Floating, a dimmed backdrop. The title is the question ("Retire D-0142?"); a short list of what happens (it stops being reused and the next request asks the department again; a signed contract keeps it; **a request that already holds it keeps it**; it moves to Retired for everyone, with your reason); then a required "Why retire it?" text area (1–500 characters) with the hint "Required. It's shown on D-0142's history, with your name." Supersede adds a radio list of the later decisions on the same key (the only ones that can replace it). The safe choice (Keep it, secondary) takes the focus; the commit (Retire D-0142, primary; "Supersede with D-0184" once one is chosen). An empty reason or no choice is refused inline with `CircleX`, keeping the dialog open and the focus on the field. Esc closes, focus returns to the trigger; on phones the buttons stack full width, the commit on top. After a retire the page's meta reads "Retired by <name> · just now" with `CircleMinus` (the actor's name, yours included), and the Retire card goes.
- **Contracts tab:** row-list groups, Signed, In sign-off and Superseded (a group with no version isn't drawn); a version's page lists what it covers (decisions, systems, behaviour and checks), its signatures and its versions, with **Open contract v2** (secondary) to the real Contract page. Nothing is rendered twice.
- **Health page** (one source): the title with its status label and Sync now; a meta line (who connected it, the scope, "what's shown is as of each read", Open in Integrations); the **Status strip** (Last sync, Entries, Embedded or Text index, Problems); the warning **Banner** when a resource needs attention, naming each one with its fix; the resources (Repos, Models or Tables), problems first, as Sources rows; **Index checks** as a definition list (formula references, calls matched by name only, calls across languages, embeddings, the indexer and its version), each count with a "Show them in Browse" link; and **Stale entries**, whose footer holds **Purge N entries** (secondary), confirmed in place (`ui/confirm-in-place`: "**Purge Q3 Forecast's 412 entries?** They leave the knowledge base and LOGIQ stops reading them. The next read that works stores them again.", Keep them and Purge 412 entries).
- **States:** skeletons matching the rows and cards (no spinner); a muted "Nothing is stored yet" card, linking Integrations, for a project with no connection; an error banner, "The knowledge base didn't load", with Try again; Browse's no match; "No decision is retired." in the Retired toggle; a gone entry's 404, "This entry is gone since the last sync".

## Do's and Don'ts

**Do**
- Show the evidence link for every number.
- Keep one primary action and one focus card per view. List tabs (cards that are peers) have no focus card. On a CR, the stage's button is the primary off the tab that commits its step and secondary on it.
- Give a CR one next step, in its stage bar, on every tab. Commit an answer, an approval or a signature on the card that shows what it commits to.
- Open every CR on For you, with what the person looking at it needs to do or know.
- Put app pages on the paper canvas with card-toned cards, 1.5rem apart.
- Keep each card to one idea; put detail behind "Show more" or the relevant tab.
- Use plain business language in question cards.
- Give every view a skeleton, an error state and an empty state.
- Respect `prefers-reduced-motion`.

**Don't**
- Use gradient text, glow shadows or cards inside cards.
- Use ALL-CAPS eyebrow labels, coloured left borders or emoji as icons.
- Fade sections up on load, or animate entrances on app screens.
- Use more than one accent, or use status and risk colours decoratively (diff lines excepted, always with their signs).
- Fill an agent mark with a saturated colour, put agent colour on numbers, statuses or risk, or show an agent's colour without its name.
- Give people coloured avatars.
- Rely on colour alone, or use raw hex or px in components (tokens only; px only for 1px hairlines).
- Put "…" in a label (button, menu item, link or title): no ellipsis in labels, even for actions that open a dialog or menu ("Assign", "Create department", "Ask someone"). Progress text on a busy button ("Saving…", "Creating…") isn't a label and keeps its ellipsis.
- Expand a picker in place so it pushes the page down: pickers and choosers are anchored popovers (see **Pickers and choosers**).
- Offer a project switcher anywhere but Home's headline: not in the top bar, not on a CR, not at sign-in.
- Show a CR's status chip in its header or on a Requests row (the stage replaces it), or decide a stage's button by app role.
- Put pills on a request row: no risk badge, no "provisional" tag, no stage pips, and no tag but Requests' one flat **Needs you tag** (the row's lines and its columns say the rest).
- Give a shadowed layer a border too, or give a control a shadow (see **The Ring Rule**).
- Ask a requester where in the code a change lands, or offer them a code question: Impact says what it tried, and that it couldn't link (see **Impact areas**).
- Show a size a model estimated: How much of a change is code's counts only.
- Confirm in a dialog, except Archive and Unarchive and a decision's Retire and Supersede (a required reason); everything else confirms in place, Purge and Re-index included.
