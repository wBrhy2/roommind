"""Frozen-source suspension: a view that does not move under drive is out.

No timestamp catches a retained MQTT replay - it is stamped fresh. The physics
closes the hole: minutes of continuous heating/cooling, no drift at all, and
the room measurably off target means the number is a story. The manager judges
it, the resolver acts on it, and the house is told once.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.thermalaccountant.const import TargetTemps
from custom_components.thermalaccountant.managers.frozen_source_manager import FrozenSourceManager

from .conftest import _create_coordinator, _make_store_mock, make_mock_states_get  # noqa: F401

PRIMARY = "sensor.room_primary_temp"
BACKUP = "sensor.room_backup_temp"
AREA = "multi_room"
T0 = 1_000_000.0


def _state(value: str):
    s = MagicMock()
    s.state = value
    s.attributes = {"friendly_name": value}
    s.last_reported = None
    s.last_updated = None
    return s


def _room(settings_over=None):
    return {
        "area_id": AREA,
        "thermostats": [],
        "acs": [],
        "devices": [],
        "temperature_sensor": PRIMARY,
        "backup_temperature_sensors": [BACKUP],
        "humidity_sensor": "",
        "climate_mode": "auto",
        "schedules": [],
        "comfort_temp": 21.0,
        "eco_temp": 17.0,
    }


def _setup(hass, mock_config_entry, values=None, room_over=None):
    room = _room()
    if room_over:
        room.update(room_over)
    store = _make_store_mock({AREA: room})
    hass.data = {"thermalaccountant": {"store": store}}
    base = make_mock_states_get(temp="20.0", humidity="50.0")
    values = values or {}

    def _get(eid):
        if eid in values:
            return _state(values[eid])
        return base(eid)

    hass.states.get = MagicMock(side_effect=_get)
    hass.services.async_call = AsyncMock()
    coordinator = _create_coordinator(hass, mock_config_entry)
    return coordinator, room, values


class TestManager:
    def test_no_suspend_at_target_equilibrium(self):
        m = FrozenSourceManager()
        # 45 minutes of maintenance heating, the frozen value equals the target
        events = m.update(AREA, PRIMARY, 21.0, "heating", 21.0, True, 30, T0)
        assert events == []
        events = m.update(AREA, PRIMARY, 21.0, "heating", 21.0, True, 30, T0 + 45 * 60)
        assert events == []
        assert not m.is_suspended(PRIMARY)

    def test_suspend_after_minutes_of_drive_without_drift(self):
        m = FrozenSourceManager()
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0)
        events = m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0 + 31 * 60)
        assert len(events) == 1
        kind, eid, reason = events[0]
        assert (kind, eid) == ("suspend", PRIMARY)
        assert "no change" in reason and "heating" in reason
        assert m.is_suspended(PRIMARY)

    def test_drift_resets_the_window(self):
        m = FrozenSourceManager()
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0)
        # A 0.15 K wiggle: the instrument shows life, the timer restarts
        m.update(AREA, PRIMARY, 18.85, "heating", 21.0, True, 30, T0 + 10 * 60)
        events = m.update(AREA, PRIMARY, 18.85, "heating", 21.0, True, 30, T0 + 35 * 60)
        assert events == []  # only 25 min since the movement, not 30
        assert not m.is_suspended(PRIMARY)

    def test_idle_breaks_the_drive_window(self):
        m = FrozenSourceManager()
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0)
        m.update(AREA, PRIMARY, 18.7, None, None, True, 30, T0 + 10 * 60)  # idle gap
        events = m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0 + 40 * 60)
        assert events == []
        assert not m.is_suspended(PRIMARY)

    def test_source_switch_reseeds(self):
        m = FrozenSourceManager()
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0)
        m.update(AREA, BACKUP, 18.7, "heating", 21.0, True, 30, T0 + 20 * 60)
        events = m.update(AREA, BACKUP, 18.7, "heating", 21.0, True, 30, T0 + 50 * 60)
        assert [e[1] for e in events] == [BACKUP]  # window belongs to BACKUP now
        assert not m.is_suspended(PRIMARY)

    def test_resume_on_movement(self):
        m = FrozenSourceManager()
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0)
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0 + 31 * 60)
        assert m.is_suspended(PRIMARY)
        assert m.resume_check({PRIMARY: 18.72}) == []  # noise, not life
        events = m.resume_check({PRIMARY: 19.0})
        assert events == [("resume", PRIMARY)]
        assert not m.is_suspended(PRIMARY)

    def test_disabled_never_suspends_and_clearing_is_possible(self):
        m = FrozenSourceManager()
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, False, 30, T0)
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, False, 30, T0 + 60 * 60)
        assert not m.is_suspended(PRIMARY)
        # The suspend path from another test, then clear() (feature switched off)
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0)
        m.update(AREA, PRIMARY, 18.7, "heating", 21.0, True, 30, T0 + 31 * 60)
        assert m.is_suspended(PRIMARY)
        m.clear(PRIMARY)
        assert not m.is_suspended(PRIMARY)


class TestCoordinatorIntegration:
    @pytest.mark.asyncio
    async def test_suspended_primary_falls_to_backup_and_flags_details(self, hass, mock_config_entry):
        coordinator, room, values = _setup(hass, mock_config_entry, {PRIMARY: "18.7", BACKUP: "19.0"})
        settings = {"sensor_frozen_check_enabled": True}
        coordinator._frozen._suspended[PRIMARY] = {
            "value": 18.7,
            "since": 0.0,
            "area_id": AREA,
            "reason": "30 minutes of heating with no change at 18.7 °C, 2.3 K off target",
        }
        # The resolver must skip the suspended primary
        current, raw, _hum, _ext = coordinator._read_room_sensors(room, AREA, settings)
        assert current == pytest.approx(19.0)
        details = coordinator._temp_sources_state[AREA]["temp_source_details"]
        by_entity = {d["entity"]: d for d in details}
        assert by_entity[PRIMARY]["suspended"] is True
        assert by_entity[PRIMARY]["active"] is False
        assert by_entity[BACKUP]["suspended"] is False
        assert by_entity[BACKUP]["active"] is True

    @pytest.mark.asyncio
    async def test_stalled_truth_notifies_once_and_returns_on_movement(self, hass, mock_config_entry):
        coordinator, room, values = _setup(hass, mock_config_entry, {PRIMARY: "18.7", BACKUP: "19.0"})
        settings = {"sensor_frozen_check_enabled": True}
        hass.async_create_task = MagicMock(side_effect=lambda coro: coro.close())
        room_state = {"temp_source_entity": PRIMARY, "current_temp": 18.7}
        targets = TargetTemps(heat=21.0, cool=None)
        with patch(
            "custom_components.thermalaccountant.coordinator.async_send_sensor_stall_notification"
        ) as send, patch("custom_components.thermalaccountant.coordinator.dismiss_sensor_stall_notification") as dismiss:
            await coordinator._async_update_data()  # one-time store load
            # 45 minutes of heating, the number never moves
            coordinator._update_frozen_watch(AREA, room, settings, room_state, "heating", targets, now=1.0)
            coordinator._update_frozen_watch(AREA, room, settings, room_state, "heating", targets, now=46 * 60)
            assert coordinator._frozen.is_suspended(PRIMARY)
            assert send.called
            assert room_state["sensor_suspended"][PRIMARY].startswith("30 minutes")

            # Still suspended: no second notification for the same stall
            send.reset_mock()
            coordinator._update_frozen_watch(AREA, room, settings, room_state, "heating", targets, now=60 * 60)
            assert not send.called

            # The sensor wakes up: suspension lifts, the notice is dismissed
            values[PRIMARY] = "19.4"
            coordinator._update_frozen_watch(AREA, room, settings, room_state, "heating", targets, now=61 * 60)
            assert not coordinator._frozen.is_suspended(PRIMARY)
            assert dismiss.called

    @pytest.mark.asyncio
    async def test_room_override_and_global_off_means_no_watch(self, hass, mock_config_entry):
        coordinator, room, _values = _setup(hass, mock_config_entry, {PRIMARY: "18.7"})
        room["sensor_frozen_check"] = False  # room opted out
        settings = {"sensor_frozen_check_enabled": True}
        hass.async_create_task = MagicMock(side_effect=lambda coro: coro.close())
        room_state = {"temp_source_entity": PRIMARY, "current_temp": 18.7}
        coordinator._update_frozen_watch(AREA, room, settings, room_state, "heating", TargetTemps(21.0, None), now=1.0)
        coordinator._update_frozen_watch(AREA, room, settings, room_state, "heating", TargetTemps(21.0, None), now=46 * 60)
        assert not coordinator._frozen.is_suspended(PRIMARY)
        assert room_state["sensor_suspended"] == {}
