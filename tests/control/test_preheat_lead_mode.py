"""Pre-heat lead mode: in auto the Priority slider stops weighting comfort vs
efficiency and acts as a hard lead cap only (preheat_max_blocks unchanged)."""

from __future__ import annotations

import pytest

from custom_components.thermalaccountant.const import PREHEAT_LEAD_MODE_AUTO, PREHEAT_LEAD_MODE_MANUAL
from custom_components.thermalaccountant.control.mpc_controller import PLAN_DT_MINUTES, MPCController
from custom_components.thermalaccountant.control.mpc_optimizer import preheat_lead_cap_hours, preheat_max_blocks
from custom_components.thermalaccountant.control.thermal_model import RoomModelManager

from .conftest import build_hass, make_room


def _ctrl(cw: float | None = None, mode: str | None = None) -> MPCController:
    settings: dict = {}
    if cw is not None:
        settings["comfort_weight"] = cw
    if mode is not None:
        settings["preheat_lead_mode"] = mode
    return MPCController(
        build_hass(),
        make_room(),
        model_manager=RoomModelManager(),
        outdoor_temp=5.0,
        settings=settings,
        has_external_sensor=True,
    )


def test_cap_hours_ignores_manual_mode() -> None:
    assert preheat_lead_cap_hours(35.0, PREHEAT_LEAD_MODE_MANUAL) is None
    assert preheat_lead_cap_hours(0.0, "manual") is None
    assert preheat_lead_cap_hours(35.0, "unknown") is None


def test_cap_hours_uncapped_at_or_above_default() -> None:
    assert preheat_lead_cap_hours(70.0, PREHEAT_LEAD_MODE_AUTO) is None
    assert preheat_lead_cap_hours(100.0, PREHEAT_LEAD_MODE_AUTO) is None


def test_cap_hours_scale_with_the_slider() -> None:
    assert preheat_lead_cap_hours(35.0, PREHEAT_LEAD_MODE_AUTO) == 6.0
    assert preheat_lead_cap_hours(0.0, PREHEAT_LEAD_MODE_AUTO) == 0.0
    assert preheat_lead_cap_hours(-5.0, PREHEAT_LEAD_MODE_AUTO) == 0.0


def test_auto_freezes_the_comfort_efficiency_weighting() -> None:
    ctrl = _ctrl(0.0, PREHEAT_LEAD_MODE_AUTO)
    # The full-efficiency slider no longer leans on the costs: default pin.
    assert ctrl._w_comfort == 7.0
    assert ctrl._w_energy == 3.0
    assert ctrl._approach_rate == 1.0
    assert ctrl._ac_boost_delta == 50.0


def test_manual_keeps_today_weighting() -> None:
    ctrl = _ctrl(0.0)
    assert ctrl._w_comfort == 1.0
    assert ctrl._w_energy == 10.0
    assert ctrl._approach_rate == pytest.approx(0.2)
    assert ctrl._ac_boost_delta == pytest.approx(3.0)


def test_auto_slider_still_caps_the_schedule_lead() -> None:
    # The raw slider keeps capping lead even when it stopped weighting costs.
    assert _ctrl(35.0, PREHEAT_LEAD_MODE_AUTO)._preheat_max_blocks == preheat_max_blocks(35.0, PLAN_DT_MINUTES)
    assert _ctrl(0.0, PREHEAT_LEAD_MODE_AUTO)._preheat_max_blocks == 0
    assert _ctrl(70.0, PREHEAT_LEAD_MODE_AUTO)._preheat_max_blocks is None


def test_default_settings_mean_manual() -> None:
    # A settings dict without the key must behave exactly like today.
    assert _ctrl(35.0)._w_comfort == pytest.approx(3.5)
    assert _ctrl(35.0)._approach_rate == pytest.approx(0.6)
