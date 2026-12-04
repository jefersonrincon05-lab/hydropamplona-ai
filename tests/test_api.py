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
