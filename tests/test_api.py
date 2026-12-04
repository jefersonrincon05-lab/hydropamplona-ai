"""Exercise normal app entry points and portable output formats."""
import csv
import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from backend.app import app

client = TestClient(app)


def test_official_context_and_synthetic_spatial_event():
    administrative = client.get("/data/pamplona.geojson")
    assert administrative.status_code == 200
    assert administrative.json()["type"] == "FeatureCollection"
    assert client.get("/data/private").status_code == 404

    example = client.get("/api/demo").json()
    assert "Sin observaciones de campo" in example["provenance"]
    result = client.post("/api/precipitation", json={"stations": example["stations"]})
    assert result.status_code == 200, result.text
    data = result.json()
    assert 1 < data["area_km2"] < 1000
    for name in ("thiessen_areas", "isohyet_areas"):
        assert sum(row["area_km2"] for row in data[name]) == pytest.approx(data["area_km2"], rel=1e-6)
    for name in ("arithmetic_mm", "thiessen_mm", "isohyet_mm"):
        assert 32 <= data[name] <= 64


def test_runoff_api_reacts_to_cover_and_preserves_balance():
    inputs = {"precipitation_mm": 50, "intensity_mm_h": 60, "area_km2": 0.5,
              "runoff_coefficient": 0.4, "curve_number": 72, "concentration_minutes": 30,
              "duration_minutes": 50}
    base = client.post("/api/runoff", json=inputs)
    more_pavement = client.post("/api/runoff", json={**inputs, "impervious_pct": 25})
    assert base.status_code == more_pavement.status_code == 200
    changed = more_pavement.json()
    assert changed["rational"]["peak_m3_s"] > base.json()["rational"]["peak_m3_s"]
    for method in ("rational", "scs_cn"):
        result = changed[method]
        assert result["runoff_mm"] + result["losses_mm"] == pytest.approx(50)
        assert result["volume_m3"] == pytest.approx(result["runoff_mm"] * 500)
    assert client.post("/api/runoff", json={**inputs, "impervious_pct": 80, "vegetation_pct": 30}).status_code == 422


@pytest.mark.parametrize("extension", ["csv", "xlsx"])
def test_station_history_upload(extension):
    rows = [
        ["id", "longitud", "latitud", "precipitacion_mm", "fecha"],
        ["a", -72.7, 7.4, 24, "2026-07-01"],
        ["a", -72.7, 7.4, 47, "2026-07-02"],
        ["b", -72.6, 7.4, 38, "2026-07-02"],
    ]
    if extension == "xlsx":
        book = Workbook()
        for row in rows:
            book.active.append(row)
        data = io.BytesIO()
        book.save(data)
        payload = data.getvalue()
    else:
        data = io.StringIO()
        csv.writer(data).writerows(rows)
        payload = data.getvalue().encode()
    result = client.post("/api/stations", files={"file": (f"registros.{extension}", payload)})
    assert result.status_code == 200, result.text
    assert [r["precipitation_mm"] for r in result.json()["stations"]] == [47, 38]
    assert len(result.json()["records"]) == 3


def test_tabular_report_exports():
    data = {"title": "Prueba de caudal", "rows": [{"Escenario": "Lluvia", "Caudal (m³/s)": 3.2}]}
    csv_result = client.post("/api/export/csv", json=data)
    assert "Lluvia,3.2" in csv_result.content.decode("utf-8-sig")
    xlsx = client.post("/api/export/xlsx", json=data)
    assert load_workbook(io.BytesIO(xlsx.content)).active["B2"].value == 3.2
    pdf = client.post("/api/export/pdf", json=data)
    assert pdf.content.startswith(b"%PDF")


def test_scenario_map_uses_common_basin_and_effective_cover():
    basin = {
        "type": "Polygon",
        "coordinates": [[[-72.69, 7.36], [-72.67, 7.36], [-72.67, 7.38],
                         [-72.69, 7.38], [-72.69, 7.36]]],
    }
    baseline = {"precipitation_mm": 50, "intensity_mm_h": 50,
                "runoff_coefficient": 0.4, "curve_number": 72}
    alternative = {**baseline, "impervious_pct": 50}
    result = client.post("/api/scenarios/map", json={
        "basin": basin, "baseline": baseline, "alternative": alternative,
    })
    assert result.status_code == 200, result.text
    mapped = result.json()
    assert mapped["spatial_model"] == "uniform"
    assert mapped["baseline"]["rational"]["runoff_mm"] == 20
    assert mapped["difference"]["rational"]["runoff_mm"] == pytest.approx(12.5)
    assert mapped["difference"]["rational"]["volume_m3"] == pytest.approx(12500 * mapped["area_km2"])
    assert mapped["map"]["features"][0]["properties"]["delta_rational_mm"] == pytest.approx(12.5)
    malformed = client.post("/api/scenarios/map", json={
        "basin": {"type": "Feature", "geometry": {"type": "Desconocido", "coordinates": [0, 0]}},
        "baseline": baseline, "alternative": alternative,
    })
    assert malformed.status_code == 422


def test_catchment_from_bundled_dem_matches_d8_accumulation():
    terrain = client.get("/api/terrain").json()
    flow = terrain["flow_paths"]["features"][0]
    longitude, latitude = flow["geometry"]["coordinates"][0]
    response = client.post("/api/terrain/catchment", params={"longitude": longitude, "latitude": latitude})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["basin"]["geometry"]["type"] in {"Polygon", "MultiPolygon"}
    assert result["area_km2"] == pytest.approx(flow["properties"]["upstream_area_km2"])
    assert result["cells"] == flow["properties"]["upstream_cells"]
    assert result["outlet"]["snap_distance_m"] < 0.01
    event = client.get("/api/demo").json()
    rain = client.post("/api/precipitation", json={
        "basin": result["basin"], "stations": event["stations"], "cell_size_m": 400, "band_width_mm": 10,
    })
    assert rain.status_code == 200, rain.text
    assert any(band["area_km2"] == 0 for band in rain.json()["isohyet_areas"])
    mapped = client.post("/api/scenarios/map", json={
        "basin": result["basin"], "rainfall_zones": rain.json()["thiessen"],
        "baseline": event["scenario"], "alternative": {**event["scenario"], "precipitation_mm": 80},
    })
    assert mapped.status_code == 200, mapped.text
    assert mapped.json()["spatial_model"] == "thiessen"


def test_bundled_terrains_are_conditioned_and_documented():
    municipio = client.get("/api/terrain").json()
    raw = client.get("/api/terrain", params={"acondicionar": False}).json()
    assert municipio["conditioning"]["conditioned"] is True
    assert municipio["conditioning"]["burned_cells"] > 0
    assert municipio["dem"]["source"] == "municipio"
    assert raw["conditioning"]["conditioned"] is False
    # Hallazgo A-01: sin acondicionar, las depresiones del DSM truncan la red.
    assert municipio["largest_contributing_area_km2"] > 10 * raw["largest_contributing_area_km2"]
    assert municipio["outlet_cells"] < raw["outlet_cells"]

    cabecera = client.get("/api/terrain", params={"fuente": "cabecera"}).json()
    assert cabecera["dem"]["source"] == "cabecera"
    assert cabecera["resolution_m"] == [4, 4]
    assert cabecera["crs"] == "EPSG:9377"
    flow = cabecera["flow_paths"]["features"][0]
    longitude, latitude = flow["geometry"]["coordinates"][0]
    result = client.post("/api/terrain/catchment", params={
        "longitude": longitude, "latitude": latitude, "fuente": "cabecera",
    }).json()
    assert result["cells"] == flow["properties"]["upstream_cells"]
    assert result["conditioning"]["burn_depth_m"] == 2.0

    scene = cabecera["scene"]
    assert scene["rows"] * scene["columns"] == len(scene["elevation_m"])
    assert scene["geo_fit_max_error_m"] < 1
    assert cabecera["dem"]["buildings_file"] == "/data/pamplona-edificaciones-cabecera.geojson"
    compressed = client.get("/api/terrain", params={"fuente": "cabecera"}, headers={"Accept-Encoding": "gzip"})
    assert compressed.headers.get("content-encoding") == "gzip"
    assert client.get("/data/pamplona-edificaciones-cabecera.geojson").status_code == 200

    exported = client.get("/api/terrain/conditioned", params={"fuente": "cabecera"})
    assert exported.status_code == 200 and exported.content[:2] in (b"II", b"MM")
    assert client.get("/data/pamplona-drenaje-cabecera.geojson").status_code == 200
