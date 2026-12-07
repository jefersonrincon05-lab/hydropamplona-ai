"""El servidor rechaza entradas negativas o incoherentes aunque la interfaz ya las filtre."""
import pytest
from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)

BASE = dict(
    precipitation_mm=45, intensity_mm_h=45, duration_minutes=60, area_km2=0.6, runoff_coefficient=0.45,
    curve_number=75, initial_abstraction_ratio=0.2, moisture="normal", concentration_minutes=30,
    impervious_pct=20, vegetation_pct=30,
)


def test_valores_base_validos():
    assert client.post("/api/runoff", json=BASE).status_code == 200


def test_cero_lluvia_es_valido_y_da_cero():
    body = client.post("/api/runoff", json={**BASE, "precipitation_mm": 0, "intensity_mm_h": 0}).json()
    assert body["rational"]["runoff_mm"] == 0
    assert body["scs_cn"]["runoff_mm"] == 0
    assert body["rational"]["peak_m3_s"] == 0


@pytest.mark.parametrize("field, value", [
    ("precipitation_mm", -1), ("intensity_mm_h", -0.1), ("area_km2", 0), ("area_km2", -2),
    ("duration_minutes", 0), ("concentration_minutes", 0), ("runoff_coefficient", 1.2),
    ("runoff_coefficient", -0.1), ("curve_number", 20), ("curve_number", 101),
    ("initial_abstraction_ratio", -0.05), ("impervious_pct", -5), ("vegetation_pct", 120),
])
def test_rechaza_valores_fuera_de_rango(field, value):
    assert client.post("/api/runoff", json={**BASE, field: value}).status_code == 422


def test_rechaza_coberturas_que_suman_mas_de_100():
    assert client.post("/api/runoff", json={**BASE, "impervious_pct": 70, "vegetation_pct": 40}).status_code == 422


@pytest.mark.parametrize("query", ["precipitacion_mm=-5", "precipitacion_mm=0", "duracion_min=0", "duracion_min=-10"])
def test_simulacion_rechaza_lluvia_o_duracion_no_positiva(query):
    assert client.get(f"/api/simulacion/lluvia?{query}").status_code == 422


@pytest.mark.parametrize("extra", [{"power": 0}, {"power": -1}, {"cell_size_m": 0}, {"band_width_mm": -2}])
def test_precipitacion_rechaza_parametros_no_positivos(extra):
    stations = [{"id": "A", "longitude": -72.65, "latitude": 7.37, "precipitation_mm": 10}]
    assert client.post("/api/precipitation", json={"stations": stations, **extra}).status_code == 422


def test_precipitacion_rechaza_lluvia_negativa_en_estacion():
    stations = [{"id": "A", "longitude": -72.65, "latitude": 7.37, "precipitation_mm": -3}]
    assert client.post("/api/precipitation", json={"stations": stations}).status_code == 422
