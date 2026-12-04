import json
import math

import fiona
import numpy as np
import pytest
from pyproj import Transformer
from rasterio.crs import CRS
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import Point, shape

from backend.terrain import analyze_dem, delineate_catchment, export_dem, export_geopackage


def geotiff(values, *, crs="EPSG:9377", transform=None):
    elevation = np.asarray(values, dtype=np.float32)
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff", height=elevation.shape[0], width=elevation.shape[1], count=1,
            dtype=elevation.dtype, crs=crs, nodata=np.nan,
            transform=transform or from_origin(5_000_000, 2_000_000, 20, 40),
        ) as dataset:
            dataset.write(elevation, 1)
            dataset.set_band_unit(1, "m")
        return memory.read()


def read_layer(contents):
    with MemoryFile(contents) as memory, memory.open() as dataset:
        return dataset.read(1), dataset.crs, dataset.transform, dataset.nodata


def test_d8_plane_and_slope():
    # Plano sintético con caída exclusiva hacia el este y celdas rectangulares.
    dem = geotiff([[30, 20, 10]] * 3)
    summary = analyze_dem(dem)
    assert summary["resolution_m"] == [20, 40]
    assert summary["outlet_cells"] == 3
    assert summary["max_elevation_m"] == 30
    assert summary["largest_contributing_area_km2"] == pytest.approx(3 * 20 * 40 / 1e6)
    assert summary["mean_slope_deg"] == pytest.approx(math.degrees(math.atan(10 / 20)))
    assert summary["flow_paths"]["features"]
    assert summary["contours"]["features"]
    assert summary["surface"]["elevation_m"][0] == [30, 20, 10]
    assert json.dumps(summary, allow_nan=False)

    direction, epsg, transform, nodata = read_layer(export_dem(dem, "direction"))
    np.testing.assert_array_equal(direction, [[1, 1, 0]] * 3)
    assert epsg == CRS.from_epsg(9377)
    assert transform.a == 20
    assert nodata == 255
    accumulation, *_ = read_layer(export_dem(dem, "accumulation"))
    np.testing.assert_array_equal(accumulation, [[1, 2, 3]] * 3)


def test_d8_sink_mass_conservation_and_nodata():
    # Todos los centros válidos de esta cuadrícula drenan a un único sumidero.
    dem = geotiff([[np.nan, 10, 10], [10, 0, 10], [10, 10, 10]])
    directions, *_ = read_layer(export_dem(dem, "direction"))
    accumulation, *_ = read_layer(export_dem(dem, "accumulation"))
    assert directions[0, 0] == 255
    assert accumulation[0, 0] == 0
    assert directions[1, 1] == 0
    assert accumulation[1, 1] == 8
    assert int(accumulation[directions == 0].sum()) == np.count_nonzero(directions != 255)


def test_dem_geographic_is_reprojected():
    # Cuadrícula ficticia en un CRS geográfico, solo para verificar reproyección.
    dem = geotiff(
        [[10, 20, 30], [10, 20, 30], [10, 20, 30]],
        crs="EPSG:4326",
        transform=from_origin(-72.65, 7.38, 0.0003, 0.0003),
    )
    summary = analyze_dem(dem)
    assert summary["crs"] == "EPSG:9377"
    assert 20 < summary["resolution_m"][0] < 40
    assert summary["valid_cells"] > 0


def test_invalid_dem_is_reported():
    with pytest.raises(ValueError, match="GeoTIFF"):
        analyze_dem(b"un archivo de texto")
    with pytest.raises(ValueError, match="elevaciones válidas"):
        analyze_dem(geotiff([[np.nan, np.nan]]))


def test_catchment_traces_diagonal_upstream_cells_without_the_downstream_cell():
    dem = geotiff([[15, np.nan, 12], [np.nan, 10, np.nan], [np.nan, np.nan, 4]])
    to_geo = Transformer.from_crs(9377, 4326, always_xy=True)
    click = to_geo.transform(5_000_034, 1_999_937)
    result = delineate_catchment(dem, *click)
    assert result["cells"] == 3
    assert result["area_km2"] == pytest.approx(3 * 20 * 40 / 1e6)
    assert result["outlet"]["snap_distance_m"] == pytest.approx(5)
    assert result["outlet"]["row"] == result["outlet"]["column"] == 1
    assert result["touches_dem_edge"] and result["touches_nodata"]
    geometry = shape(result["basin"]["geometry"])
    assert geometry.geom_type == "MultiPolygon" and geometry.is_valid
    assert geometry.contains(Point(*to_geo.transform(5_000_030, 1_999_940)))
    assert not geometry.covers(Point(*to_geo.transform(5_000_050, 1_999_900)))
    assert json.dumps(result, allow_nan=False)


def test_catchment_outlet_checks_data_bounds_and_local_flat():
    dem = geotiff([[10, np.nan, 10], [10, 10, 10], [10, 10, 10]])
    to_geo = Transformer.from_crs(9377, 4326, always_xy=True)
    with pytest.raises(ValueError, match="fuera del DEM"):
        delineate_catchment(dem, *to_geo.transform(5_001_000, 1_999_000))
    with pytest.raises(ValueError, match="sin datos"):
        delineate_catchment(dem, *to_geo.transform(5_000_030, 1_999_980))
    result = delineate_catchment(dem, *to_geo.transform(5_000_030, 1_999_940))
    assert result["cells"] == 1
    assert not result["touches_dem_edge"] and result["touches_nodata"]
    assert result["basin"]["geometry"]["type"] == "Polygon"


def test_geopackage_round_trip(tmp_path):
    # Geometrías de prueba sin representación de territorio real.
    collection = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]},
             "properties": {"n": 1, "precip_mm": 2.5, "nombre": "Señal"}},
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [1, 2]},
             "properties": {"n": 2, "precip_mm": None, "nombre": "Control"}},
        ],
    }
    gpkg = tmp_path / "resultado.gpkg"
    gpkg.write_bytes(export_geopackage(collection))
    with fiona.open(gpkg, layer="resultados") as output:
        assert output.driver == "GPKG"
        assert output.crs.to_epsg() == 4326
        first, second = list(output)
        assert first.properties["precip_mm"] == 2.5
        assert first.properties["nombre"] == "Señal"
        assert second.properties["precip_mm"] is None
        assert tuple(second.geometry.coordinates) == (1, 2)


def test_synthetic_learning_reports_held_out_metrics():
    from backend.learning import evaluate_synthetic

    result = evaluate_synthetic(samples=120, seed=15, include_xgboost=False)
    assert result == evaluate_synthetic(samples=120, seed=15, include_xgboost=False)
    assert result["data_source"] == "synthetic_scs_cn"
    assert result["field_validated"] is False
    assert result["train_samples"] == 90
    assert result["test_samples"] == 30
    assert set(result["metrics"]) == {"linear_regression", "random_forest"}
    for metrics in result["metrics"].values():
        assert math.isfinite(metrics["r2"])
        assert 0 <= metrics["mae_mm"] <= metrics["rmse_mm"]
