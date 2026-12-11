"""Simulación de lluvia-escorrentía de la cabecera y mejoras de la delimitación de cuencas."""
import io
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend import app as application
from backend.app import app
from backend.scs_cn import scs_cn_depths

client = TestClient(app)


@pytest.fixture(scope="module")
def grid():
    response = client.get("/api/simulacion/malla?dominio=cabecera")
    assert response.status_code == 200
    rows, columns = int(response.headers["X-Filas"]), int(response.headers["X-Columnas"])
    n = rows * columns
    content = response.content
    assert len(content) == 12 * n
    return {
        "rows": rows, "columns": columns,
        "downstream": np.frombuffer(content[:4 * n], "<i4"),
        "cn": np.frombuffer(content[4 * n:5 * n], "u1"),
        "velocity": np.frombuffer(content[5 * n:7 * n], "<u2") / 100,
        "impervious": np.frombuffer(content[7 * n:8 * n], "u1"),
        "accumulation": np.frombuffer(content[8 * n:], "<f4"),
    }


def test_grid_is_a_valid_d8_tree_with_bounded_parameters(grid):
    active = grid["cn"] > 0
    assert active.sum() > 50_000
    assert grid["cn"][active].min() >= 30 and grid["cn"][active].max() <= 100
    assert (grid["velocity"][active] >= 0.1).all() and (grid["velocity"][active] <= 4.0).all()
    assert grid["impervious"].max() <= 100
    downstream = grid["downstream"]
    n = downstream.size
    assert ((downstream >= -1) & (downstream < n)).all()
    # Cada receptor es vecino D8 de su celda.
    cells = np.flatnonzero(downstream >= 0)
    dr = np.abs(cells // grid["columns"] - downstream[cells] // grid["columns"])
    dc = np.abs(cells % grid["columns"] - downstream[cells] % grid["columns"])
    assert (dr <= 1).all() and (dc <= 1).all() and ((dr + dc) > 0).all()


def test_rain_table_reproduces_the_scientific_module(grid):
    event = client.get("/api/simulacion/lluvia?precipitacion_mm=60&duracion_min=60&dominio=cabecera").json()
    values = np.array(event["cn_values"], dtype=float)
    expected = scs_cn_depths(60.0, values)["runoff_mm"]
    assert np.allclose(event["cumulative_runoff_mm"][-1], expected, atol=1e-3)
    assert event["cumulative_rain_mm"][-1] == pytest.approx(60)
    # El volumen resumido es la suma de la lámina por celda.
    counts = np.array([(grid["cn"] == value).sum() for value in values])
    volume = float((np.array(event["cumulative_runoff_mm"][-1]) * counts).sum() / 1000 * event["grid"]["cell_m"] ** 2)
    assert event["summary"]["runoff_volume_m3"] == pytest.approx(volume, rel=1e-3)
    assert 0 < event["summary"]["runoff_coefficient"] < 1
    assert "no es un modelo hidráulico" in event["method"].lower()


def test_wetter_soil_produces_more_runoff():
    volumes = [client.get(f"/api/simulacion/lluvia?precipitacion_mm=30&humedad={state}").json()["summary"]["runoff_volume_m3"]
               for state in ("dry", "normal", "wet")]
    assert volumes[0] < volumes[1] < volumes[2]
    assert client.get("/api/simulacion/lluvia?precipitacion_mm=0").status_code == 422


def _routing_balance(grid, event, seconds):
    """Réplica en Python del tránsito del navegador (rainsim.ts) para comprobar la conservación."""
    cell = event["grid"]["cell_m"]
    active = np.flatnonzero(grid["cn"] > 0)
    target = grid["downstream"]
    columns = grid["columns"]
    diagonal = (target >= 0) & (np.arange(target.size) // columns != target // columns) & (np.arange(target.size) % columns != target % columns)
    length = np.where(diagonal, cell * np.sqrt(2), cell)
    residence = length / np.maximum(grid["velocity"], 0.05)
    dt = float(np.clip(residence[active].min(), 0.5, 5))
    fraction = np.minimum(1, dt / residence)
    lookup = {value: index for index, value in enumerate(event["cn_values"])}
    cn_index = np.array([lookup.get(value, -1) for value in grid["cn"]])
    times = np.array(event["times_min"]) * 60
    table = np.array(event["cumulative_runoff_mm"])
    storage = np.zeros(target.size)
    inflow = np.zeros(target.size)
    exported = generated = 0.0
    receives = (target >= 0) & (grid["cn"][np.maximum(target, 0)] > 0)
    for step in range(int(seconds / dt)):
        t0, t1 = step * dt, (step + 1) * dt
        increment = np.array([np.interp(t1, times, table[:, c]) - np.interp(t0, times, table[:, c]) for c in range(table.shape[1])]) / 1000 * cell**2
        local = np.where(cn_index >= 0, increment[cn_index], 0.0)
        local[grid["cn"] == 0] = 0
        generated += local.sum()
        volume = storage + inflow + local
        out = volume * fraction
        out[grid["cn"] == 0] = 0
        storage = volume - out
        nxt = np.zeros(target.size)
        np.add.at(nxt, target[receives & (grid["cn"] > 0)], out[receives & (grid["cn"] > 0)])
        exported += out[(~receives) & (grid["cn"] > 0)].sum()
        inflow = nxt
    transit = storage[grid["cn"] > 0].sum() + inflow.sum()
    return generated, exported, transit


def test_cascade_routing_conserves_volume(grid):
    event = client.get("/api/simulacion/lluvia?precipitacion_mm=40&duracion_min=15&dominio=cabecera").json()
    generated, exported, transit = _routing_balance(grid, event, 600)
    assert generated > 0 and exported > 0
    assert generated == pytest.approx(exported + transit, rel=1e-6)


def test_snapping_moves_the_outlet_to_the_drainage_line():
    point = "longitude=-72.650617&latitude=7.368944&fuente=cabecera"
    plain = client.post(f"/api/terrain/catchment?{point}").json()
    snapped = client.post(f"/api/terrain/catchment?{point}&ajuste_m=25").json()
    assert snapped["area_km2"] > 10 * plain["area_km2"]
    assert snapped["outlet"]["moved_to_higher_accumulation"] is True
    assert snapped["outlet"]["snap_distance_m"] <= 25 + 4 * 2 ** 0.5
    morphometry = snapped["morphometry"]
    assert morphometry["cota_minima_m"] < morphometry["cota_maxima_m"]
    assert morphometry["longitud_maxima_flujo_km"] > 0
    assert morphometry["coeficiente_compacidad_gravelius"] >= 1
    assert client.post(f"/api/terrain/catchment?{point}&ajuste_m=900").status_code == 422


def test_global_watershed_reference_is_parsed_without_network(monkeypatch):
    polygon = {"type": "Polygon", "coordinates": [[[-72.66, 7.36], [-72.63, 7.36], [-72.63, 7.39], [-72.66, 7.39], [-72.66, 7.36]]]}
    payload = json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": polygon, "properties": {}}]}).encode()

    class Answer(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    requested = []

    def fake_urlopen(request, timeout):
        requested.append(request.full_url)
        return Answer(payload)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    application._global_watershed.cache_clear()
    data = client.get("/api/terrain/catchment/global?longitude=-72.645&latitude=7.375").json()
    application._global_watershed.cache_clear()
    assert requested and "mghydro.com" in requested[0] and "precision=high" in requested[0]
    # 0,03° × 0,03° a 7,4° N ≈ 3,31 km × 3,32 km.
    assert data["area_km2"] == pytest.approx(11.0, rel=0.02)
    assert "MERIT" in data["source"]


def test_nasa_power_summary_is_served_with_its_caveats():
    data = client.get("/data/pamplona-nasa-power.json").json()
    precipitation = data["precipitacion"]
    assert len(precipitation["mensual_media_mm"]) == 12
    assert sum(precipitation["mensual_media_mm"]) == pytest.approx(precipitation["anual_media_mm"], rel=0.02)
    assert set(precipitation["maxima_por_duracion_y_año_mm"]) == {"1h", "3h", "6h", "24h"}
    assert any("IDF" in warning for warning in data["advertencias"])
    assert "NASA" in data["fuente"]


def test_frontend_does_not_use_tile_services_that_require_keys():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "MapPanel.tsx").read_text(encoding="utf-8")
    assert "cartocdn" not in source and "tile.openstreetmap.org" in source
