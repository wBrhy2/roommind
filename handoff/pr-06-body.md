# PR-06 body

**Pre-release PR (fork):** base `feat/tou-05c-consent-settings` → head `feat/tou-06-named-targets`
https://github.com/wBrhy2/roommind/compare/feat/tou-05c-consent-settings...feat/tou-06-named-targets?expand=1
Title: `feat: comfort and eco as named targets in tariff records`

Fork pre-release **2.0.6-beta.1**. Small by design: the engine half of S7
(named targets) already landed inside PR-05a's shared apply-time resolver,
and the card side speaks the vocabulary since PR-05b's Fixed/Comfort/Eco
selects. This PR opens the one path that was deliberately left
fork-strict — advanced `tou_schedules` authoring — and lands the fork's
named-target test coverage.

## What

- **`settings/save` record validation accepts named values.** A record
  `{"value": {"mode": "comfort"}}` (or `"eco"`) is now valid: the record
  carries no temperature of its own — the engine resolves it per room at
  apply time (`heat ↔ comfort_heat/comfort_temp`,
  `cool ↔ comfort_cool/eco_cool`, exactly like the card-authored rule
  sides). Unknown modes still reject.
- **Tests pin the promise** (fork `test_named_values_track_the_room_targets`
  and `test_named_arrive_aims_at_the_room_target` ported verbatim, plus a
  raw-record case):
  - a rule with `heat: "comfort", cool: "eco"` aims at the room's own
    configured targets, and **retuning Comfort on the room card moves
    every named rule with it** on the next compile — the
    settings-change-heals promise for rule values;
  - arrive-to-comfort is the flat comfort value without a learned model,
    a decay-derived pre-shoot once the model is confident;
  - a delta action (`raise`/`lower`) cannot carry a named value: the side
    expands to nothing;
  - ws round-trips: `heat: "comfort"` survives the card upsert into the
    library (rooms store only the thin reference), `raise` + named is
    rejected (`invalid_tou_override`), and the opened record path saves
    while bogus modes do not.
- version 2.0.6-beta.1.

## Explicit scope boundary (owner gate)

S7 also says the vocabulary should exist in **upstream's own
schedule-block value editor** ("fixed | comfort | eco | delta | blank
everywhere"). Upstream's block form today offers comfort/own-target
presets — extending it with eco/delta vocabulary changes upstream's
native schedule feature, and the port plan flags exactly that:
*"touches their block editor — ask first."* This PR therefore contains
**zero** upstream-feature edits: only the ported-TOU surfaces. The
block-editor half is surfaced as the open owner question below; if the
answer is yes, it lands as a separate small stage (or as upstream
feedback rather than fork code).

## Commits

- 3cc5bf83 `feat: comfort and eco as named targets in tariff records`

## Test evidence

- `pytest tests/` — **3861 passed** (3855 baseline + 3 manager + 3 ws
  named-target cases).
- ruff check / ruff format / mypy (53 files) clean.
- Frontend untouched — no UI change in this PR (the card's named-side
  selects shipped with 05b); no frontend gates to re-run.

## Notes for the reviewer

- The fork's `test_user_blocks_named_values` was not ported: user
  schedule blocks are a withdrawn feature (upstream's schedule system
  owns that space).
- The named-value branch is a validation opening only; `_value_candidate`
  / `_arrive_candidate` / `_rule_records` are the 05a code paths these
  tests now exercise from the record side as well.
