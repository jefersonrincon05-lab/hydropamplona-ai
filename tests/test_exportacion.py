"""Exportación integral: simulación 3D (port numpy), libro de Excel, memoria PDF y paquete ZIP."""
import hashlib
import io
import json
import zipfile

import numpy as np
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from backend import app as api
from backend.simulation import (FIXED_SCALE_MAX_M3_S, RUNOFF_RAMP, classify, rain_event, route_event,
                                runoff_scale)

client = TestClient(api.app)

HYDROLOGY = {"area_km2": 2.4, "precipitation_mm": 42, "intensity_mm_h": 42, "runoff_coefficient": 0.45,
             "curve_number": 78, "concentration_minutes": 35, "duration_minutes": 60, "impervious_pct": 38,
             "vegetation_pct": 30, "moisture": "normal"}
LONG_TEXT = ("Observación de campo muy extensa " * 12).strip() + " FIN-DEL-TEXTO"
STATIONS = [
    {"id": "=HYPERLINK(\"x\")", "longitude": -72.65, "latitude": 7.38, "precipitation_mm": 30},
    {"id": "Estación B", "longitude": -72.64, "latitude": 7.37, "precipitation_mm": 45},
    {"id": "Estación C", "longitude": -72.66, "latitude": 7.36, "precipitation_mm": 0},
]


def payload(**extra):
    body = {
        "title": "Prueba de exportación",
        "hydrology": HYDROLOGY, "method": "scs_cn",
        "design": {"mode": "idf", "idf": {"k": 1200, "m": 0.18, "c": 12, "n": 0.82, "return_period_years": 25},
                   "peak_position": 0.4, "return_period_years": 25},
        "stations": STATIONS, "synthetic": True, "rain_source": LONG_TEXT,
        "scenarios": [{"name": "Referencia", "input": HYDROLOGY},
                      {"name": "Sin lluvia efectiva", "input": {**HYDROLOGY, "precipitation_mm": 5, "intensity_mm_h": 5}}],
        "simulation": {"precipitation_mm": 42, "duration_min": 60, "moisture": "normal", "scale_mode": "auto"},
        "rows": [{f"columna_{k:02d}": (LONG_TEXT if k == 3 else k * 1.5) for k in range(15)}],
    }
    body.update(extra)
    return body


@pytest.fixture(scope="module")
def grid():
    return api._simulation_grid("cabecera")


# --- Simulación 3D ---------------------------------------------------------------------------
def test_route_event_conserves_volume_and_matches_server_table(grid):
    event = rain_event(grid, 42, 60, "normal")
    routed = route_event(grid, event)
    assert routed["generated_m3"] == pytest.approx(event["summary"]["runoff_volume_m3"], rel=1e-6)
    assert abs(routed["balance_error_pct"]) < 1e-6
    assert routed["exported_m3"] + routed["in_transit_m3"] == pytest.approx(routed["generated_m3"], rel=1e-9)
    peaks = np.array([q for _, q, _ in routed["hydrograph"]])
    assert peaks.max() > 0 and peaks[0] == 0
    assert np.all(routed["peak"] >= 0)


def test_regional_domain_covers_the_whole_zone_and_conserves_volume():
    grid = api._simulation_grid("zona")
    assert grid["dominio"] == "zona" and grid["cell_m"] == 30
    assert (grid["rows"], grid["columns"]) == (600, 600)
    assert grid["drain_min"] > 75  # recorrido D8 largo: el evento se prolonga hasta drenar la zona
    event = rain_event(grid, 42, 60, "normal")
    assert event["grid"]["dominio"] == "zona"
    assert event["summary"]["area_km2"] == pytest.approx(324, rel=0.01)
    assert any("GLO-30" in text for text in event["assumptions"])
    routed = route_event(grid, event)
    assert routed["generated_m3"] == pytest.approx(event["summary"]["runoff_volume_m3"], rel=1e-5)
    assert abs(routed["balance_error_pct"]) < 1e-6
    assert max(q for _, q, _ in routed["hydrograph"]) > 0
    mesh = client.get("/api/simulacion/malla")  # "zona" es el dominio por defecto
    assert mesh.status_code == 200 and len(mesh.content) == 12 * 600 * 600
    accumulation = np.frombuffer(mesh.content[8 * 360000:], "<f4")
    assert accumulation.max() > 100 * 30 ** 2  # el río principal acumula > 0.09 km²
    assert client.get("/api/simulacion/malla?dominio=otro").status_code == 422


def test_scale_is_logarithmic_monotonic_and_stable(grid):
    event = rain_event(grid, 42, 60, "normal")
    scale = runoff_scale(grid, event, "auto")
    assert scale["colores"] == RUNOFF_RAMP and len(scale["clases"]) == 6
    edges = [c["desde"] for c in scale["clases"]] + [scale["clases"][-1]["hasta"]]
    assert edges == sorted(edges) and edges[0] == scale["minimo"] and edges[-1] == scale["maximo"]
    ratios = np.diff(np.log10(edges))
    assert np.allclose(ratios, ratios[0])
    assert runoff_scale(grid, event, "auto") == scale  # determinista durante el evento
    assert runoff_scale(grid, event, "fija")["maximo"] == FIXED_SCALE_MAX_M3_S
    values = np.array([0.0, scale["minimo"], scale["maximo"], scale["maximo"] * 10])
    assert classify(values, scale).tolist() == [-1, 0, 5, 5]


# --- Instantánea y exportaciones --------------------------------------------------------------
@pytest.fixture(scope="module")
def exports():
    out = {}
    for fmt in ("xlsx", "pdf", "zip", "json"):
        response = client.post(f"/api/exportacion/{fmt}", json=payload())
        assert response.status_code == 200, response.text
        out[fmt] = response
    return out


def test_all_formats_share_the_scenario_id(exports):
    ids = {r.headers["x-escenario"] for r in exports.values()}
    assert len(ids) == 1
    scenario = ids.pop()
    assert scenario.startswith("HP-")
    pdf_text = "".join(page.extract_text() for page in PdfReader(io.BytesIO(exports["pdf"].content)).pages)
    assert scenario in pdf_text
    book = load_workbook(io.BytesIO(exports["xlsx"].content))
    assert any(row[1] == scenario for row in book["13 Trazabilidad"].iter_rows(values_only=True))
    assert json.loads(exports["json"].content)["meta"]["id"] == scenario


def test_workbook_structure_values_and_protection(exports):
    book = load_workbook(io.BytesIO(exports["xlsx"].content))
    assert book.sheetnames == [
        "00 Resumen", "01 Parámetros", "02 Coberturas", "03 Resultados", "04 Estaciones", "05 Thiessen", "06 Isoyetas",
        "07 Hidrograma", "08 Crecida NRCS", "09 HU ordenadas", "10 Escenarios", "11 Cuenca y DEM", "12 Validación",
        "13 Trazabilidad", "14 Simulación 3D", "15 Intensidad espacial"]
    for sheet in book:
        assert sheet.freeze_panes in ("A6", "A7"), sheet.title  # A7 si la hoja declara «no ejecutado»
        assert sheet["A1"].fill.fgColor.rgb.endswith("173B4D")
        assert sheet.page_setup.fitToWidth == 1
    for name in ("00 Resumen", "05 Thiessen", "07 Hidrograma", "08 Crecida NRCS", "10 Escenarios", "14 Simulación 3D",
                 "15 Intensidad espacial"):
        assert book[name]._charts, f"{name} sin gráfico"
    assert len(book["07 Hidrograma"]._charts) == 3
    # Números como números, ceros conservados y fórmulas de totales vivas.
    results = book["03 Resultados"]
    numbers = [c.value for row in results.iter_rows(min_row=6, max_row=25, min_col=3, max_col=4) for c in row
               if c.value is not None and not isinstance(c.value, str)]
    assert numbers and all(isinstance(v, (int, float)) for v in numbers)
    thiessen = book["05 Thiessen"]
    assert thiessen.auto_filter.ref.startswith("A5")
    assert any(isinstance(c.value, str) and c.value.startswith("=SUM(") for c in thiessen[9])
    stations = book["04 Estaciones"]
    ids = [stations.cell(r, 1).value for r in range(6, 9)]
    assert ids[0].startswith("'=")  # protección contra inyección de fórmulas
    assert [stations.cell(r, 4).value for r in range(6, 9)][2] == 0
    # Texto largo completo, sin recortes.
    subtitle = stations["A2"].value
    assert subtitle.endswith("FIN-DEL-TEXTO") and len(subtitle) > 300


def test_unexecuted_modules_are_declared(exports):
    body = payload(stations=[], catchment=None, simulation=None, scenarios=[])
    book = load_workbook(io.BytesIO(client.post("/api/exportacion/xlsx", json=body).content))
    for name in ("04 Estaciones", "05 Thiessen", "11 Cuenca y DEM", "14 Simulación 3D", "15 Intensidad espacial"):
        values = [c.value for row in book[name].iter_rows() for c in row]
        assert "No ejecutado" in values, name
    status = {row[0]: row[1] for row in book["00 Resumen"].iter_rows(min_row=1, values_only=True) if row[0]}
    assert status["Simulación 3D integrada"] == "no ejecutado"


def test_pdf_has_sections_page_numbers_and_no_clipping(exports):
    reader = PdfReader(io.BytesIO(exports["pdf"].content))
    pages = [page.extract_text() for page in reader.pages]
    text = " ".join(" ".join(pages).split())
    assert len(reader.pages) >= 8
    assert f"Página 1 de {len(reader.pages)}" in pages[0]
    for heading in ("3. Resumen ejecutivo", "13. Método racional", "14. Método del número de curva SCS-CN",
                    "19. Simulación 3D integrada", "27. Anexos"):
        assert heading in text
    assert "FIN-DEL-TEXTO" in text  # el texto largo de la fuente llega completo
    assert "####" not in text


def test_table_pdf_keeps_all_columns_and_full_text():
    response = client.post("/api/export/pdf", json={"title": "Tabla ancha", "rows": payload()["rows"]})
    assert response.status_code == 200
    text = " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages).split())
    for k in range(15):
        assert f"columna_{k:02d}" in text
    assert "FIN-DEL-TEXTO" in text


def test_zip_package_metadata_and_hashes(exports):
    archive = zipfile.ZipFile(io.BytesIO(exports["zip"].content))
    names = archive.namelist()
    root = names[0].split("/")[0]
    meta = json.loads(archive.read(f"{root}/metadata.json"))
    assert meta["modo"] == "completa"
    listed = {item["ruta"]: item for item in meta["archivos"]}
    for required in (f"{root}.xlsx", f"{root}.pdf", f"{root}.json", "espacial/caudal-pico.tif",
                     "espacial/intensidad-escorrentia.csv", "tablas/hidrograma.csv"):
        assert required in listed
    for path, item in listed.items():
        content = archive.read(f"{root}/{path}")
        assert hashlib.sha256(content).hexdigest() == item["sha256"]
    csv_text = archive.read(f"{root}/espacial/intensidad-escorrentia.csv").decode("utf-8-sig")
    assert csv_text.splitlines()[0].startswith("celda,fila,columna,x_EPSG9377_m")


def test_custom_export_only_selected_files_and_modules():
    body = payload(files=["xlsx"], modules=["parametros", "resultados"], simulation=None)
    archive = zipfile.ZipFile(io.BytesIO(client.post("/api/exportacion/zip", json=body).content))
    files = [n.split("/", 1)[1] for n in archive.namelist()]
    assert sorted(files) == sorted(["metadata.json", "LEEME.txt", files[[f.endswith(".xlsx") for f in files].index(True)]])
    meta = json.loads(archive.read(archive.namelist()[0].split("/")[0] + "/metadata.json"))
    assert meta["modo"] == "personalizada"
    assert meta["modulos"]["parametros"]["incluido"] and not meta["modulos"]["simulacion"]["incluido"]


def test_simulation_scale_endpoint():
    response = client.get("/api/simulacion/escala", params={"precipitacion_mm": 42, "duracion_min": 60, "modo": "fija"})
    assert response.status_code == 200
    assert response.json()["maximo"] == FIXED_SCALE_MAX_M3_S
