"""A declared ancillary heat source reaches the model inputs and the live state."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.roommind.const import HISTORY_WRITE_CYCLES

from .conftest import _create_coordinator, _make_store_mock, make_mock_states_get
from .test_ghost_heating_guard import _room_for_guard


def _inner_states():
    return make_mock_states_get(
        temp="19.5",
        humidity="55.0",
        schedule_state="on",
        outdoor_temp="5.0",
        extra={
            "climate.living_room": (
                "heat",
                {"hvac_action": "idle", "current_temperature": 19.5, "temperature": 21.0},
            ),
        },
    )


async def _run_with_oven(hass, entry):
    room = _room_for_guard()
    room["aux_sources"] = [
        {"entity_id": "sensor.oven_power", "kind": "power", "nominal_w": 3000, "label": "Oven"},
    ]
    store = _make_store_mock({room["area_id"]: room})
    hass.data = {"roommind": {"store": store}}
    inner = _inner_states()

    def states(entity_id: str):
        if entity_id == "sensor.oven_power":
            return SimpleNamespace(
                entity_id=entity_id, state="1500", attributes={"unit_of_measurement": "W"}
            )
        return inner(entity_id)

    hass.states.get = MagicMock(side_effect=states)
    hass.services.async_call = AsyncMock()
    coordinator = _create_coordinator(hass, entry)
    history = MagicMock()
    coordinator._history_store = history
    coordinator._history_write_count = HISTORY_WRITE_CYCLES - 1
    await coordinator._async_update_data()
    records = [c for c in hass.async_add_executor_job.call_args_list if c[0] and c[0][0] is history.record]
    return coordinator, room["area_id"], records


@pytest.mark.asyncio
async def test_running_oven_sets_live_and_model_duty(hass, mock_config_entry):
    coordinator, area_id, records = await _run_with_oven(hass, mock_config_entry)
    # 1500 W on a 3000 W nominal source: half duty
    assert coordinator.rooms[area_id]["q_aux"] == pytest.approx(0.5)
    assert coordinator._model_inputs[area_id]["model_aux"] == pytest.approx(0.5)
    # and it lands in the history row
    row = records[0][0][2]
    assert row["model_aux"] == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_the_model_carries_the_seed_prior_from_declared_watts(hass, mock_config_entry):
    coordinator, area_id, _records = await _run_with_oven(hass, mock_config_entry)
    est = coordinator._model_manager.get_estimator(area_id)
    # The aggregate channel was seeded to 3000 W before any observation (3.0 °C/h ↔ 800 W)
    assert est._x[7] > 0.0
