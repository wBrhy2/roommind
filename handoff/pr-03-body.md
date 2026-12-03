# PR-03 body (re-cut: backend only)

**Pre-release PR (fork):** base `feat/tou-02-tariff-sensors` → head `feat/tou-03-dictionary`
https://github.com/wBrhy2/roommind/compare/feat/tou-02-tariff-sensors...feat/tou-03-dictionary?expand=1
Title: `feat: tariff price history + dictionary data`

**Scope note (owner decision, supersedes earlier draft):** this PR is
deliberately **backend-only**. The settings UI for this data lands in PR-04b
— the PR that also replaces the Electricity price feature — so no upstream
state ever carries two tariff-settings sections at once. The UI prototype is
archived on `feat/archive-03-ui-settings` (`3da4bf49`) and feeds PR-04b.

---

## What

Gives the Time-of-Use engine a memory and a voice. Per-tier cost observations
persist to `settings.tou_price_history` (14-day rolling min/max/count, writes
throttled to ≥60 s apart, seeded on the first cycle so a restart — or a
provider outage — never blinds the tariff brain). When the bound cost source
is briefly gone, tier classification and the published rate fall back to the
last valid price (1-hour grace window before classification goes honest-
unknown; the snapshot marks the value `rate_stale`). A `tier_info()` builder
renders the tariff exactly as the sources feed it: per tier its price with
provenance (`live`/`next`/`last`/`window`/`cutoff`), the provider vocabulary
observed resolving to it (including words the built-in recognition could not
place, for the alias UI to offer), and honest `next_hint` codes for an
incomplete future view. Third PR of the Time-of-Use stack (<umbrella link TBD>).

## Defaults

No new enablement; rides `tou_enabled`. While Time-of-Use is disabled the
coordinator payload gains no keys (neither `tou` nor `tou_tier_info`) and
behaviour is byte-identical to main. No UI ships in this PR.

## How

`managers/tou_manager.py` gains the observation pipeline
(`_observe_rate`/`_observe_period_state`), persistence
(`_load_price_history`/`_async_persist_history`), the fallback chain
(`_last_rate_for_tier`/`_last_known_rate`) and the view-time `tier_info()`
builder — all ported verbatim from the reference fork
(`tou-legacy-beta23`), minus the extra-tier rows (PR-07) and consent-band
fields (PR-04b). `rooms/list` ships `tou_tier_info` only when TOU is enabled.
Three new `const.py` constants (history window, save throttle, tier-grace).

## Tests

8 dictionary/history/next-view cases ported from the fork suite (live reads,
window/cutoff fallbacks, cost outage on last-known, persisted-history restart
seeding, next-period cost, provider wording in the change slot, incomplete-
future hints) + 2 websocket payload cases (`tou_tier_info` present when
enabled, both keys absent when not). Full suite: 3799 passed; ruff/mypy clean.

## Invariants kept

- 1: TOU disabled ⇒ byte-identical payload and behaviour.
- 2: declarative — history seeds from settings, every view re-pulls live
  sources; edits/restarts/provider changes self-heal.
- 4: stale prices: 1-hour grace for rate-classified tiers; last-known values
  surface marked stale, never blanked.
- 5: unparseable sources ⇒ cutoff/window/last-known provenance or an explicit
  hint — never a guessed tier.

## Version

`2.0.3-beta.1` (manifest + const.VERSION lockstep).
