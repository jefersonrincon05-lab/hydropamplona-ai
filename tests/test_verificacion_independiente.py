"""Verificación independiente de las ecuaciones implementadas.

Cada valor esperado se obtiene a mano o con una implementación separada de la
fórmula publicada, sin reutilizar el código de ``backend``. Las referencias y
la deducción de cada caso están en ``docs/ciencia/08-casos-de-prueba.md``.
"""

import math

import numpy as np
import pytest
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.transform import from_origin
from shapely.geometry import box, mapping

from backend.science import precipitation, runoff
from backend.terrain import analyze_dem, delineate_catchment, priority_flood_epsilon


# --- Fórmulas de referencia, escritas de forma independiente -----------------

def scs_cn_reference(p_mm, cn, ia_ratio=0.2):
    """USDA SCS (1986) TR-55, ecuaciones 2-1 a 2-4, en milímetros."""
    s = 25_400.0 / cn - 254.0
    ia = ia_ratio * s
    return 0.0 if p_mm <= ia else (p_mm - ia) ** 2 / (p_mm - ia + s)


def scs_cn_inches(p_in, cn):
    """La misma ecuación en pulgadas, S = 1000/CN − 10 (TR-55, ec. 2-4)."""
    s = 1000.0 / cn - 10.0
    ia = 0.2 * s
    return 0.0 if p_in <= ia else (p_in - ia) ** 2 / (p_in - ia + s)


def gauge(identifier, longitude, depth, latitude=0.0):
    return {"id": identifier, "longitude": longitude, "latitude": latitude, "precipitation_mm": depth}


def runoff_default(p_mm, i_mm_h=10.0, area_km2=1.0, c=0.5, cn=80.0, **kwargs):
    return runoff(p_mm, i_mm_h, area_km2, c, cn, **kwargs)


# --- Método racional ----------------------------------------------------------

def test_racional_constante_de_unidades():
    # Q = C·i·A/3.6: 1 mm/h sobre 1 km² con C = 1 equivale a 10⁶·10⁻³/3600 m³/s.
    result = runoff(10, 1, 1, 1.0, 80)["rational"]
    assert result["peak_m3_s"] == pytest.approx(1_000 / 3_600, rel=1e-12)
    assert result["peak_m3_s"] == pytest.approx(0.27778, abs=1e-5)


def test_racional_caso_calculado_a_mano():
    # C = 0,5; i = 50 mm/h; A = 0,5 km² → Q = 0,5·50·0,5/3,6 = 3,4722 m³/s.
    # Lámina C·P con P = 50 mm → 25 mm; volumen = 25 mm·0,5 km²·1000 = 12 500 m³.
    result = runoff(50, 50, 0.5, 0.5, 80)["rational"]
    assert result["peak_m3_s"] == pytest.approx(3.472222, rel=1e-6)
    assert result["runoff_mm"] == pytest.approx(25.0)
    assert result["volume_m3"] == pytest.approx(12_500.0)
    assert result["runoff_mm"] + result["losses_mm"] == pytest.approx(50.0)


def test_racional_marca_el_limite_de_80_ha():
    # HEC-22 (FHWA, 2024) y la Resolución 0330 de 2017 (art. 135) restringen el
    # método racional a áreas menores de 80 ha = 0,8 km².
    assert runoff(10, 10, 0.79, 0.5, 80)["rational"]["within_fhwa_recommended_area"] is True
    assert runoff(10, 10, 0.81, 0.5, 80)["rational"]["within_fhwa_recommended_area"] is False


# --- SCS-CN -------------------------------------------------------------------

@pytest.mark.parametrize("p_mm, cn", [(5, 60), (25, 70), (50, 75), (100, 80), (180, 90), (60, 98)])
def test_scs_cn_coincide_con_la_formula_tr55(p_mm, cn):
    assert runoff_default(p_mm, cn=cn)["scs_cn"]["runoff_mm"] == pytest.approx(
        scs_cn_reference(p_mm, cn), rel=1e-12, abs=1e-12
    )


def test_scs_cn_consistencia_si_y_unidades_inglesas():
    # P = 5 in = 127 mm, CN = 80: S = 2,5 in, Ia = 0,5 in, Q = 4,5²/7 = 2,8929 in.
    expected_in = 4.5 ** 2 / 7.0
    assert scs_cn_inches(5.0, 80) == pytest.approx(expected_in)
    result = runoff_default(127.0, cn=80)["scs_cn"]
    assert result["retention_mm"] == pytest.approx(63.5)
    assert result["initial_abstraction_mm"] == pytest.approx(12.7)
    assert result["runoff_mm"] == pytest.approx(expected_in * 25.4, rel=1e-12)


def test_scs_cn_casos_limite_y_balance_de_masa():
    # P ≤ Ia → Pe = 0. CN 70: S = 108,857 mm, Ia = 21,771 mm.
    below = runoff_default(20.0, cn=70)["scs_cn"]
    assert below["runoff_mm"] == 0.0
    assert below["initial_abstraction_used_mm"] == pytest.approx(20.0)
    # CN = 100 → S = 0 → toda la lluvia escurre.
    assert runoff_default(42.0, cn=100)["scs_cn"]["runoff_mm"] == pytest.approx(42.0)
    # P = Ia + Fa + Pe en todo el dominio.
    for p_mm in (0.0, 1.0, 12.7, 30.0, 250.0):
        r = runoff_default(p_mm, cn=80)["scs_cn"]
        total = r["initial_abstraction_used_mm"] + r["actual_retention_mm"] + r["runoff_mm"]
        assert total == pytest.approx(p_mm, abs=1e-9)


def test_scs_cn_retencion_tiende_a_s_con_lluvia_grande():
    # Fa/S → 1 cuando P → ∞ (hipótesis de proporcionalidad Fa/S = Pe/(P − Ia)).
    r = runoff_default(20_000.0, cn=75)["scs_cn"]
    assert r["actual_retention_mm"] / r["retention_mm"] == pytest.approx(1.0, abs=0.01)


def test_scs_cn_monotono_en_lluvia_y_numero_de_curva():
    depths = [runoff_default(p, cn=75)["scs_cn"]["runoff_mm"] for p in range(0, 301, 10)]
    assert all(b >= a for a, b in zip(depths, depths[1:]))
    by_cn = [runoff_default(80.0, cn=cn)["scs_cn"]["runoff_mm"] for cn in range(40, 101, 5)]
    assert all(b > a for a, b in zip(by_cn, by_cn[1:]))


def test_condicion_antecedente_swat():
    # Neitsch et al. (2011), ecuaciones 2:1.1.4 y 2:1.1.5, calculadas aparte.
    cn2 = 75.0
    cn1 = cn2 - 20 * (100 - cn2) / (100 - cn2 + math.exp(2.533 - 0.0636 * (100 - cn2)))
    cn3 = cn2 * math.exp(0.00673 * (100 - cn2))
    assert cn1 == pytest.approx(56.863, abs=1e-3)
    assert cn3 == pytest.approx(88.742, abs=1e-3)
    assert runoff_default(50, cn=cn2, moisture="dry")["scs_cn"]["adjusted_cn"] == pytest.approx(cn1)
    assert runoff_default(50, cn=cn2, moisture="wet")["scs_cn"]["adjusted_cn"] == pytest.approx(cn3)
    for cn in np.linspace(30, 100, 71):
        dry = runoff_default(50, cn=cn, moisture="dry")["scs_cn"]["adjusted_cn"]
        wet = runoff_default(50, cn=cn, moisture="wet")["scs_cn"]["adjusted_cn"]
        assert dry <= cn + 1e-12 <= wet + 2e-12 and wet <= 100 + 1e-9


def test_cn_compuesto_subestima_la_escorrentia_de_subareas():
    """Documenta la no linealidad del método, no un error de codificación.

    20 % impermeable (CN 98) y 80 % permeable (CN 70), P = 50 mm.
    CN ponderado 75,6 → Pe ≈ 9,77 mm. Subáreas: 0,2·44,28 + 0,8·5,81 ≈ 13,50 mm.
    La plataforma pondera CN (backend/app.py, surface_parameters). Ver hallazgo A-03.
    """
    weighted_cn = 0.2 * 98 + 0.8 * 70
    lumped = runoff_default(50.0, cn=weighted_cn)["scs_cn"]["runoff_mm"]
    distributed = 0.2 * scs_cn_reference(50.0, 98) + 0.8 * scs_cn_reference(50.0, 70)
    assert lumped == pytest.approx(9.77, abs=0.01)
    assert distributed == pytest.approx(13.50, abs=0.01)
    assert (distributed - lumped) / distributed > 0.25


# --- Hidrograma unitario SCS --------------------------------------------------

def test_factor_de_pico_scs_en_si():
    # 484 ft³/s por mi²·in para Tp en horas (NEH 630, cap. 16) → m³/s por km²·mm.
    factor_si = 484 * 0.3048 ** 3 / (2.589988110336 * 25.4)
    assert factor_si == pytest.approx(0.2083, abs=1e-4)


def test_pico_del_hidrograma_unitario_scs():
    # A = 10 km², D = 60 min, Tc = 120 min → Tp = D/2 + 0,6·Tc = 0,5 + 1,2 = 1,7 h.
    r = runoff_default(80.0, area_km2=10.0, cn=80, concentration_minutes=120, duration_minutes=60)["scs_cn"]
    pe = scs_cn_reference(80.0, 80)
    assert r["unit_hydrograph_peak_time_h"] == pytest.approx(1.7)
    assert r["peak_m3_s"] == pytest.approx(0.208 * 10.0 * pe / 1.7, rel=1e-12)


# --- Precipitación espacial ---------------------------------------------------

def test_lluvia_uniforme_coincide_en_los_tres_metodos():
    basin = mapping(box(-0.02, -0.01, 0.02, 0.01))
    stations = [gauge("A", -0.015, 33.0), gauge("B", 0.0, 33.0, 0.005), gauge("C", 0.012, 33.0, -0.004)]
    result = precipitation(basin, stations)
    for key in ("arithmetic_mm", "thiessen_mm", "isohyet_mm"):
        assert result[key] == pytest.approx(33.0, abs=1e-9)


def test_thiessen_pesos_dependen_solo_de_la_geometria():
    basin = mapping(box(-0.02, -0.01, 0.02, 0.01))
    first = precipitation(basin, [gauge("A", -0.01, 10), gauge("B", 0.01, 90)])
    second = precipitation(basin, [gauge("A", -0.01, 70), gauge("B", 0.01, 5)])
    weights = [row["weight"] for row in first["thiessen_areas"]]
    assert weights == pytest.approx([row["weight"] for row in second["thiessen_areas"]], abs=1e-12)
    assert weights == pytest.approx([0.5, 0.5], abs=2e-7)
    assert sum(weights) == pytest.approx(1.0, abs=1e-9)


def test_thiessen_estacion_exterior_lejana_no_aporta():
    basin = mapping(box(-0.01, -0.01, 0.01, 0.01))
    result = precipitation(basin, [gauge("A", 0.0, 20), gauge("LEJOS", 0.5, 500)])
    rows = {row["station_id"]: row for row in result["thiessen_areas"]}
    assert rows["LEJOS"]["weight"] == pytest.approx(0.0, abs=1e-12)
    assert result["thiessen_mm"] == pytest.approx(20.0, abs=1e-9)


def test_isoyetas_quedan_dentro_del_rango_observado():
    basin = mapping(box(-0.02, -0.01, 0.02, 0.01))
    stations = [gauge("A", -0.018, 12.0), gauge("B", 0.0, 47.0, 0.008), gauge("C", 0.015, 30.0, -0.006)]
    result = precipitation(basin, stations, band_width_mm=5)
    assert 12.0 <= result["isohyet_mm"] <= 47.0
    assert sum(row["weight"] for row in result["isohyet_areas"]) == pytest.approx(1.0, abs=1e-7)


# --- Terreno ------------------------------------------------------------------

CELL_M = 30.0
ORIGIN = (5_000_000.0, 2_000_000.0)


def geotiff(values):
    elevation = np.asarray(values, dtype=np.float32)
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff", height=elevation.shape[0], width=elevation.shape[1], count=1,
            dtype=elevation.dtype, crs="EPSG:9377", nodata=np.nan,
            transform=from_origin(*ORIGIN, CELL_M, CELL_M),
        ) as dataset:
            dataset.write(elevation, 1)
            dataset.set_band_unit(1, "m")
        return memory.read()


def cell_lonlat(row, column):
    x = ORIGIN[0] + (column + 0.5) * CELL_M
    y = ORIGIN[1] - (row + 0.5) * CELL_M
    return Transformer.from_crs(9377, 4326, always_xy=True).transform(x, y)


def test_pendiente_de_un_plano_inclinado():
    # z = 500 − 0,1·x → |∇z| = 0,1 → pendiente = atan(0,1) = 5,7106°.
    columns = np.arange(12)
    plane = np.tile(500 - 0.1 * CELL_M * columns, (8, 1))
    result = analyze_dem(geotiff(plane))
    assert result["mean_slope_deg"] == pytest.approx(math.degrees(math.atan(0.1)), abs=1e-4)


def test_valle_en_v_conserva_todas_las_celdas_en_la_salida():
    # Valle en V que drena al sur: toda celda llega a la salida, sin sumideros.
    rows, columns = 9, 9
    r, c = np.mgrid[0:rows, 0:columns]
    valley = 1_000 + 3.0 * np.abs(c - 4) + 1.0 * (rows - 1 - r)
    lon, lat = cell_lonlat(rows - 1, 4)
    result = delineate_catchment(geotiff(valley), lon, lat)
    # La fila del borde sur no tiene vecino aguas abajo dentro de la grilla, así
    # que su máximo descenso es lateral (3 m/30 m) hacia el cauce: drenan las 81.
    assert result["cells"] == rows * columns
    assert result["touches_dem_edge"] is True
    assert result["area_km2"] == pytest.approx(result["cells"] * CELL_M ** 2 / 1e6)


def test_depresion_espuria_no_debe_truncar_la_cuenca():
    # Plano que cae hacia el este con una depresión de 5 m en (2, 4). Con un DEM
    # acondicionado (Barnes et al., 2014) la fila 2 completa drena a (2, 9).
    plane = np.tile(100.0 - np.arange(10), (5, 1))
    plane[2, 4] -= 5.0
    lon, lat = cell_lonlat(2, 9)
    result = delineate_catchment(geotiff(plane), lon, lat)
    assert result["cells"] >= 10


# --- Acondicionamiento del DEM (A-01) -----------------------------------------

def planchon_darboux_reference(z):
    """Relleno de depresiones de Planchon y Darboux (2001) sin ε, por iteración simple.

    W = +∞ en el interior y W = Z en las celdas de salida (borde o vecinas de NoData);
    se repite W ← max(Z, min W de los 8 vecinos) hasta que no cambia. Es un algoritmo
    distinto del priority-flood y sirve como referencia independiente del nivel de relleno.
    """
    h, w = z.shape
    valid = np.isfinite(z)
    outlet = np.zeros_like(valid)
    for r in range(h):
        for c in range(w):
            if not valid[r, c]:
                continue
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    rr, cc = r + dr, c + dc
                    if not (0 <= rr < h and 0 <= cc < w) or not valid[rr, cc]:
                        outlet[r, c] = True
    filled = np.where(outlet, z, np.inf)
    filled[~valid] = np.nan
    changed = True
    while changed:
        changed = False
        for r in range(h):
            for c in range(w):
                if not valid[r, c] or outlet[r, c]:
                    continue
                lowest = min(
                    filled[r + dr, c + dc]
                    for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                    if (dr or dc) and valid[r + dr, c + dc]
                )
                value = max(z[r, c], lowest)
                if value < filled[r, c]:
                    filled[r, c] = value
                    changed = True
    return filled, outlet


def test_relleno_cuenco_calculado_a_mano():
    # Cuenco 5×5: anillo exterior a 10 m salvo un desborde a 7 m en (0, 2); interior a
    # 5 m con un fondo de 2 m en (2, 2). El relleno lleva las 9 celdas interiores a la
    # cota de desborde (7 m) más incrementos ε microscópicos; el anillo no cambia.
    z = np.full((5, 5), 10.0)
    z[1:4, 1:4] = 5.0
    z[2, 2] = 2.0
    z[0, 2] = 7.0
    filled = priority_flood_epsilon(z)
    interior = filled[1:4, 1:4]
    assert np.all(interior > 7.0) and np.all(interior < 7.0 + 1e-9)
    np.testing.assert_array_equal(filled[0], z[0])
    np.testing.assert_array_equal(filled[-1], z[-1])
    # Volumen de relleno: 8 celdas × 2 m + 1 celda × 5 m = 21 m de lámina por celda.
    assert float(np.sum(filled - z)) == pytest.approx(21.0, abs=1e-6)


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_relleno_coincide_con_referencia_independiente(seed):
    rng = np.random.default_rng(seed)
    z = rng.uniform(0, 20, size=(9, 11))
    z[rng.random(z.shape) < 0.08] = np.nan
    expected, outlet = planchon_darboux_reference(z)
    filled = priority_flood_epsilon(z)
    valid = np.isfinite(z)
    np.testing.assert_allclose(filled[valid], expected[valid], atol=1e-9)
    np.testing.assert_array_equal(filled[outlet], z[outlet])
    # Invariante: toda celda interior tiene un vecino (8) estrictamente más bajo.
    for r, c in zip(*np.nonzero(valid & ~outlet)):
        neighbors = filled[r - 1:r + 2, c - 1:c + 2]
        assert np.nanmin(neighbors) < filled[r, c]


def test_meseta_drena_hacia_su_unica_salida():
    # Meseta de 7×7 a 50 m rodeada de un borde a 60 m con una sola salida a 40 m en
    # (3, 0). Sin acondicionar, las celdas planas que no tocan la salida no tienen
    # dirección. Acondicionado, la meseta drena a la salida y el borde a 60 m drena
    # hacia la meseta (es más alto), así que llegan las 7×7 = 49 celdas.
    z = np.full((7, 7), 60.0)
    z[1:6, 1:6] = 50.0
    z[3, 0] = 40.0
    lon, lat = cell_lonlat(3, 0)
    raw = delineate_catchment(geotiff(z), lon, lat, condition=False)
    conditioned = delineate_catchment(geotiff(z), lon, lat)
    assert raw["cells"] < 25
    assert conditioned["cells"] == 49


def test_acumulacion_conserva_celdas_y_no_deja_sumideros_interiores():
    rng = np.random.default_rng(7)
    z = rng.uniform(0, 30, size=(15, 13))
    z[4:6, 6:9] = np.nan
    summary = analyze_dem(geotiff(z))
    raw = analyze_dem(geotiff(z), condition=False)
    valid = int(np.isfinite(z).sum())
    # Con 30 m de celda, el área máxima no puede superar el total de celdas válidas.
    assert summary["largest_contributing_area_km2"] <= valid * CELL_M ** 2 / 1e6 + 1e-12
    # Tras el relleno solo quedan salidas en el borde o junto a NoData.
    edge_or_nodata = 2 * 15 + 2 * 11 + 12  # borde (52) + anillo de 12 celdas alrededor del hueco 2×3
    assert summary["outlet_cells"] <= edge_or_nodata
    assert raw["outlet_cells"] > summary["outlet_cells"] or raw["outlet_cells"] == summary["outlet_cells"]
    assert summary["conditioning"]["conditioned"] is True
    assert raw["conditioning"]["conditioned"] is False


def test_quema_de_cauce_desvia_la_red_hacia_la_linea():
    # Plano inclinado hacia el sur (filas crecientes); sin cauces cada columna drena por
    # separado. Quemar 5 m una línea en diagonal hasta (9, 9) desvía hacia ella el flujo
    # de las celdas que cruza, y la cuenca en su extremo crece.
    from shapely import to_wkb
    from shapely.geometry import LineString

    z = np.tile((100.0 - np.arange(10))[:, None], (1, 10))
    points = [cell_lonlat(r, c) for r, c in ((0, 0), (9, 9))]
    stream = to_wkb(LineString(points))
    lon, lat = cell_lonlat(9, 9)
    plain = delineate_catchment(geotiff(z), lon, lat)
    burned = delineate_catchment(geotiff(z), lon, lat, streams_wkb=stream, burn_depth_m=5.0)
    assert plain["cells"] == 10  # la columna 9 completa
    assert burned["cells"] > plain["cells"]
    assert burned["conditioning"]["burned_cells"] >= 10
    assert burned["conditioning"]["burn_depth_m"] == 5.0


# --- Malla 3D y red D8 para la visualización --------------------------------

def test_promedio_de_bloques_calculado_a_mano():
    from backend.terrain import _block_mean

    z = np.array([[1.0, 3.0, 10.0], [5.0, np.nan, 20.0], [7.0, 9.0, np.nan]])
    # Bloques 2×2 con relleno NaN: (1+3+5)/3 = 3; (10+20)/2 = 15; (7+9)/2 = 8; vacío → NaN.
    result = _block_mean(z, 2)
    np.testing.assert_allclose(result, [[3.0, 15.0], [8.0, np.nan]])


def test_malla_3d_conserva_georreferencia_y_elevaciones():
    rows, columns = 6, 9
    plane = 2000.0 + 3.0 * np.arange(rows)[:, None] - 2.0 * np.arange(columns)[None, :]
    scene = analyze_dem(geotiff(plane))["scene"]
    assert (scene["rows"], scene["columns"]) == (rows, columns)
    a, b, c, d, e, f = scene["transform"]
    assert (a, b, c, d, e, f) == (CELL_M, 0, ORIGIN[0], 0, -CELL_M, ORIGIN[1])
    np.testing.assert_allclose(np.array(scene["elevation_m"]).reshape(rows, columns), plane)
    # El ajuste afín lon/lat → x/y devuelve los centros de celda a menos de 1 cm en 270 m.
    gx = scene["geo_to_grid"]
    for row, col in ((0, 0), (5, 8), (3, 4)):
        lon, lat = cell_lonlat(row, col)
        x = gx[0] * lon + gx[1] * lat + gx[2]
        y = gx[3] * lon + gx[4] * lat + gx[5]
        assert math.hypot(x - (ORIGIN[0] + (col + 0.5) * CELL_M), y - (ORIGIN[1] - (row + 0.5) * CELL_M)) < 0.01
    assert scene["geo_fit_max_error_m"] < 0.01


def test_red_d8_de_la_malla_une_celdas_vecinas_sobre_el_umbral():
    # Plano de 40×40 que cae hacia el este: la columna c acumula c+1 celdas de 900 m².
    plane = np.tile(1000.0 - np.arange(40), (40, 1))
    network = analyze_dem(geotiff(plane))["scene"]["network"]
    segments = np.array(network["segments_m"]).reshape(-1, 4)
    area = np.array(network["area_km2"])
    assert network["threshold_km2"] == pytest.approx(0.01)
    assert len(segments) == len(area) > 0
    assert np.all(area >= 0.01)
    # Umbral 0,01 km² = 11,1 celdas → columnas c ≥ 11 (12 celdas) hasta la 38 (la 39 es salida).
    assert len(segments) == 40 * (38 - 11 + 1)
    lengths = np.hypot(segments[:, 2] - segments[:, 0], segments[:, 3] - segments[:, 1])
    np.testing.assert_allclose(lengths, CELL_M)
