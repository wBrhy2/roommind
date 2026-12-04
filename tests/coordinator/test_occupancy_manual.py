"""Occupancy "manual while occupied": a used room gets no comfort commands (#590)."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import State
from homeassistant.util import dt as dt_util

from .conftest import SAMPLE_ROOM, _create_coordinator, _make_store_mock, make_mock_states_get

AREA = "living_room_abc12345"
MOTION = "binary_sensor.living_room_motion"
TRV = "climate.living_room"
MANUAL_ROOM = {
    **SAMPLE_ROOM,
    "occupancy_sensors": [MOTION],
    "occupancy_manual_enabled": True,
    "occupancy_manual_resume_delay": 5,
}


async def _run(hass, mock_config_entry, room, motion_state="on", changed_ago_s=0.0, settings=None, **states):
    store = _make_store_mock({AREA: room}, settings)
    hass.data = {"thermalaccountant": {"store": store}}
    base = make_mock_states_get(**states)
    motion = State(MOTION, motion_state, last_changed=dt_util.utcnow() - timedelta(seconds=changed_ago_s))
    hass.states.get = lambda eid: motion if eid == MOTION else base(eid)
    hass.services.async_call = AsyncMock()
    coordinator = _create_coordinator(hass, mock_config_entry)
    data = await coordinator._async_update_data()
    return coordinator, data["rooms"][AREA], hass


def _climate_calls(hass):
    return [c for c in hass.services.async_call.call_args_list if c[0][0] == "climate"]


@pytest.mark.asyncio
async def test_used_room_sends_no_climate_commands(hass, mock_config_entry):
    """The remote rules: schedule, price and window gates all wait for the room."""
    _, room, h = await _run(hass, mock_config_entry, MANUAL_ROOM)
    assert room["manual_hold"] is True
    assert room["mode"] == "idle"
    assert _climate_calls(h) == []


@pytest.mark.asyncio
async def test_hold_lingers_for_the_resume_delay(hass, mock_config_entry):
    """Just emptied (a charger grab): the manual setting is not fought yet."""
    _, room, h = await _run(hass, mock_config_entry, MANUAL_ROOM, motion_state="off", changed_ago_s=4 * 60)
    assert room["manual_hold"] is True
    assert _climate_calls(h) == []


@pytest.mark.asyncio
async def test_room_returns_after_the_resume_delay(hass, mock_config_entry):
    """Empty long enough: the schedule takes over and the remote setting loses."""
    _, room, h = await _run(hass, mock_config_entry, MANUAL_ROOM, motion_state="off", changed_ago_s=6 * 60)
    assert room["manual_hold"] is False
    assert room["target_temp"] == 21.0
    assert _climate_calls(h), "the returned room is commanded again"


@pytest.mark.asyncio
async def test_mode_is_opt_in(hass, mock_config_entry):
    """Rooms without the mode keep commanding on occupancy edges, as before."""
    room_cfg = {k: v for k, v in MANUAL_ROOM.items() if k != "occupancy_manual_enabled"}
    _, room, h = await _run(hass, mock_config_entry, room_cfg)
    assert room["manual_hold"] is False
    assert room["target_temp"] == 21.0
    assert _climate_calls(h)


@pytest.mark.asyncio
async def test_dead_sensor_hands_the_room_to_the_human(hass, mock_config_entry):
    """Unavailable counts as occupied: with this mode on, manual wins on doubt."""
    _, room, h = await _run(hass, mock_config_entry, MANUAL_ROOM, motion_state="unavailable")
    assert room["manual_hold"] is True
    assert _climate_calls(h) == []


@pytest.mark.asyncio
async def test_mold_prevention_takes_the_room_back(hass, mock_config_entry):
    """The one exception: a real mold risk commands even a held room."""
    coordinator, room, _ = await _run(hass, mock_config_entry, MANUAL_ROOM)
    assert room["manual_hold"] is True

    # Second coordinator: same held room, but the mold evaluation reports active prevention.
    store = _make_store_mock({AREA: MANUAL_ROOM})
    hass.data = {"thermalaccountant": {"store": store}}
    base = make_mock_states_get(temp="18.0", humidity="80.0")
    motion = State(MOTION, "on", last_changed=dt_util.utcnow())
    hass.states.get = lambda eid: motion if eid == MOTION else base(eid)
    hass.services.async_call = AsyncMock()
    coordinator = _create_coordinator(hass, mock_config_entry)
    with patch.object(
        coordinator,
        "_evaluate_mold_risk",
        AsyncMock(return_value=("risk", 85.0, 12.0, True, 1.5)),
    ):
        data = await coordinator._async_update_data()
    held = data["rooms"][AREA]
    assert held["mold_prevention_active"] is True
    # The hold gives way: the room is commanded again.
    assert held["manual_hold"] is False
    assert _climate_calls(hass)


@pytest.mark.asyncio
async def test_eco_and_manual_do_not_stack_on_a_full_room(hass, mock_config_entry):
    """Both modes on the same sensors: held while used, eco once truly empty."""
    room = {**MANUAL_ROOM, "occupancy_eco_enabled": True, "occupancy_eco_delay": 5}
    _, held, h = await _run(hass, mock_config_entry, room)
    assert held["manual_hold"] is True
    assert held["mode"] == "idle"
    assert _climate_calls(h) == []
    _, resumed, _ = await _run(hass, mock_config_entry, room, motion_state="off", changed_ago_s=6 * 60)
    assert resumed["occupancy_vacant"] is True
    assert resumed["target_temp"] == 17.0  # eco, not comfort - both timers ran out
