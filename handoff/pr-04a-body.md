# PR-04a body

**Pre-release PR (fork):** base `feat/tou-03-dictionary` → head `feat/tou-04a-forecast-source`
https://github.com/wBrhy2/roommind/compare/feat/tou-03-dictionary...feat/tou-04a-forecast-source?expand=1
Title: `feat: rate-forecast + relative tariff classification (parity sources)`

## What

Teaches the Time-of-Use engine everything the base Electricity Price feature
could read, so the supersession PR (04b) can retire it without losing
capability: price arrays published as entity attributes (Nordpool
`raw_today`/`raw_tomorrow`, EPEX `data`, ENTSO-e `prices`, Octopus `rates` on
event entities) become real timeline segments; a bound rate with no
thresholds is ranked *relative* to observed prices (quantile bands, unit-
agnostic, negative prices fine, seeded from recorded history so it works
after a restart); a `relative` tier-source mode is added; a steady gate stops
a flickering PV-surplus price from flapping the tier. Pure addition — the
base price feature still runs untouched in this PR. Third PR of the
Time-of-Use stack; umbrella: <umbrella link TBD>.

## Defaults

`tou_enabled` off ⇒ byte-identical to main. Explicit `tou_tier_source` modes
behave exactly as before; "relative" classification only engages when nothing
else can classify, and only with ≥12 h of observed prices — below that the
legacy no-threshold behaviour (plain off-peak) stands.

## How

`managers/tou_manager.py` gains the observation pipeline, relative bands,
hysteresis and the forecast/event source branch inside the same timeline
build. Parsing is *imported* from `utils/price_utils` (`parse_price_forecast`,
`hourly`, `price_thresholds`, `level_of`) — one parser, two vocabularies.
Calendars and manual windows outrank the curve; a flat curve says nothing.
No deletions.

## Tests

11 new cases (forecast shapes with thresholds and without, flat-curve inert,
relative seeding from history, steady-gate timing, switch "on while cheap",
event-domain current slot supplying tier AND price, calendar-beats-forecast,
`relative` mode ws round-trip). Full suite: 3803 passed; ruff/mypy clean.

## Invariants kept

- 1: disabled ⇒ untouched; 5: flat/short evidence ⇒ no guessing, ever;
- 6: direction semantics are declared, never inferred from sign.

## Version

`2.0.4-beta.1` (manifest + const.VERSION lockstep).
