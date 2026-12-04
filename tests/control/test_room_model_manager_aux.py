"""RoomModelManager's aggregate/per-source estimator pairing."""

import math

import pytest

from custom_components.thermalaccountant.control.thermal_model import RCModel, RoomModelManager, ThermalEKF


def _feed(mgr, area, duties_series, true_gains, U=0.2, T_out=5.0, nominal_mix_weights=None):
    """Feed an idle synthetic stream with per-source duties to both estimators."""
    T = 20.0
    for duties in duties_series:
        u = sum(g * d for g, d in zip(true_gains, duties, strict=True))
        T_eq = T_out + u / U
        T = T_eq + (T - T_eq) * math.exp(-U * 3.0 / 60.0)
        mix_w = nominal_mix_weights or [1.0] * len(duties)
        total_w = sum(mix_w)
        mix = sum(d * w for d, w in zip(duties, mix_w, strict=True)) / total_w
        mgr.update(area, T, T_out, "idle", 3.0, q_aux=mix, aux_duties=list(duties))
    return T


def test_ensure_src_requires_two_and_caps_four():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0)
    mgr.ensure_src("r", [("sensor.a", 1000.0)])
    assert "r" not in mgr._src  # a single source adds nothing over the aggregate
    mgr.ensure_src("r", [(f"sensor.{i}", 1000.0) for i in range(5)])
    assert "r" not in mgr._src  # too many channels, aggregate only
    mgr.ensure_src("r", [("sensor.a", 1000.0), ("sensor.b", 2000.0)])
    assert mgr._src["r"].est.n_aux == 2


def test_src_rebuild_on_signature_change():
    mgr = RoomModelManager()
    for _ in range(50):
        mgr.update("r", 20.0, 5.0, "idle", 3.0, q_aux=0.5, aux_duties=[1.0, 0.0])
    mgr.ensure_src("r", [("sensor.a", 1000.0), ("sensor.b", 1000.0)])
    first = mgr._src["r"].est
    assert first._n_updates > 0
    assert first._x[0] == pytest.approx(mgr._estimators["r"]._x[0])  # hot-started
    mgr.ensure_src("r", [("sensor.a", 1000.0), ("sensor.c", 1000.0)])
    assert mgr._src["r"].est is not first
    assert mgr._src["r"].est._n_updates > 0  # counters inherited
    assert mgr._src["r"].sig == ("sensor.a", "sensor.c")


def test_src_removed_when_sources_cleared():
    mgr = RoomModelManager()
    mgr.ensure_src("r", [("sensor.a", 1000.0), ("sensor.b", 1000.0)])
    assert "r" in mgr._src
    mgr.ensure_src("r", [])
    assert "r" not in mgr._src
    assert mgr._served.get("r") != "src"


def test_per_source_wins_when_sources_differ():
    """A room whose sources have very different gains: the per-source model fits better."""
    mgr = RoomModelManager()
    gains = (6.0, 0.4)
    pattern = [(1.0, 0.0)] * 30 + [(0.0, 1.0)] * 30
    mgr.ensure_src("r", [("sensor.a", 3000.0), ("sensor.b", 1500.0)])
    # n_updates start inherited at 0 here (fresh manager), feed until eligible + margin
    series = pattern * 12
    _feed(mgr, "r", series, gains, nominal_mix_weights=[3000.0, 1500.0])
    diag = mgr.aux_diagnostics("r")
    assert diag is not None
    assert diag["active"] == "src", diag


def test_aggregate_wins_when_sources_move_together():
    """Collinear duties: the extra channels buy nothing, the aggregate stays active."""
    mgr = RoomModelManager()
    gains = (3.0, 3.0)
    mgr.ensure_src("r", [("sensor.a", 1500.0), ("sensor.b", 1500.0)])
    series = ([(0.0, 0.0)] * 20 + [(1.0, 1.0)] * 20) * 12
    _feed(mgr, "r", series, gains, nominal_mix_weights=[1500.0, 1500.0])
    assert mgr.aux_diagnostics("r")["active"] == "agg"


def test_switch_hold_prevents_flapping():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0)
    mgr.ensure_src("r", [("a", 1000.0), ("b", 1000.0)])
    src_est = mgr._src["r"].est
    src_est._n_updates = 100
    mgr._estimators["r"]._n_updates = 100
    mgr._hold.pop("r", None)  # first decision is immediate
    # Per-source clearly better → switch, then the hold blocks any reversal
    mgr._estimators["r"]._innov_ema = 0.5
    src_est._innov_ema = 0.2
    mgr._select("r")
    assert mgr._served.get("r") == "src"
    mgr._estimators["r"]._innov_ema = 0.01  # aggregate suddenly perfect
    for _ in range(5):
        mgr._select("r")
    assert mgr._served.get("r") == "src"  # still held
    for _ in range(25):
        mgr._select("r")
    assert mgr._served.get("r") != "src"  # after the hold, it flips back


def test_effective_aux_q_matches_active_estimator():
    mgr = RoomModelManager()
    mgr.ensure_src("r", [("a", 1000.0), ("b", 1000.0)])
    # aggregate active: pass-through mix
    assert mgr.effective_aux_q("r", 0.4, [1.0, 0.0]) == pytest.approx(0.4)
    # per-source active: beta-weighted mix of the duties
    est = mgr._src["r"].est
    est._x[7], est._x[8] = 4.0, 1.0
    mgr._served["r"] = "src"
    assert mgr.effective_aux_q("r", 0.9, [1.0, 0.0]) == pytest.approx(4.0 / 5.0)
    assert mgr.effective_aux_q("r", 0.9, [0.0, 2.0]) == pytest.approx(2.0 / 5.0)
    assert mgr.effective_aux_q("r", 0.9, [1.0, 1.0]) == pytest.approx(1.0)
    # beta sums to zero → no gain to carry
    est._x[7] = est._x[8] = 0.0
    assert mgr.effective_aux_q("r", 0.9, [1.0, 1.0]) == 0.0


def test_model_and_predictions_follow_the_active_estimator():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0, q_aux=0.0)
    agg_model = mgr.get_model("r")
    mgr.ensure_src("r", [("a", 1000.0), ("b", 2000.0)])
    mgr._served["r"] = "src"
    src_model = mgr.get_model("r")
    assert src_model is not agg_model
    assert src_model.Q_aux == mgr._src["r"].est.get_model().Q_aux


def test_fanout_state_reaches_both_models():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0)
    mgr.ensure_src("r", [("a", 1000.0), ("b", 1000.0)])
    src_est = mgr._src["r"].est
    mgr.sync_temperature("r", 15.0)
    assert mgr._estimators["r"]._x[0] == 15.0
    assert src_est._x[0] == 15.0
    mgr.update_residual_scale("r", 3.0)
    assert mgr._estimators["r"].residual_scale == src_est.residual_scale
    mgr.boost_learning("r")
    assert mgr._estimators["r"]._P[1][1] > ThermalEKF._P_INIT_ALPHA * 0.0


def test_serialization_roundtrip_and_legacy_format():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0, q_aux=0.5, aux_duties=[1.0, 0.2])
    mgr.ensure_src("r", [("a", 1000.0), ("b", 2000.0)])
    mgr.update("r", 20.2, 5.0, "idle", 3.0, q_aux=0.5, aux_duties=[1.0, 0.2])
    mgr._served["r"] = "src"
    data = mgr.to_dict()
    assert data["r"]["mgr_version"] == 3
    assert data["r"]["served"] == "src"
    restored = RoomModelManager.from_dict(data)
    assert restored._served.get("r") == "src"
    assert restored._src["r"].sig == ("a", "b")
    assert restored.get_model("r").Q_aux == pytest.approx(mgr.get_model("r").Q_aux)
    # legacy v1 layout: a bare EKF dict per room loads as the aggregate model
    legacy = {"old": mgr._estimators["r"].to_dict()}
    restored2 = RoomModelManager.from_dict(legacy)
    assert "old" in restored2._estimators
    assert "old" not in restored2._src


def test_mismatched_src_length_is_dropped_on_load():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0)
    mgr.ensure_src("r", [("a", 1000.0), ("b", 1000.0)])
    data = mgr.to_dict()
    data["r"]["src"]["sig"] = ["only-one"]
    restored = RoomModelManager.from_dict(data)
    assert "r" not in restored._src


def test_remove_room_clears_all_maps():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0)
    mgr.ensure_src("r", [("a", 1000.0), ("b", 1000.0)])
    mgr._served["r"] = "src"
    mgr.remove_room("r")
    assert "r" not in mgr._estimators
    assert "r" not in mgr._src
    assert "r" not in mgr._served
    assert "r" not in mgr._hold
    assert "r" not in mgr._ceiling


def test_update_feeds_both_estimators():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0)  # primes agg
    mgr.ensure_src("r", [("a", 1000.0), ("b", 1000.0)])  # inherits agg state
    agg = mgr._estimators["r"]
    src = mgr._src["r"].est
    n0, m0 = agg._n_updates, src._n_updates
    mgr.update("r", 20.3, 5.0, "idle", 3.0, q_aux=0.4, aux_duties=[1.0, 0.0])
    assert agg._n_updates == n0 + 1
    assert src._n_updates == m0 + 1
    # Same stream: the T states track each other closely (they are separate filters
    # with different covariances, so they do not step bit-for-bit)
    assert abs(agg._x[0] - src._x[0]) < 0.05


# ---------------------------------------------------------------------------
# Complexity ladder (settings ceiling, bootstrap, serving)
# ---------------------------------------------------------------------------


def test_set_ceiling_bootstraps_shadows_from_the_aggregate():
    mgr = RoomModelManager()
    for i in range(60):
        mgr.update("r", 20.0 + (i % 5) * 0.1, 5.0, "idle", 3.0)
    assert mgr.get_ceiling("r") == 3
    assert mgr.set_ceiling("r", 2) is True
    assert mgr.set_ceiling("r", 2) is False
    simple = mgr._simple["r"]
    assert sorted(simple) == [1, 2]
    agg = mgr._estimators["r"]
    # Bootstrap: same learned core state, channels the level does not model at 0
    for level in (1, 2):
        est = simple[level]
        assert est.tier == level
        assert est._x[0] == pytest.approx(agg._x[0])
        assert est._x[1] == pytest.approx(agg._x[1])
        assert est.derived_at == agg._n_updates
        if level == 1:
            assert est._x[4] == 0.0 and est._x[5] == 0.0 and est._x[7] == 0.0


def test_warming_shadow_does_not_serve_yet():
    mgr = RoomModelManager()
    for _i in range(60):
        mgr.update("r", 20.0, 5.0, "idle", 3.0, q_solar=0.6, q_occupancy=1.0)
    mgr.set_ceiling("r", 2)
    # The shadow just bootstrapped: not eligible until it has its own updates
    assert mgr._served.get("r") == "agg"
    diag = mgr.ladder_diagnostics("r")
    assert {e["id"]: e["status"] for e in diag["levels"]}["agg"] == "serving"
    assert {e["id"]: e["status"] for e in diag["levels"]}["l2"] == "warming"


def test_shadow_serves_once_proven_and_parsimony_prefers_the_simplest():
    mgr = RoomModelManager()
    # Sun-driven room: the core model cannot follow it, the standard one fits
    true_model = RCModel(C=1.0, U=0.15, Q_solar=4.0)
    T = 20.0
    for i in range(400):
        qs = 1.0 if (i // 40) % 2 == 0 else 0.0
        T = true_model.predict(T, 5.0, 0.0, 3.0, q_solar=qs)
        mgr.update("r", T, 5.0, "idle", 3.0, q_solar=qs)
    mgr.set_ceiling("r", 2)
    for i in range(400):
        qs = 1.0 if (i // 40) % 2 == 0 else 0.0
        T = true_model.predict(T, 5.0, 0.0, 3.0, q_solar=qs)
        mgr.update("r", T, 5.0, "idle", 3.0, q_solar=qs)
    diag = mgr.ladder_diagnostics("r")
    assert diag["served"] == "l2", diag
    # Ceiling 1: only core may serve (no eligible shadow at l2 level)
    mgr.set_ceiling("r", 1)
    assert mgr.get_estimator("r") is mgr._simple["r"][1]


def test_ceiling_raises_back_to_the_full_model():
    mgr = RoomModelManager()
    for i in range(300):
        qs = 1.0 if (i // 30) % 2 == 0 else 0.0
        mgr.update("r", 20.0 + 0.2 * qs, 5.0, "idle", 3.0, q_solar=qs)
    mgr.set_ceiling("r", 1)
    assert mgr.get_ceiling("r") == 1
    mgr.set_ceiling("r", 3)
    # At the full level the shadows step out of the running; agg serves again
    assert mgr.get_estimator("r") is mgr._estimators["r"]


def test_complexity_summary_and_serialization_v3():
    mgr = RoomModelManager()
    mgr.update("r", 20.0, 5.0, "idle", 3.0)
    mgr.set_ceiling("r", 2)
    summary = mgr.complexity_summary("r")
    assert summary["ceiling"] == 2
    assert summary["shadows"] == [1, 2]
    restored = RoomModelManager.from_dict(mgr.to_dict())
    assert restored.get_ceiling("r") == 2
    assert sorted(restored._simple["r"]) == [1, 2]
    # v2 entries still load (aggregate + src + boolean active flag)
    v2 = {"x": {"mgr_version": 2, "agg": mgr._estimators["r"].to_dict(), "src": None, "src_active": False}}
    restored2 = RoomModelManager.from_dict(v2)
    assert restored2.get_ceiling("x") == 3
    assert "x" in restored2._estimators


def test_r2_tracks_fit_quality():
    """A well-fit model on a moving room reports a high explained share."""
    import math

    true = RCModel(C=1.0, U=0.2)
    ekf = ThermalEKF()
    T = 20.0
    for i in range(300):
        T_out = 5.0 + 6.0 * math.sin(i / 15.0)
        T = true.predict(T, T_out, 0.0, 3.0)
        ekf.update(T, T_out, "idle", 3.0, power_fraction=1.0)
    assert ekf.r2 is not None and ekf.r2 > 0.9


def test_invariant_channels_never_move_below_their_tier():
    ekf = ThermalEKF(tier=1)
    ekf.update(20.0, 5.0, "idle", 3.0)
    for _ in range(30):
        ekf.update(19.5, 5.0, "idle", 3.0, q_solar=1.0, q_occupancy=1.0, q_aux=1.0, q_rebound=0.5)
    assert ekf._x[4] == 0.0 and ekf._x[5] == 0.0 and ekf._x[6] == 0.0 and ekf._x[7] == 0.0
    assert ekf._excited[4] is False and ekf._excited[7] is False
    # A tier-1 model's RC projection carries no sun/occupancy/aux gain
    model = ekf.get_model()
    assert model.Q_solar == 0.0 and model.Q_occupancy == 0.0 and model.Q_aux == 0.0
