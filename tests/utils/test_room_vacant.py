"""Tests for the occupancy helpers: eco-on-empty (is_room_vacant, #180) and the manual hold (#590)."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from homeassistant.core import State
from homeassistant.util import dt as dt_util

from custom_components.thermalaccountant.utils.presence_utils import is_room_vacant, room_manually_held

ROOM = {
    "occupancy_sensors": ["binary_sensor.motion", "binary_sensor.desk"],
    "occupancy_eco_enabled": True,
    "occupancy_eco_delay": 15,
}


def _hass(states: dict[str, tuple[str, float] | None]):
    """entity_id -> (state, minutes since last change), None for a missing entity."""
    now = dt_util.utcnow()
    objs = {
        eid: State(eid, val[0], last_changed=now - timedelta(minutes=val[1]))
        for eid, val in states.items()
        if val is not None
    }
    hass = MagicMock()
    hass.states.get = objs.get
    return hass, now.timestamp()


def test_vacant_once_every_sensor_is_off_for_the_delay():
    hass, now = _hass({"binary_sensor.motion": ("off", 20), "binary_sensor.desk": ("off", 15)})
    assert is_room_vacant(hass, ROOM, now) is True


def test_latest_change_restarts_the_delay():
    """A motion pulse between two polls still shows up as a fresh last_changed."""
    hass, now = _hass({"binary_sensor.motion": ("off", 2), "binary_sensor.desk": ("off", 60)})
    assert is_room_vacant(hass, ROOM, now) is False


def test_any_sensor_on_means_occupied():
    hass, now = _hass({"binary_sensor.motion": ("off", 60), "binary_sensor.desk": ("on", 60)})
    assert is_room_vacant(hass, ROOM, now) is False


def test_unreadable_or_missing_sensor_counts_as_occupied():
    for state in ("unavailable", "unknown"):
        hass, now = _hass({"binary_sensor.motion": ("off", 60), "binary_sensor.desk": (state, 60)})
        assert is_room_vacant(hass, ROOM, now) is False
    hass, now = _hass({"binary_sensor.motion": ("off", 60), "binary_sensor.desk": None})
    assert is_room_vacant(hass, ROOM, now) is False


def test_disabled_or_without_sensors_is_never_vacant():
    hass, now = _hass({"binary_sensor.motion": ("off", 60), "binary_sensor.desk": ("off", 60)})
    assert is_room_vacant(hass, {**ROOM, "occupancy_eco_enabled": False}, now) is False
    assert is_room_vacant(hass, {**ROOM, "occupancy_sensors": []}, now) is False
    assert is_room_vacant(hass, {"occupancy_sensors": ROOM["occupancy_sensors"]}, now) is False


def test_missing_delay_uses_the_default():
    room = {"occupancy_sensors": ["binary_sensor.motion"], "occupancy_eco_enabled": True}
    hass, now = _hass({"binary_sensor.motion": ("off", 14)})
    assert is_room_vacant(hass, room, now) is False
    hass, now = _hass({"binary_sensor.motion": ("off", 16)})
    assert is_room_vacant(hass, room, now) is True


ROOM_MANUAL = {
    "occupancy_sensors": ["binary_sensor.motion", "binary_sensor.desk"],
    "occupancy_manual_enabled": True,
    "occupancy_manual_resume_delay": 10,
}


def test_held_while_any_sensor_reports_motion():
    hass, now = _hass({"binary_sensor.motion": ("on", 20), "binary_sensor.desk": ("off", 60)})
    assert room_manually_held(hass, ROOM_MANUAL, now) is True


def test_held_until_the_resume_delay_runs_out():
    """The newest off-report governs: one recent motion edge keeps the hold."""
    hass, now = _hass({"binary_sensor.motion": ("off", 9), "binary_sensor.desk": ("off", 60)})
    assert room_manually_held(hass, ROOM_MANUAL, now) is True


def test_released_once_the_room_has_stayed_empty():
    hass, now = _hass({"binary_sensor.motion": ("off", 11), "binary_sensor.desk": ("off", 60)})
    assert room_manually_held(hass, ROOM_MANUAL, now) is False


def test_unreadable_or_missing_sensor_keeps_the_hold():
    """With manual on, a sensor that stopped reporting hands the room to the human."""
    for state in ("unavailable", "unknown"):
        hass, now = _hass({"binary_sensor.motion": ("off", 60), "binary_sensor.desk": (state, 60)})
        assert room_manually_held(hass, ROOM_MANUAL, now) is True
    hass, now = _hass({"binary_sensor.motion": ("off", 60), "binary_sensor.desk": None})
    assert room_manually_held(hass, ROOM_MANUAL, now) is True


def test_disabled_or_without_sensors_is_never_held():
    hass, now = _hass({"binary_sensor.motion": ("on", 1), "binary_sensor.desk": ("on", 1)})
    assert room_manually_held(hass, {**ROOM_MANUAL, "occupancy_manual_enabled": False}, now) is False
    assert room_manually_held(hass, {**ROOM_MANUAL, "occupancy_sensors": []}, now) is False
    assert room_manually_held(hass, {"occupancy_sensors": ROOM_MANUAL["occupancy_sensors"]}, now) is False


def test_missing_resume_delay_uses_the_default():
    room = {"occupancy_sensors": ["binary_sensor.motion"], "occupancy_manual_enabled": True}
    hass, now = _hass({"binary_sensor.motion": ("off", 14)})
    assert room_manually_held(hass, room, now) is True
    hass, now = _hass({"binary_sensor.motion": ("off", 16)})
    assert room_manually_held(hass, room, now) is False
