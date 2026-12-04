"""Ancillary heat source capture: kinds, units, duty smoothing, persistence."""

from types import SimpleNamespace

import pytest

from custom_components.thermalaccountant.const import ANCILLARY_UNAVAILABLE_GRACE
from custom_components.thermalaccountant.managers.ancillary_heat_tracker import AncillaryHeatTracker


def _state(eid, state, unit=None, device_class=None):
    attrs = {}
    if unit is not None:
        attrs["unit_of_measurement"] = unit
    if device_class is not None:
        attrs["device_class"] = device_class
    return SimpleNamespace(entity_id=eid, state=str(state), attributes=attrs)


def _room(sources):
    return {"ancillary_sources": sources}


def test_power_kind_reads_fraction_of_nominal():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "sensor.oven", "kind": "power", "nominal_w": 3000}])
    mix, duties = t.read_signals("k", room, lambda e: _state(e, 2100, "W"), now=1000.0)
    assert duties == [pytest.approx(0.7)]
    assert mix == pytest.approx(0.7)


def test_power_kind_normalizes_kw_units_and_clamps():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "sensor.h", "kind": "power", "nominal_w": 2000}])
    _, duties = t.read_signals("b", room, lambda e: _state(e, 3.0, "kW"), now=1000.0)
    assert duties == [pytest.approx(1.0)]  # 3000 W over 2000 nominal clamps to full


def test_binary_kind_active_states():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "binary_sensor.wh", "kind": "binary", "nominal_w": 1200}])
    for active in ("on", "heating", "active", "running", "boosting", "drying"):
        st = AncillaryHeatTracker()
        _, duties = st.read_signals("u", room, lambda e, s=active: _state(e, s), now=1000.0)
        assert duties == [1.0], active
    _, duties = t.read_signals("u", room, lambda e: _state(e, "off"), now=1000.0)
    assert duties == [0.0]


def test_energy_kind_windows_over_ten_minutes():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "sensor.dryer", "kind": "energy", "nominal_w": 2400}])
    # First read: no baseline, duty 0 (nothing known yet)
    _, duties = t.read_signals("la", room, lambda e: _state(e, 1000.0, "kWh"), now=0.0)
    assert duties == [0.0]
    # +200 Wh over 600 s = 1200 W mean → target 0.5, EMA from primed 0 moves partway
    _, duties = t.read_signals("la", room, lambda e: _state(e, 1000.2, "kWh"), now=600.0)
    assert 0.2 < duties[0] < 0.6
    # Steady consumption: duty converges to the sustained fraction
    prev = duties[0]
    value = 1000.2
    for i in range(1, 40):
        value += 0.2
        _, duties = t.read_signals("la", room, lambda e, v=value: _state(e, v, "kWh"), now=600.0 * (i + 1))
    assert duties[0] == pytest.approx(0.5, abs=0.05)
    assert duties[0] > prev


def test_energy_counter_reset_rebaselines():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "sensor.m", "kind": "energy", "nominal_w": 1000}])
    t.read_signals("r", room, lambda e: _state(e, 50.0, "kWh"), now=0.0)
    _, duties = t.read_signals("r", room, lambda e: _state(e, 10.0, "kWh"), now=300.0)
    assert duties[0] == pytest.approx(t._state["r"]["sensor.m"].duty)  # unchanged, no phantom spike


def test_unavailable_keeps_last_duty_then_decays():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "binary_sensor.x", "kind": "binary", "nominal_w": 1000}])
    t.read_signals("r", room, lambda e: _state(e, "on"), now=0.0)
    before = t._state["r"]["binary_sensor.x"].duty
    for i in range(1, ANCILLARY_UNAVAILABLE_GRACE + 1):  # within the grace window: duty holds
        _, duties = t.read_signals("r", room, lambda e: _state(e, "unavailable"), now=30.0 * i)
    assert duties[0] == pytest.approx(before)
    for i in range(ANCILLARY_UNAVAILABLE_GRACE + 1, 80):  # past grace: decays toward zero
        _, duties = t.read_signals("r", room, lambda e: _state(e, "unavailable"), now=30.0 * i)
    assert duties[0] < 0.1


def test_stat_cycling_smears_into_duty():
    """An on/off source alternating each cycle reads ~0.5, not 0 or 1."""
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "binary_sensor.s", "kind": "binary", "nominal_w": 1000}])
    for i in range(200):
        state = "on" if i % 2 else "off"
        _, duties = t.read_signals("r", room, lambda e, s=state: _state(e, s), now=30.0 * i)
    assert 0.35 < duties[0] < 0.65


def test_auto_detect_kinds():
    cases = [
        ("binary_sensor.door", "on", None, None, 1.0),
        ("switch.plug", "off", None, None, 0.0),
        ("sensor.p", "1500", "W", "power", 0.75),
        ("sensor.e", "1.0", "kWh", "energy", 0.0),  # first energy read: no baseline
        ("water_heater.b", "heating", None, None, 1.0),
        ("sensor.n", "500", None, None, 0.25),  # numeric without unit reads as watts
    ]
    for eid, state, unit, dc, expected in cases:
        st = AncillaryHeatTracker()
        room = _room([{"entity_id": eid, "kind": "", "nominal_w": 2000}])
        _, duties = st.read_signals(
            "a", room, lambda e, args=(state, unit, dc): _state(e, args[0], args[1], args[2]), now=1000.0
        )
        assert duties == [pytest.approx(expected)], eid


def test_mix_weights_by_nominal_watts():
    t = AncillaryHeatTracker()
    room = _room(
        [
            {"entity_id": "sensor.a", "kind": "power", "nominal_w": 3000},
            {"entity_id": "sensor.b", "kind": "power", "nominal_w": 1000},
        ]
    )

    def get(eid):
        return _state(eid, {"sensor.a": 3000, "sensor.b": 0}[eid], "W")

    mix, duties = t.read_signals("k", room, get, now=1000.0)
    assert duties == [1.0, 0.0]
    assert mix == pytest.approx(3000.0 / 4000.0)


def test_empty_room_and_missing_entities():
    t = AncillaryHeatTracker()
    assert t.read_signals("r", {}, lambda e: None) == (0.0, [])
    room = _room([{"entity_id": "sensor.gone", "kind": "power", "nominal_w": 1000}])
    mix, duties = t.read_signals("r", room, lambda e: None, now=1000.0)
    assert mix == 0.0 and duties == [0.0]


def test_source_list_skips_malformed_entries():
    room = _room(
        [
            {"entity_id": "", "kind": "power"},
            {"entity_id": "sensor.ok"},
            "not-a-dict",
            {"entity_id": "sensor.bad_w", "nominal_w": "nope"},
        ]
    )
    sources = AncillaryHeatTracker.source_list(room)
    assert [eid for eid, _, _ in sources] == ["sensor.ok", "sensor.bad_w"]
    assert sources[1][1] > 0  # falls back to the default nominal


def test_persistence_roundtrip():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "sensor.p", "kind": "power", "nominal_w": 2000}])
    t.read_signals("r", room, lambda e: _state(e, 1000, "W"), now=1000.0)
    state = t.to_dict()
    t2 = AncillaryHeatTracker()
    t2.load_state(state)
    assert t2._state["r"]["sensor.p"].duty == pytest.approx(0.5)
    t2.read_signals("r", room, lambda e: _state(e, 1000, "W"), now=1030.0)
    assert t2._state["r"]["sensor.p"].duty == pytest.approx(0.5, abs=1e-6)


def test_remove_room():
    t = AncillaryHeatTracker()
    room = _room([{"entity_id": "sensor.p", "kind": "binary", "nominal_w": 2000}])
    t.read_signals("r", room, lambda e: _state(e, "on"), now=1000.0)
    t.remove_room("r")
    assert "r" not in t._state
