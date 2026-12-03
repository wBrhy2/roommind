# PR-11 body

**Pre-release PR (fork):** base `feat/tou-12-tou-guide` → head `feat/tou-11-version-fence`
https://github.com/wBrhy2/roommind/compare/feat/tou-12-tou-guide...feat/tou-11-version-fence?expand=1
Title: `test: fence const.VERSION against manifest.json`

Fork pre-release **2.0.13-beta.2** — the patch digit continues the released
sequence after 2.0.12-beta.1 (2.0.10/11 were plan numbers for stages that
dissolved or never shipped). The "anytime" item, now taken: one small
fence so the two version files can never drift apart again.

## What

`tests/test_const.py::TestVersionLockstep`, ported from the fork:

- resolves `manifest.json` from the package directory (the test locates
  `custom_components/roommind/manifest.json` from its own path), so a
  stale copy elsewhere in the tree cannot mask drift;
- asserts `manifest["version"] == const.VERSION`;
- the failure message names both files and both values, making a
  forgotten bump a two-second fix.

**Why it exists:** RoomMind's boot check offers a "restart required"
repair when the in-memory version and the on-disk manifest disagree after
a hot deploy. If a *release* bumps only one of the two, both deployed
values bake the disagreement — every boot re-creates the repair and no
restart ever converges it. That exact loop shipped on the legacy line's
beta.18–21; this fence is what would have caught it. Proven live during
this stage: scratch-bumping `const.py` alone made the test fail with the
two-file message (the scratch change was then dropped).

Test + version-file change only — zero runtime code.

## Commits

- d09e1fcb `test: fence const.VERSION against manifest.json` (3 files: the
  fence, plus `const.py`/`manifest.json` bumped together to 2.0.13-beta.1
  — a nice free demo that the pair moves in lockstep)

## Test evidence

- `pytest tests/` — **3867 passed** (3866 baseline + the fence case).
- ruff check / format / mypy clean.

## Companion notes

- **PR-10 was dissolved before running:** the audit showed upstream's base
  already ships complete French/Italian (1074 keys at `cd594d98`, zero
  missing), every TOU stage carried all four locales from the start, and
  the final 1247-key × 4-file set has zero gaps and zero
  interpolation-param mismatches — 172/173 TOU strings equal the fork's
  own (the one difference is the deliberate `{unit}` fix from PR-05c).
- With this commit, **the actionable port queue is complete**:
  `01 → 02 → 03 → 04a → 04b → 05a → 05b → 05c → 06 → 07 → 08 → 12 → 11`,
  pre-releases `2.0.3-beta.1` … `2.0.13-beta.2`. What remains is
  owner-side: the live test pass over the stack, the umbrella post +
  upstream PR submissions, and the gated discussions (PR-06's
  block-editor half, PR-09, PR-13, PR-15).
- 19a73e1d `chore: bump version to 2.0.13-beta.2 (rebuilt stack with store-lifecycle
  fix)` — the stack was rebuilt 2026-11-18 after the owner's pre-release testing
  caught a setup-lifecycle defect introduced in PR-04b (see that PR's body); every
  branch from 04b onward carries new SHAs, semantics unchanged elsewhere.
- c4d8230d `refactor: rename tariff schedule UI to energy price rules (D7 naming)`
  — owner-facing naming pass across all four locales + the TOU guide.
- c570793d `fix: energy price rules card view mode must open the editor` — the
  rules component rendered summaries but never dispatched `edit-click`, unlike
  every sibling section, so the fully built editor dialog was unreachable from
  the room view (empty state included).
- 33afe3a7 `chore: bump version to 2.0.13-beta.3`.
- ad9041ed `fix: settings energy-price summary must not round the rate to whole
  units` — the tile summary passed `formatNumber`'s defaults (0 decimals), so a
  typical 0.1xxx CAD/kWh printed as "0 CAD"; now up to 4 decimals, matching the
  dictionary formatter.
- ae8a65fc `chore: bump version to 2.0.13-beta.4`.
- 91111dbd `fix: allow draft extra tiers so 'Add energy tier' can save` — the add
  button creates a draft row (valid id and name, empty entity_id) and saves it so
  it can be completed in place, but the registry validator rejected empty sensing
  entities outright; every click errored. The manager already treats entity-less
  tiers as never-holding, so drafts now save, sit inert, and appear in the tier
  dictionary until bound.
- dba14488 `chore: bump version to 2.0.13-beta.5`.
- da7ff931 `feat: tier hold-off becomes HA's 'For at least' duration input` — new shared/rs-duration-field replicates the automation trigger
  editor's hh:mm:ss pattern with a milliseconds column; for_seconds is stored
  as fractional seconds (schema coerces float; the manager's debounce was
  already float-based), so 250 ms holds round-trip.
- 02283aed `chore: bump version to 2.0.13-beta.6`.
