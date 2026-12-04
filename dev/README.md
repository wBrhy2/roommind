# dev/

Tools that are not part of the shipped integration.

## replay_model.py - rebuild a thermal model from the history archive

ThermalAccountant's analytics CSVs (`.storage/thermalaccountant_history/`) contain exactly the inputs
the EKF consumed each learned cycle, so a model can be rebuilt - whole or minus
specific bad days - without touching a running Home Assistant.

```bash
# copy the room's archive off the HA box
scp ha:/config/.storage/thermalaccountant_history/dining_room_*.csv ./tmp/archive/

# report: current-state parameters, counters, gates, suspect days
python3 dev/replay_model.py --area dining_room --archive-dir ./tmp/archive

# drop poisoned days (dates local to the CSV timestamps)
python3 dev/replay_model.py --area dining_room --archive-dir ./tmp/archive \
    --drop-days 2026-12-01,2026-12-02

# or rebuild them from the *true* sensor: export that entity's history as CSV
# from the HA history UI, then
python3 dev/replay_model.py --area dining_room --archive-dir ./tmp/archive \
    --temp-override 2026-12-01:true-export.csv

# diff against the live model (dump its node first):
#   jq '.data.thermal_data.dining_room' .storage/thermalaccountant > live.json
python3 dev/replay_model.py --area dining_room --archive-dir ./tmp/archive \
    --current-json live.json

# emit the replacement node; apply manually: stop HA -> edit .storage/thermalaccountant
# data["thermal_data"][<area>] -> start HA. The script never writes to a live HA.
python3 dev/replay_model.py --area dining_room --archive-dir ./tmp/archive --emit-json
```

Fidelity notes live in the script's module docstring (skipped cycles reproduced,
long gaps resync, `model_rebound` absent in pre-column archives, residual-scale
learners not replayed). Stdlib only - it stubs the two `homeassistant` imports.

Tests: `tests/test_replay_model.py`.
