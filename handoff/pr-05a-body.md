# PR-05a body

**Pre-release PR (fork):** base `feat/tou-04b-energy-price` → head `feat/tou-05a-rule-library`
https://github.com/wBrhy2/roommind/compare/feat/tou-04b-energy-price...feat/tou-05a-rule-library?expand=1
Title: `feat: shared tariff rule library`

Fork pre-release **2.0.5-beta.1**. Backend-only stage: the rule engine, the
ws authoring API and the preview command. The room-card rule editor UI is
the immediate follow-up (PR-05b) — nothing user-visible changes in the
panel with this PR alone.

## What

The rule engine that PR-04a's parity sources were built for. A tariff
**rule** anchors an action to a tier boundary:

> *"at the start of every Peak, set heating to 19 °C for two hours"* —
> or raise/lower by a delta, aim at the room's own Comfort/Eco targets, or
> **arrive**: promise a temperature *at* a wall clock or a period's end and
> let the learned decay model back-cast how warm the room must be *now* to
> coast onto it exactly, conditioning off meanwhile.

Rules live **once**, in a shared library (`settings["tou_rules"]`). Room
cards carry thin rows (`tou_overrides`: `{id, rule_id, enabled}`) that
reference them, so the same rule means the same thing in every room:

- **Propagate** — editing a rule under its unchanged name updates the
  single canonical entry; every referencing room follows.
- **Fork** — renaming a card row onto a fresh name creates a derivative
  that only this room repoints to.
- **Merge** — renaming onto *another rule's* name merges: the incoming
  definition overwrites the canonical entry and every reference to the
  old id repoints (across rooms, in the same save).
- **Prune** — rules are reference-counted, state-blind: rows of a
  disabled schedule section or a Time-of-Use-off room still hold their
  rules (temporary measures never lose data). Only removing the row or
  the room drops the count.

Engine side (`tou_manager`): `row_records` fans a rule out into at most
one record per side (a blank side skips that mode entirely, so a heating
rule can never command cooling); `_compile_schedules` expands records
against the tier timeline into per-side `[start, end)` windows, including
the **in-progress anchor** (a rule on "Peak · starts" fires while Peak is
*already running*, not only at its next start; an "· ends" anchor on the
running period correctly does not); `make_adjuster` gains participation
through rows/records (previously: store toggle only) and applies windows
**after** store shaping, so rules override tier shaping while manual
overrides, mold prevention, vacation and "off" keep their priority.

Advanced authoring keeps the engine's native record format
(`settings["tou_schedules"]`) on the same compile path — validated, never
edited from the card UI.

`roommind/tou/preview` (new ws command) returns the tier segments, the
compiled windows per area (global records *and* per-room rows, mirroring
what the adjuster sees) and per-rule fire counts — the dry-run the rule
editor UI will consume in PR-05b.

## Deliberate deviations from the fork source

- The definition-strip in `rooms/save` is guarded by the rows actually
  being present in the message (the fork ran it unconditionally, which
  would wipe existing rows on any partial room save that omits the key).
- The per-room `tou_overrides` / `tou_schedule_enabled` keys were added
  to `store._create_room`'s whitelist so newly created rooms persist
  them (the fork shipped the same fix; without it the upserted rules
  were pruned seconds after creation).
- Fork features belonging to withdrawn PRs (schedule blocks, base
  schedules, user blocks, extra tiers) are absent: the tier-change
  anchor set here is the grid ladder only; sensor-driven extra tiers
  arrive with their own PR.

## Validation surface

- Room save rows: unique row ids, definitions validated by
  `_tou_rule_def_error` (temp 5–40 / delta 0.5–8 / minutes 5–720 bounds,
  HH:MM clocks and between-ranges, weekday names, arrive-mode rules: a
  tariff period is required, fixed durations are meaningless, a clock
  must parse) → `invalid_tou_override` / `duplicate_tou_override_id`
  before anything is written.
- Direct library/records saves: unique rule ids + names, per-entry
  definition checks, record shape checks (phase/until/minutes/clock/
  until_tier/between/value) → `duplicate_tou_rule_id` /
  `duplicate_tou_rule_name` / `invalid_tou_rule` /
  `duplicate_tou_schedule_id` / `invalid_tou_schedule`.
- The optional `id` echoed inside a row `definition` is stripped — ids
  are library-owned (a client-carried id would corrupt merge remaps).

## Commits

- 8d22befd `feat: shared tariff rule library`

## Test evidence

- `pytest tests/` — **3854 passed** (baseline 3821 + 22 new manager rule
  tests + 11 new ws tests), `ruff check` / `ruff format` / `mypy` (53
  files) clean.
- New manager tests: window ends (fixed minutes / tier window / next
  change / clock with next-day roll / tier-change cap), side blanks,
  record fan-out + broken references, named Comfort/Eco targets,
  in-progress anchor (starts fires, ends does not), arrive decay curve
  (boundary-derived floor, lands exactly on promise, flat fallback
  without a model or with wrong drift direction, clamped by the consent
  band), days filter, preview including room rows, arrive-then-coast
  chain, fires-every-occurrence + plain-relative shift, room scoping
  and enabled toggling, schedule-section gating (disable keeps rows),
  malformed rules compile to nothing.
- New ws tests: upsert strips definitions, propagate / fork / merge
  (cross-room repoint), prune on row removal **and** room deletion,
  invalid row rejection before write, direct library + record validation,
  preview fallback without a running engine.

## Notes for the reviewer

- Participation changes: a room with rows but no store toggle now gets an
  adjuster. Rooms that never touched tariff features are byte-identical
  (no records → same early-None as before; the 61 existing manager tests
  pass untouched).
- `preview()` is engine-side and UI-agnostic on purpose — the follow-up
  card editor renders it, plus per-row "would fire N times" badges.
- D8 unchanged: the room energy box (and with it the rows UI in 05b)
  renders only when global `tou_enabled` is on.
