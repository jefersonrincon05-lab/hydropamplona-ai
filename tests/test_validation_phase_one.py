"""Independent dimensional, analytic and regression checks for phase one."""

from fractions import Fraction

import numpy as np
import pytest
from fastapi.testclient import TestClient
from shapely import union_all
from shapely.geometry import box, mapping

from backend import science
from backend.app import app
from backend.hydro_units import area_weighted_mean, depth_to_volume_m3, volume_to_depth_mm
from backend.scs_cn import scs_cn_event
from backend.water_balance import water_balance

MM_PRECISION = 1e-12
VOLUME_PRECISION = 1e-8


def test_reference_rainfall_volume_and_inverse():
    # 10⁻³ m × 10⁶ m², as specified independently of the implementation.
    assert depth_to_volume_m3(1, 1) == 1_000
    assert volume_to_depth_mm(1_000, 1) == 1
    assert depth_to_volume_m3([1, 0], 2).tolist() == [2_000, 0]
    with pytest.raises(ValueError, match="mayor que cero"):
        volume_to_depth_mm(1, 0)


def test_reference_rational_peak_and_domain_indicators():
    result = science.runoff(60, 60, 1, 0.70, 75, concentration_minutes=40, duration_minutes=30)["rational"]
    # 42000 m³/h ÷ 3600 s/h.
    assert result["peak_m3_s"] == pytest.approx(Fraction(35, 3))
    assert result["runoff_mm"] == pytest.approx(42)
    assert result["water_balance"]["absolute_error_m3"] <= VOLUME_PRECISION
    assert result["duration_at_least_tc"] is False
    assert result["within_fhwa_recommended_area"] is False
    assert len(result["warnings"]) == 2
    assert area_weighted_mean([0.3, 0.8], [1, 3]) == pytest.approx(0.675)


def test_reference_scs_cn_uses_independent_exact_fractions():
    scs = science.runoff(60, 60, 1, 0.7, 75)["scs_cn"]
    # S=254/3, Ia=254/15, W=646/15. Thus Pe=104329/7185 mm.
    assert scs["retention_mm"] == pytest.approx(Fraction(254, 3), abs=MM_PRECISION)
    assert scs["initial_abstraction_mm"] == pytest.approx(Fraction(254, 15), abs=MM_PRECISION)
    assert scs["runoff_mm"] == pytest.approx(Fraction(104329, 7185), abs=MM_PRECISION)
    assert scs["volume_m3"] == pytest.approx(Fraction(104329000, 7185), abs=VOLUME_PRECISION)
    assert scs["water_balance"]["absolute_error_m3"] <= VOLUME_PRECISION
    changed = science.runoff(60, 60, 1, 0.7, 75, initial_abstraction_ratio=0)["scs_cn"]
    assert changed["initial_abstraction_mm"] == 0
    assert changed["runoff_mm"] == pytest.approx(Fraction(5400, 217), abs=MM_PRECISION)


@pytest.mark.parametrize("moisture", ["dry", "normal", "wet"])
def test_reference_cn100_passes_the_entire_storm(moisture):
    event = scs_cn_event([0, 5, 15, 0], 1, 100, moisture=moisture)
    assert event["cumulative_runoff_mm"].tolist() == [0, 5, 20, 20]
    assert event["incremental_runoff_mm"].tolist() == [0, 5, 15, 0]
    assert event["incremental_losses_mm"].tolist() == [0, 0, 0, 0]
    assert event["total_balance"]["residual_m3"] == 0


def test_reference_four_thiessen_cells_cover_without_overlap():
    # Bisectors at 1,000, 3,000, 6,000 m across a 10 km × 10 km basin.
    basin = box(0, 0, 10_000, 10_000)
    positions = [(x, 5000) for x in [200, 1800, 4200, 7800]]
    cells, rows, checks = science._thiessen(basin, list("ABCD"), np.array([40, 50, 60, 70]), positions)
    assert [row["area_km2"] for row in rows] == [10, 20, 30, 40]
    assert sum(row["contribution_mm"] for row in rows) == pytest.approx(60, abs=MM_PRECISION)
    assert basin.equals(union_all(cells))
    assert all(left.intersection(right).area == 0 for i, left in enumerate(cells) for right in cells[:i])
    assert checks["symmetric_difference_km2"] == checks["sum_minus_union_km2"] == 0


def test_reference_isohyet_bands_clip_a_known_linear_surface(monkeypatch):
    # P(x,y)=40+x/100. Prescribed widths are 1 km and strip heights are 20, 30, 50 km.
    basin = union_all([box(0, 0, 1000, 20_000), box(1000, 0, 2000, 30_000), box(2000, 0, 3000, 50_000)])
    monkeypatch.setattr(
        science, "_idw",
        lambda xs, ys, coordinates, depths, power: np.broadcast_to(40 + xs / 100, (len(ys), len(xs))),
    )
    regions, rows, _, checks = science._isohyets(basin, np.array([40, 70]), [], 1800, 10, 2)
    assert [row["area_km2"] for row in rows] == pytest.approx([20, 30, 50], abs=1e-7)
    assert [row["representative_mm"] for row in rows] == [45, 55, 65]
    assert sum(row["contribution_mm"] for row in rows) == pytest.approx(58, abs=1e-7)
    assert max(checks["symmetric_difference_km2"], checks["sum_minus_union_km2"]) <= checks["tolerance_km2"]
    assert len(regions) == 3


def test_idw_matches_exact_gauges_and_one_analytic_weight():
    values = science._idw(np.array([0, 0.5, 1, 2]), np.array([0]), [(0, 0), (2, 0)], np.array([20., 60.]), 2)
    # At x=0.5, the stations have weight ratio 9:1; at x=1 they have equal weights.
    assert values[0].tolist() == pytest.approx([20, 24, 40, 60], abs=MM_PRECISION)


def test_closed_domain_temporal_and_spatial_mass_bookkeeping():
    # Independent storage solution: two cells, 100 and 150 m³ per mm respectively.
    rain = depth_to_volume_m3([[1, 1], [0, 2], [3, 0]], [0.1, 0.15])
    storage = [[0, 0], [100, 150], [100, 450], [400, 450]]
    checked = water_balance(rain, initial_storage_m3=storage[:-1], final_storage_m3=storage[1:])
    np.testing.assert_allclose(checked["absolute_error_m3"], 0, atol=VOLUME_PRECISION)
    assert water_balance(850, final_storage_m3=850)["residual_m3"] == 0
    # A mismeasured final storage stays visible as an imbalance.
    assert water_balance(850, final_storage_m3=849)["residual_m3"] == 1


def test_dry_domain_and_balance_reports_unexplained_errors():
    event = scs_cn_event([0, 0, 0], 2, 75)
    assert event["cumulative_runoff_mm"].tolist() == [0, 0, 0]
    assert event["total_balance"]["relative_error"] == 0
    terms = water_balance(120, inflow_m3=10, infiltration_m3=40, evaporation_m3=5, outflow_m3=50,
                          initial_storage_m3=70, final_storage_m3=90, other_losses_m3=10)
    assert terms["storage_change_m3"] == 20
    assert terms["residual_m3"] == terms["absolute_error_m3"] == 5
    assert terms["relative_error"] == pytest.approx(Fraction(1, 26))
    assert terms["within_tolerance"] is False
    assert water_balance(0, initial_storage_m3=80, final_storage_m3=50, outflow_m3=30)["residual_m3"] == 0


def test_interval_excess_matches_formula_and_uses_abstraction_once():
    total = float(Fraction(104329, 7185))
    event = scs_cn_event([10, 5, 20, 25], 1, 75)
    assert event["incremental_runoff_mm"][:2].tolist() == [0, 0]
    assert event["cumulative_runoff_mm"][-1] == pytest.approx(total, abs=MM_PRECISION)
    assert event["incremental_runoff_mm"].sum() == pytest.approx(total, abs=MM_PRECISION)
    assert event["cumulative_initial_abstraction_used_mm"][-1] == pytest.approx(Fraction(254, 15))
    assert scs_cn_event([60], 1, 75)["cumulative_runoff_mm"][-1] == pytest.approx(total, abs=MM_PRECISION)
    np.testing.assert_allclose(event["interval_balance"]["absolute_error_m3"], 0, atol=VOLUME_PRECISION)


def test_spatial_partitions_use_local_cn_and_area_before_aggregation():
    event = scs_cn_event([[10, 10], [50, 50]], [1, 2], [75, 100])
    assert event["cumulative_runoff_m3"][-1].tolist() == pytest.approx([104329000 / 7185, 120_000])
    assert event["total_balance"]["precipitation_m3"] == 180_000
    assert event["total_balance"]["absolute_error_m3"] <= VOLUME_PRECISION
    assert event["max_incremental_closure_error_mm"] <= MM_PRECISION


def test_small_intervals_preserve_positive_excess_and_mass():
    # Sub-micrometre steps expose cancellation in direct differences of retention.
    depth = 100.0
    event = scs_cn_event([depth, *([np.spacing(depth)] * 50)], 1, 75)
    assert np.all(event["incremental_runoff_mm"][1:] > 0)
    assert np.all(event["incremental_losses_mm"] >= 0)
    assert event["max_incremental_closure_error_mm"] <= MM_PRECISION
    assert event["total_balance"]["absolute_error_m3"] <= VOLUME_PRECISION


def test_new_contracts_accept_events_and_reject_invalid_inputs():
    client = TestClient(app)
    event = {"rainfall_mm_by_interval": [10, 50], "area_km2": 1, "curve_number": 75}
    result = client.post("/api/hydrology/scs-cn/event", json=event)
    assert result.status_code == 200, result.text
    assert result.json()["cumulative_runoff_mm"] == pytest.approx([0, 104329 / 7185])
    assert client.post("/api/hydrology/scs-cn/event", json={**event, "initial_abstraction_ratio": 2}).status_code == 422
    assert client.post("/api/hydrology/scs-cn/event", json={**event, "rainfall_mm_by_interval": [80_000, 30_000]}).status_code == 422
    balance = client.post("/api/hydrology/balance", json={"precipitation_m3": 1000, "final_storage_m3": 900})
    assert balance.status_code == 200
    assert balance.json()["relative_error"] == 0.1
    assert balance.json()["within_tolerance"] is False
    assert client.post("/api/hydrology/balance", json={"precipitation_m3": -1}).status_code == 422


def test_scenario_comparison_propagates_the_abstraction_ratio():
    client = TestClient(app)
    baseline = {"precipitation_mm": 60, "intensity_mm_h": 60, "runoff_coefficient": 0.7, "curve_number": 75}
    result = client.post("/api/scenarios/map", json={
        "basin": mapping(box(-72.69, 7.36, -72.67, 7.38)),
        "baseline": baseline,
        "alternative": {**baseline, "initial_abstraction_ratio": 0},
    })
    assert result.status_code == 200, result.text
    assert result.json()["difference"]["scs_cn"]["runoff_mm"] == pytest.approx(
        Fraction(5400, 217) - Fraction(104329, 7185), abs=MM_PRECISION,
    )
