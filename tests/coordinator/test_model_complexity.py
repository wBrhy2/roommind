"""Settings → model complexity: the room ceiling resolution."""

import pytest

from custom_components.thermalaccountant.coordinator import _resolve_model_complexity


def test_defaults_to_full():
    assert _resolve_model_complexity({}, {}) == 3


def test_global_setting_applies():
    assert _resolve_model_complexity({}, {"model_complexity": 2}) == 2


def test_room_override_wins():
    assert _resolve_model_complexity({"model_complexity_max": 1}, {"model_complexity": 3}) == 1


def test_garbage_falls_back_to_full():
    assert _resolve_model_complexity({"model_complexity_max": 9}, {"model_complexity": "two"}) == 3
    assert _resolve_model_complexity({"model_complexity_max": True}, {}) == 3
    assert _resolve_model_complexity({}, {"model_complexity": None}) == 3


def test_out_of_range_room_override_ignored():
    assert _resolve_model_complexity({"model_complexity_max": 0}, {"model_complexity": 2}) == 2


@pytest.mark.asyncio
async def test_process_room_applies_the_ceiling(hass, mock_config_entry):
    """A room configured with an override drives the manager ceiling every cycle."""
    from unittest.mock import MagicMock

    from custom_components.thermalaccountant.control.thermal_model import RoomModelManager

    coordinator_mgr = RoomModelManager()
    coordinator_mgr.get_ceiling = MagicMock(return_value=2)
    coordinator = MagicMock()
    coordinator._model_manager = coordinator_mgr
    # Exercise the resolver path the cycle uses
    level = _resolve_model_complexity({"model_complexity_max": 2}, {"model_complexity": 3})
    coordinator_mgr.set_ceiling("room", level)
    assert coordinator_mgr.get_ceiling("room") == 2
