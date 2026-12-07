"""Red de drenaje (Strahler/Horton) y morfometría extendida, con casos verificables a mano."""
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import shape

from backend.app import app
from backend.morphometry import (_equivalent_rectangle, _gravelius_class, _hypsometry, _strahler,
                                 default_threshold_km2, taylor_schwarz_slope)
from backend.terrain import delineate_catchment


def test_strahler_orders_and_tributary_rule():
    # Celdas 0..6 en una fila ficticia: 0→2, 1→2 (dos de orden 1 forman orden 2),
    # 2→4, 3→4 y 4→6, 5→6: un afluente de orden 1 que llega a un orden 2 no lo aumenta.
    down = np.array([2, 2, 4, 4, 6, 6, -1])
    accumulation = np.array([1, 1, 3, 1, 5, 1, 7])
    stream = np.ones(7, dtype=bool)
    cells, order, _ = _strahler(stream, down, accumulation)
    assert order.tolist() == [1, 1, 2, 1, 2, 1, 2]
    # Dos cauces de orden 2 que confluyen forman uno de orden 3.
    down = np.array([2, 2, 6, 5, 5, 6, -1])
    accumulation = np.array([1, 1, 3, 1, 1, 3, 7])
    _, order, _ = _strahler(np.ones(7, dtype=bool), down, accumulation)
    assert order.tolist() == [1, 1, 2, 1, 1, 2, 3]


def test_taylor_schwarz_uniform_and_concave():
    distance = np.linspace(0, 1000, 101)
    assert taylor_schwarz_slope(distance, 100 - 0.05 * distance) == pytest.approx(0.05)
    # Dos tramos (0,10 y 0,01): S = [2 / (1/√0,1 + 1/√0,01)]² = 0,0305.
    z = np.where(distance <= 500, 200 - 0.1 * distance, 150 - 0.01 * (distance - 500))
    assert taylor_schwarz_slope(distance, z, reaches=2) == pytest.approx((2 / (1 / math.sqrt(0.1) + 10)) ** 2)
    # Siempre menor o igual que la pendiente media en un perfil cóncavo.
    assert taylor_schwarz_slope(distance, z) < (z[0] - z[-1]) / 1000


def test_hypsometry_uniform_distribution():
    values = np.linspace(1000, 2000, 100_001)
    result = _hypsometry(values)
    assert result["integral_hipsometrica"] == pytest.approx(0.5, abs=1e-6)
    assert result["area_relativa_sobre"][10] == pytest.approx(0.5, abs=1e-3)
    assert result["etapa"].startswith("Madurez")
    assert sum(result["frecuencia_pct"]) == pytest.approx(100)


def test_equivalent_rectangle_preserves_area_and_perimeter():
    area, perimeter = 44.0, 33.0
    kc = 0.282 * perimeter / math.sqrt(area)
    long_side, short_side = _equivalent_rectangle(kc, area)
    assert long_side * short_side == pytest.approx(area, rel=2e-3)
    assert 2 * (long_side + short_side) == pytest.approx(perimeter, rel=2e-3)
    assert _equivalent_rectangle(1.05, area) == (None, None)
    assert _gravelius_class(1.1).startswith("Clase I")
    assert _gravelius_class(1.6).startswith("Clase III")


def test_default_threshold():
    assert default_threshold_km2(44, 900) == 0.1
    assert default_threshold_km2(1, 900) == pytest.approx(0.0225)  # 25 celdas de 30 m
    assert default_threshold_km2(0.5, 16) == pytest.approx(0.01)


def geotiff(values, cell=10.0):
    elevation = np.asarray(values, dtype=np.float32)
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", height=elevation.shape[0], width=elevation.shape[1], count=1,
                         dtype=elevation.dtype, crs="EPSG:9377", nodata=np.nan,
                         transform=from_origin(5_000_000, 2_000_000, cell, cell)) as dataset:
            dataset.write(elevation, 1)
            dataset.set_band_unit(1, "m")
        return memory.read()


def test_valley_network_and_consistency():
    # Valle en V de 41 × 21 celdas de 10 m que drena hacia la celda central inferior.
    rows, cols = np.mgrid[0:41, 0:21]
    dem = 100 + 2.0 * np.abs(cols - 10) + 1.0 * (40 - rows)
    x0, y0 = 5_000_000 + 105, 2_000_000 - 405
    from pyproj import Transformer
    lon, lat = Transformer.from_crs(9377, 4326, always_xy=True).transform(x0, y0)
    result = delineate_catchment(geotiff(dem), lon, lat, condition=False, stream_threshold_km2=0.003)
    m = result["morfometria"]
    assert result["cells"] == 41 * 21
    assert m["forma"]["area_km2"] == pytest.approx(41 * 21 * 100 / 1e6)
    drainage = m["drenaje"]
    rows_ = drainage["por_orden"]
    assert sum(r["numero"] for r in rows_) == drainage["numero_cauces"]
    assert sum(r["longitud_total_km"] for r in rows_) == pytest.approx(drainage["longitud_total_km"])
    assert drainage["densidad_drenaje_km_km2"] == pytest.approx(drainage["longitud_total_km"] / m["forma"]["area_km2"])
    assert drainage["orden_maximo"] >= 1
    assert all(f["properties"]["orden"] >= 1 for f in m["red"]["features"])
    channel = m["cauce_principal"]
    # El cauce central desciende 1 m cada 10 m; la cabecera puede estar en una esquina.
    assert 0.40 <= channel["longitud_km"] <= 0.47
    assert channel["cota_salida_m"] == pytest.approx(100)
    assert channel["pendiente_media_pct"] == pytest.approx(channel["desnivel_m"] / channel["longitud_km"] / 10)
    assert channel["sinuosidad"] >= 1
    assert m["relieve"]["relieve_m"] == pytest.approx(dem.max() - dem.min())
    kc = m["forma"]["coeficiente_compacidad"]
    assert kc == pytest.approx(0.282 * m["forma"]["perimetro_km"] / math.sqrt(m["forma"]["area_km2"]))
    assert m["forma"]["perimetro_km"] <= m["forma"]["perimetro_escalonado_km"]
    assert m["tiempo_concentracion"]["methods"][0]["id"] == "kirpich"


def test_pamplonita_endpoint():
    client = TestClient(app)
    response = client.get("/api/cuenca/pamplonita")
    assert response.status_code == 200
    data = response.json()
    m = data["morfometria"]
    assert 40 < data["area_km2"] < 50
    assert not data["touches_dem_edge"]
    assert m["drenaje"]["orden_maximo"] >= 3
    numbers = [r["numero"] for r in m["drenaje"]["por_orden"]]
    assert numbers == sorted(numbers, reverse=True)  # ley de números de Horton
    assert 3 <= m["drenaje"]["relacion_bifurcacion_media"] <= 6  # rango típico de Strahler
    assert len(m["red"]["features"]) == m["drenaje"]["numero_cauces"]
    assert m["drenaje"]["referencia_cartografica"]["longitud_km"] > 0
    assert shape(data["basin"]["geometry"]).is_valid
    assert client.get("/api/cuenca/pamplonita?umbral_km2=0").status_code == 422
    finer = client.get("/api/cuenca/pamplonita?umbral_km2=0.05").json()["morfometria"]["drenaje"]
    assert finer["densidad_drenaje_km_km2"] > m["drenaje"]["densidad_drenaje_km_km2"]
