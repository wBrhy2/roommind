# PR-08 body

**Pre-release PR (fork):** base `feat/tou-07-energy-tiers` → head `feat/tou-08-energy-tiers-ui`
https://github.com/wBrhy2/roommind/compare/feat/tou-07-energy-tiers...feat/tou-08-energy-tiers-ui?expand=1
Title: `feat: energy tier editor in settings`

Fork pre-release **2.0.8-beta.1**. The UI half of S6: the registry that
PR-07's backend already stores, validates and acts on becomes authorable
from the panel, and the rule editor starts offering the registered tiers
as anchors next to the grid ladder. No Python changes (version strings
only).

## What

**Settings → Energy price — "Other energy sources / tiers"** (between the
dictionary and the fine-tune disclosure, mirroring the fork's ordering):

- one row per tier: **name**, **sensing entity** (sensor, binary_sensor,
  select, input_boolean, input_select, input_number — the whole family the
  activation kinds need), **holds-while** select with the direction-honest
  companions (`Value is above` / `Value is below (negative grid value =
  export)` / `State is one of` with a comma-separated state list /
  `Sensor is on`), **sustained for (seconds)** debounce, **cost per kWh**
  allowing 0 (self-consumed solar) and negative (export credit) with
  blank = unpriced/neutral, an **Active** enable toggle and **↑↓ reorder
  arrows** — list order is priority, so the row order is the behavior.
- A dashed **add row** ("Add energy tier") creates a sane draft
  (`binary_on`, 300 s hold, unpriced, enabled) with a locally unique id —
  ids are generated client-side but never trusted by the server coherence
  checks.
- The explanatory hint states the override semantics plainly (grid tariff
  keeps being tracked underneath; rules can anchor on start and end;
  listed order = priority) and the cost hint spells out what a price below
  the cheapest grid tier invites (pre-conditioning) versus above it
  (load-shifting).
- Saves ride the existing `setting-changed → settings/save` table plumbing
  (one new `plain()` row); registry coherence failures surface through the
  normal save-error banner as `invalid_tou_extra_tier` — the same
  `_tou_extra_tiers_error` checks PR-07 shipped server-side.

**Dictionary transparency fixes** (the plan's "why is this active" line):

- The summary line (`Now: … — Next: …`) and every dictionary row resolve
  tier names through `tier_info`'s `label` — before this PR the summary
  could print a raw registry id (`tou.tier.gen` lookup) where extras have
  no translation key; extras now read as their entry name, priced with
  `kind: source`.
- Extra rows already appeared in `info.tiers` (PR-07); they now render
  correctly without touching the row template beyond the label fallback.

**Rule editor (room card)**:

- Tier selects (anchor grid, arrive charge/coast) list **grid four + every
  registered tier** with the registry name as label.
- Collapsed row summaries and card view rows resolve tier labels through
  the same registry lookup — "Generator · starts · heat Eco · until the
  period ends" reads properly.
- The registry flows `rooms/list tou_extra_tiers` (PR-07 payload view) →
  panel → `rs-room-detail` → both rule-editor instances. No new ws surface.

## Deviations from the fork source (documented, deliberate)

- The fork's editor omitted the **enable toggle** and **reorder** despite
  the backend honoring both; the plan's PR-08 scope ("enable, delete,
  reorder = priority") calls for them, so this rebuild adds both
  (fork-parity would have left the priority list unsortable in the UI).
- Fork's dictionary rows/summary used the label fallback everywhere; the
  04b ported summary line kept the raw grid-table lookup for the current
  tier — fixed here rather than silently inheriting the fork drift.
- 18 locale keys × 4 languages (the plan cites "locales en/de"; upstream
  ships four locales, so de/fr/it got full translations like every prior
  stage).

## Commits

- 35522eef `feat: energy tier editor in settings`

## Test evidence

- **Backend unchanged** — `pytest tests/` still **3866 passed** (the
  registry storage/validation/activation/economics cases shipped with
  PR-07; this PR adds no Python logic, only the version strings).
- Frontend: `tsc && vite build` **0 errors**; `eslint` 0 errors (2
  pre-existing warnings); `vitest` 48 passed; `prettier --check src`
  clean.
- Live check for this stage (owner): bind a template sensor or a real
  Generac status, add a tier in settings, watch the dictionary row flip
  to "Active"/"now" within a cycle, and anchor one rule on its start.

## Notes for the reviewer

- Nothing here changes behavior for installs that never open the section:
  the registry defaults to `[]`, and with it empty the selects show the
  grid ladder exactly as in PR-07's UI.
- The cost field intentionally does not clamp signs — negative is a real
  case (feed-in credit) and the floor already guards the economics
  (`clamp(cost ÷ reference, 0.05, 8.0)` server-side).
- Reordering the registry list is a priority change; the reorder arrows
  are the only way to express it, which is why the fork's missing
  reorder was treated as a bug, not a feature cut.
