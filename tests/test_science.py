import math

import pytest
from shapely.geometry import MultiPolygon, Polygon, box, mapping, shape

from backend.science import precipitation, runoff


def gauge(identifier, longitude, depth, latitude=0):
    return {"id": identifier, "longitude": longitude, "latitude": latitude, "precipitation_mm": depth}


def test_thiessen_recovers_known_unequal_area_weights():
    basin = mapping(box(-0.02, -0.01, 0.02, 0.01))
    result = precipitation(basin, [gauge("A", -0.01, 20), gauge("B", 0.02, 60)])
    assert result["arithmetic_mm"] == 40
    # The perpendicular bisector lies at 0.005° longitude, giving areas 5:3.
    assert [row["weight"] for row in result["thiessen_areas"]] == pytest.approx([0.625, 0.375], abs=2e-7)
    assert result["thiessen_mm"] == pytest.approx(35, abs=1e-5)
    area = sum(row["area_km2"] for row in result["thiessen_areas"])
    assert area == pytest.approx(result["area_km2"], rel=1e-9)
    assert result["area_km2"] == pytest.approx(9.84726, rel=1e-4)


def test_idw_isohyet_symmetry_and_area_conservation():
    basin = mapping(box(-0.02, -0.01, 0.02, 0.01))
    result = precipitation(
        basin, [gauge("A", -0.01, 20), gauge("B", 0.01, 60)], band_width_mm=10
    )
    bands = result["isohyet_areas"]
    assert [band["representative_mm"] for band in bands] == [25, 35, 45, 55]
    assert [band["weight"] for band in bands] == pytest.approx(
        [band["weight"] for band in reversed(bands)], abs=2e-7
    )
    assert sum(band["weight"] for band in bands) == pytest.approx(1, rel=1e-8)
    assert result["isohyet_mm"] == pytest.approx(40, abs=1e-5)
    contours = result["isohyet_lines"]["features"]
    assert [line["properties"]["precipitation_mm"] for line in contours] == [30, 40, 50]
    assert all(shape(line["geometry"]).length > 0 for line in contours)


def test_station_outside_basin_and_hole_are_preserved():
    exterior = box(-0.02, -0.02, 0.02, 0.02)
    hole = box(-0.01, -0.01, 0.01, 0.01)
    donut = Polygon(exterior.exterior.coords, [hole.exterior.coords])
    basin = mapping(MultiPolygon([donut, box(0.03, 0, 0.04, 0.01)]))
    result = precipitation(basin, [gauge("A", 0, 23), gauge("B", 0.25, 23)])
    assert result["isohyet_mm"] == 23
    assert len(result["isohyets"]["features"]) == 1
    geometry = shape(result["isohyets"]["features"][0]["geometry"])
    assert geometry.geom_type == "MultiPolygon"
    assert sum(len(part.interiors) for part in geometry.geoms) == 1
    assert result["thiessen_areas"][1]["area_km2"] == 0
    assert len(result["thiessen"]["features"]) == 1


def test_collinear_gauges_and_zero_precipitation():
    basin = {"type": "Feature", "properties": {}, "geometry": mapping(box(-0.015, -0.01, 0.015, 0.01))}
    result = precipitation(basin, [gauge("A", -0.01, 0), gauge("B", 0, 0), gauge("C", 0.01, 0)])
    assert [row["weight"] for row in result["thiessen_areas"]] == pytest.approx([1 / 3] * 3, rel=2e-7)
    assert result["arithmetic_mm"] == result["thiessen_mm"] == result["isohyet_mm"] == 0
    assert result["isohyet_lines"]["features"] == []


def test_rejects_coincident_stations_and_excessive_mesh():
    basin = mapping(box(-0.02, -0.01, 0.02, 0.01))
    with pytest.raises(ValueError, match="coincidentes"):
        precipitation(basin, [gauge("A", 0, 20), gauge("B", 0, 30)])
    with pytest.raises(ValueError, match="malla"):
        precipitation(basin, [gauge("A", 0, 20)], cell_size_m=0.01)
    with pytest.raises(ValueError, match="franjas"):
        precipitation(basin, [gauge("A", 0, 20), gauge("B", 0.01, 60)], band_width_mm=0.5)


def test_rational_peak_and_runoff_balance_in_si():
    result = runoff(40, 36, 0.7, 0.5, 75, concentration_minutes=30, duration_minutes=60)["rational"]
    assert result["runoff_mm"] == result["losses_mm"] == 20
    assert result["volume_m3"] == 14_000
    assert result["peak_m3_s"] == pytest.approx(3.5)
    assert result["duration_at_least_tc"] is True
    assert result["within_fhwa_recommended_area"] is True


def test_scs_matches_tr55_worksheet_2_1_and_closes_water_balance():
    # USDA TR-55 (1986), Fig. 2-5. Convert the published 6.0 in, CN 70,
    # and rounded runoff 2.81 in to mm without changing the model.
    rain = 6 * 25.4
    result = runoff(rain, 6.35, 1, 0.4, 70)["scs_cn"]
    assert result["runoff_mm"] == pytest.approx(2.81 * 25.4, abs=0.005 * 25.4)
    assert result["peak_m3_s"] is None
    assert result["retention_mm"] == pytest.approx(108.8571428571)
    assert sum(result[key] for key in [
        "runoff_mm", "initial_abstraction_used_mm", "actual_retention_mm"
    ]) == pytest.approx(rain)


def test_scs_threshold_impervious_endpoint_and_peak_conversion():
    suppressed = runoff(10, 20, 1, 0.2, 55)["scs_cn"]
    assert suppressed["runoff_mm"] == 0
    assert suppressed["initial_abstraction_used_mm"] == 10
    assert suppressed["actual_retention_mm"] == 0

    impervious = runoff(30, 30, 2, 1, 100, concentration_minutes=50, duration_minutes=60)["scs_cn"]
    assert impervious["losses_mm"] == 0
    assert impervious["volume_m3"] == 60_000
    assert impervious["unit_hydrograph_peak_time_h"] == pytest.approx(1)
    assert impervious["peak_m3_s"] == pytest.approx(12.48)


def test_scs_moisture_increases_runoff_and_invalid_numbers_are_rejected():
    results = [runoff(65, 30, 1, 0.5, 75, moisture=value)["scs_cn"] for value in ("dry", "normal", "wet")]
    assert results[0]["runoff_mm"] < results[1]["runoff_mm"] < results[2]["runoff_mm"]
    assert all(math.isclose(row["volume_m3"], row["runoff_mm"] * 1_000) for row in results)
    with pytest.raises(ValueError, match="finito"):
        runoff(float("nan"), 20, 1, 0.2, 55)
    with pytest.raises(ValueError, match="humedad"):
        runoff(10, 20, 1, 0.2, 55, moisture="invalid")
