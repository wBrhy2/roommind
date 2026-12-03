# PR-02 body

**Pre-release PR (fork):** base `feat/tou-01-timeline-core` → head `feat/tou-02-tariff-sensors`
(stacked diff = sensors only). Open against your fork first:
https://github.com/wBrhy2/roommind/compare/feat/tou-01-timeline-core...feat/tou-02-tariff-sensors?expand=1
Title: `feat: tariff sensors`

**Upstream PR:** retarget to `snazzybean/roommind main` once PR-01 + umbrella exist;
the stack makes each PR's base its predecessor.

---

## What

Publishes the Time-of-Use tariff state as entities: `sensor.roommind_energy_rate`
(current cost with its unit), `sensor.roommind_energy_period` (active tier:
peak/mid/off/ultra_low), and `sensor.roommind_energy_next_change` (timestamp of
the next tier boundary, with the coming tier as a `next_tier` attribute). These
are the automation/dashboard surface of the tariff engine from PR-01 — automations
can now pre-heat on `sensor.roommind_energy_period` state changes or read
`sensor.roommind_energy_next_change` as the pre-conditioning deadline. Second PR
of the Time-of-Use stack (<umbrella link TBD>).

## Defaults

No new settings. The entities are created lazily: the first coordinator cycle
that reports an enabled TOU snapshot registers them (and setup registers them
immediately if Time-of-Use is already configured). Without Time-of-Use ever
being enabled, no new entities appear and behaviour is byte-identical to main.
With Time-of-Use later disabled, the entities remain — unknown, with their
attributes — matching the reference fork's behaviour.

## How

Ported verbatim from the reference fork (`tou-legacy-beta23`, `sensor.py`):
`_create_global_entities`, the snapshot reader, and the three entity classes,
following upstream's existing global-entity conventions (same pattern as
`switch.roommind_climate_control`: `CoordinatorEntity`, `{DOMAIN}_` unique ids,
explicit entity ids). The coordinator gains `_maybe_add_tou_entities()`, called
from the existing snapshot publish. On D4 (attributes vs new sensors): the
existing `price_level` attribute is per-room and tied to the simpler Electricity
Price feature; the tariff state is global and provider-independent, so it gets
its own entities — minimal additions, no changes to existing ones.

## Tests

7 sensor-platform cases ported from the fork (creation, lazy registration at
setup when enabled, rate value/unit + disabled-state, period incl. "unknown"
reading as None, next-change timestamp + `next_tier` attr, empty-state). Full
suite: 3792 passed; ruff/mypy clean. Manual: on the reference instance against
a live Hydro One feed, the three entity values match the fork panel's live
readings; toggling `tou_enabled` reproduces the fork's present-but-unknown
degradation.

## Invariants kept

- 1: nothing changes for installs that never enable TOU.
- 5: unresolved tariff ⇒ unknown states, never guessed tiers.

## Version

`2.0.0-beta.1` → `2.0.2-beta.1` (manifest + const.VERSION together, per the
porting plan's pre-release scheme; drop this hunk at maintainer discretion).
