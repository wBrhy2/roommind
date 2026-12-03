# PR-01 body — for review before opening against upstream (D5)

**Pre-release PR (fork):** open against `wBrhy2/roommind` `sync/upstream-2.0`
to test as a pre-release:
https://github.com/wBrhy2/roommind/compare/sync/upstream-2.0...feat/tou-01-timeline-core?expand=1
Title: `feat: time-of-use tariff awareness engine`

**Upstream PR (after umbrella discussion is posted):** same body, replace the
umbrella link placeholder with the discussion URL.

---

## What

Time-of-Use tariff awareness for RoomMind: each coordinator cycle the
integration now builds a gap-free tier timeline of the next 16 hours from
whatever your utility exposes — a cost/price sensor plus thresholds, a
period-name sensor (with built-in tariff-word recognition and user-assigned
aliases), tier flag booleans, tariff calendars (`calendar.get_events`),
manual rate-window rows, and any combination of next-change timestamp /
next-price / next-period-name sensors for the future view. The current tier,
price, provenance and upcoming change are published as a snapshot
(`coordinator.data["tou"]` and the `rooms/list` payload). This is the first
PR of the TOU stack described in the umbrella discussion
(<umbrella link TBD>); it is engine-only — sensors, the dictionary panel,
the store layer and tariff rules follow as separate PRs.

## Defaults

`tou_enabled` is default-off. With it disabled, behaviour is byte-identical
to main: the timeline build returns None, the coordinator data and rooms/list
payload gain no keys, and no upstream features are removed or modified in
their defaults. The new settings keys are inert storage until their PRs ship.

## How

New `managers/tou_manager.py` owns source reading and timeline painting
(`async_build_timeline` per 30 s cycle in the coordinator, one call after the
solar computation, before the room loop). `const.py` gains the TOU tier/source
vocabulary. `websocket_api.py` gains save fields + schema for the engine's
settings inputs (sources, calendars, windows, flags, aliases, thresholds, and
the consent-band scalars the follow-up store-layer PR consumes) plus HH:MM /
weekday validation for tariff-window rows. `rooms/list` carries the snapshot
only when TOU is enabled.

## Tests

43 new tests: the tariff-awareness subset of the reference fork's suite
(wBrhy2/roommind, tag `tou-legacy-beta23`, `tests/managers/test_tou_manager.py`
— 36 cases) ported, plus 7 websocket settings/payload cases. Full suite:
3769 passed; ruff/mypy clean; frontend untouched. Manual: with TOU enabled
against a mocked Hydro One fixture (period sensor `ulo_on_peak` + thresholds),
the snapshot matches the fork's live panel (`tou-legacy-beta23`).

## Invariants kept

- 1: TOU disabled ⇒ byte-identical behaviour vs upstream.
- 2: declarative re-resolution every cycle (timeline rebuilt from settings +
  live states; edits/restarts/provider changes self-heal).
- 5: unknown/unparseable sources degrade to "TOU off" shape — never guessed
  tiers (calendars/windows/future-view guard tests).
