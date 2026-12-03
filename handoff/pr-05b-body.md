# PR-05b body

**Pre-release PR (fork):** base `feat/tou-05a-rule-library` → head `feat/tou-05b-rule-rows`
https://github.com/wBrhy2/roommind/compare/feat/tou-05a-rule-library...feat/tou-05b-rule-rows?expand=1
Title: `feat: tariff rule rows on the room card`

Fork pre-release **2.0.5-beta.2**. Frontend-only stage: the card editor
consumes PR-05a's rule library contract. No Python logic changes (version
strings only).

## What

The room card gains a **Tariff rules** section (visible only while the
global Energy price switch is on, per D8): a card summary of the room's
rule rows plus an edit dialog for authoring them.

- **Row grammar** — each row is `(action)(anchor)(heat)(cool)(end)`: set /
  raise / lower / arrive anchored on a tier boundary start or end, a heat
  and/or cool value (blank side = the rule skips that mode), and an end
  (the anchored period, a fixed duration, or a wall clock). Optional days
  and an HH:MM between-window complete the sentence, exactly matching the
  engine's `TouManager._rule_records` fan-out.
- **"Arrive"** (reach a temperature *by* a moment, then let the room coast
  there on stored heat) exposes its two submodes as the backend infers
  them: a clock means "reach by HH:MM" coasting from the charge period's
  end; no clock means coast through the anchored period and arrive at its
  end. Edge/until stay hidden per submode — each mode owns them.
- **Named targets** — a side set to Comfort/Eco tracks the room's own
  configured schedule temperatures (and freezes back to that number when
  switched to Fixed). Deltas render in °C/°F-consistent units throughout.
- **Staged edits** — definitions never reach the server until the row is
  saved: collapse, the Save button, or the dialog close (`flushPending`,
  which the room detail runs before dismissing; choosing to keep editing
  an unnamed rule blocks the close and discards nothing). New rules start
  as local drafts with a blank name — walking away unnamed asks to discard.
- **Copy picker** — add a row by referencing any existing library rule
  (usage counts shown, "used in N rooms") or fork a fresh draft; renaming a
  draft onto an existing rule's name simply adopts it client-side, while
  renames onto taken names propagate/fork/merge per the server's identity
  rules (PR-05a).
- **Gate** — the per-room `tou_schedule_enabled` toggle switches the whole
  section; rows stay in place while off (no data loss on temporary
  measures, mirroring the backend's state-blind pruning).
- Arrow buttons reorder rows (row order = engine priority); delete drops
  the reference (the server prunes when it was the last).

Wire-shape helpers (`utils/tou-rows.ts`) pin the emitted payload to the
production `rooms/save` schema (thin references + optional definition,
never a client-carried library id); vitest round-trip cases guard them.

## Deliberate scope notes

- Reorder is arrow-based; the fork's HTML5 drag handle was not ported
  (arrows give the same capability without drag-event edge cases).
- The client-side window badges (the fork's `_windowsFor` preview mirror)
  were left out: PR-05a already ships the authoritative `tou/preview`
  command, and rendering server-computed windows belongs with the rule
  editor's next polish pass, not with the payload stage.
- Store limits / per-room band overrides are PR-05c, not here.
- Card rows are summary-only while collapsed; the fork's mixed
  store-toggle-in-section header is not repeated (the store switch lives
  in the Energy price dialog since PR-04b — one place per knob).

## Commits

- d105fbdf `feat: tariff rule rows on the room card`

## Test evidence

- `vitest` — **44 passed** (40 baseline + 4 new `tou-rows` round-trip
  payload tests asserting the wire shape matches the ws schema the server
  validates).
- `tsc && vite build` (panel + card bundles) — clean; `eslint` — 0 errors
  (2 pre-existing warnings, untouched files); `prettier --check src` —
  clean (this PR also re-flowed one 04b block in `rs-price-shift` that the
  current prettier flagged; formatting only).
- Backend: no Python logic touched — `pytest tests/` stays at **3854
  passed**; ruff/format/mypy clean; `const.VERSION` == `manifest.json`
  (2.0.5-beta.2).

## Notes for the reviewer

- The section renders only when `tou_enabled` (payload key from PR-05a/04b);
  rooms/list also delivers the `tou_rules` library so rows resolve to their
  definitions without a second round-trip.
- `flushPending()` returns false exactly when the user chose "keep editing";
  the dialog close is then blocked, and the staged work stays on the card.
- The rows payload sent to `rooms/save` includes staged definitions only for
  rows the user actually touched; everything else round-trips as stored
  thin references, so a save never rewrites untouched rules.
