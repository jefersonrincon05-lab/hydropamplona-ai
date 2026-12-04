import pytest
from shapely.geometry import box, mapping

from backend.scenario import compare_runoff_map
from backend.science import precipitation


BASIN = mapping(box(-0.02, -0.01, 0.02, 0.01))


def scenario(rain, coefficient=0.5, curve_number=75):
    return {
        "precipitation_mm": rain,
        "intensity_mm_h": rain,
        "runoff_coefficient": coefficient,
        "curve_number": curve_number,
    }


def zones(depths):
    stations = [
        {"id": name, "longitude": longitude, "latitude": 0, "precipitation_mm": depth}
        for name, longitude, depth in zip(["A", "B"], [-0.01, 0.01], depths)
    ]
    return precipitation(BASIN, stations)["thiessen"]


def test_uniform_map_recovers_known_event_balance_and_difference():
    result = compare_runoff_map(BASIN, scenario(20, 0.5), scenario(40, 0.8))
    assert result["spatial_model"] == "uniform"
    assert len(result["map"]["features"]) == 1
    feature = result["map"]["features"][0]
    assert feature["properties"]["delta_rational_mm"] == 22
    assert result["baseline"]["rational"]["losses_mm"] == 10
    assert result["alternative"]["rational"]["losses_mm"] == pytest.approx(8)
    assert result["difference"]["rational"]["volume_m3"] == pytest.approx(22_000 * result["area_km2"])


def test_thiessen_pattern_conserves_scenario_rainfall_and_aggregates_nonlinear_cn():
    result = compare_runoff_map(BASIN, scenario(20), scenario(50), rainfall_zones=zones([10, 30]))
    uniform = compare_runoff_map(BASIN, scenario(20), scenario(50))
    assert result["spatial_model"] == "thiessen"
    assert [feature["properties"]["alternative_precipitation_mm"] for feature in result["map"]["features"]] == (
        pytest.approx([25, 75], rel=1e-6)
    )
    assert result["covered_area_km2"] == pytest.approx(result["area_km2"], rel=1e-7)
    assert result["baseline"]["precipitation_mm"] == pytest.approx(20)
    assert result["alternative"]["precipitation_mm"] == pytest.approx(50)
    assert result["alternative"]["rational"]["runoff_mm"] == pytest.approx(25)
    scs = result["alternative"]["scs_cn"]
    assert scs["runoff_mm"] > uniform["alternative"]["scs_cn"]["runoff_mm"]
    assert scs["losses_mm"] + scs["runoff_mm"] == pytest.approx(50)
    assert scs["volume_m3"] == pytest.approx(scs["runoff_mm"] * result["covered_area_km2"] * 1000)


def test_missing_and_overlapping_zones_are_rejected():
    incomplete = zones([15, 35])
    incomplete["features"].pop()
    with pytest.raises(ValueError, match="no cubren"):
        compare_runoff_map(BASIN, scenario(20), scenario(50), rainfall_zones=incomplete)
    overlapping = zones([15, 35])
    overlapping["features"].append(overlapping["features"][0])
    with pytest.raises(ValueError, match="superponen"):
        compare_runoff_map(BASIN, scenario(20), scenario(50), rainfall_zones=overlapping)


def test_zero_rainfall_pattern_defaults_to_uniform():
    result = compare_runoff_map(BASIN, scenario(0), scenario(30), rainfall_zones=zones([0, 0]))
    assert result["spatial_model"] == "uniform"
    assert result["baseline"]["rational"]["runoff_mm"] == 0
    assert result["alternative"]["rational"]["runoff_mm"] == pytest.approx(15)


def test_thiessen_geojson_round_trip_on_pamplona_boundary():
    from backend.app import basin_feature, demo, municipal_boundary

    basin = basin_feature(municipal_boundary())
    rainfall = precipitation(basin, demo()["stations"])["thiessen"]
    result = compare_runoff_map(basin, scenario(40), scenario(65, 0.8), rainfall_zones=rainfall)
    assert result["spatial_model"] == "thiessen"
    assert result["covered_area_km2"] == pytest.approx(result["area_km2"], rel=1e-6)
    assert result["difference"]["precipitation_mm"] == pytest.approx(25)
