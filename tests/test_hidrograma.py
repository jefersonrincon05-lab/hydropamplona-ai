"""Hidrología de crecidas: Tc, hietograma de diseño, HU NRCS y convolución (casos a mano)."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.hydrograph import (
    NRCS_DIMENSIONLESS_UH, concentration_times, design_hyetograph, flood_hydrograph,
    rational_frequency_factor, unit_hydrograph,
)

client = TestClient(app)


def test_kirpich_a_mano():
    # L = 1000 m, H = 50 m → S = 0,05; Tc = 0,0195 · 1000^0,77 · 0,05^-0,385 = 12,61 min
    tc = concentration_times(1.0, 50)["methods"][0]
    assert tc["id"] == "kirpich"
    assert tc["tc_min"] == pytest.approx(0.0195 * 1000 ** 0.77 * 0.05 ** -0.385)
    assert tc["tc_min"] == pytest.approx(12.61, abs=0.01)


def test_temez_y_california_a_mano():
    result = {m["id"]: m["tc_min"] for m in concentration_times(2.0, 120)["methods"]}
    assert result["temez"] == pytest.approx(60 * 0.3 * (2.0 / 0.06 ** 0.25) ** 0.76)
    # California es Kirpich escrito con L y H: deben coincidir
    assert result["california"] == pytest.approx(result["kirpich"], rel=1e-3)


def test_retardo_nrcs_unidades():
    # L = 1 km = 3280,84 ft; CN 80 → S' = 2,5 in; Y = 5 %; Tc = lag/0,6
    tc = {m["id"]: m["tc_min"] for m in concentration_times(1.0, 50, curve_number=80)["methods"]}["nrcs_lag"]
    lag_h = 3280.84 ** 0.8 * 3.5 ** 0.7 / (1900 * 5 ** 0.5)
    assert tc == pytest.approx(60 * lag_h / 0.6)


def test_tabla_hu_adimensional_tiene_area_de_la_forma_nrcs():
    # El área de la tabla 16-1 vale ≈ 1,33 (en unidades de tp·qp), igual que el triángulo con tb = 2,67 tp
    area = np.trapezoid(NRCS_DIMENSIONLESS_UH[:, 1], NRCS_DIMENSIONLESS_UH[:, 0])
    assert area == pytest.approx(2.67 / 2, rel=0.01)


def test_hu_conserva_un_milimetro_y_respeta_el_pico():
    uh = unit_hydrograph(area_km2=2.0, tc_min=60, dt_min=5)
    assert sum(uh["ordinates_m3_s_mm"]) * 5 * 60 == pytest.approx(2.0 * 1000)
    assert 0.98 < uh["volume_scale"] < 1.02
    assert uh["tp_h"] == pytest.approx(5 / 120 + 0.6)
    assert max(uh["ordinates_m3_s_mm"]) == pytest.approx(0.208 * 2.0 / uh["tp_h"], rel=0.03)


def test_bloque_uniforme():
    storm = design_hyetograph(60, 10, total_mm=30)
    assert list(storm["rain_mm"]) == pytest.approx([5] * 6)


def test_bloques_alternos_reproducen_la_idf():
    idf = dict(k=1000, m=0.2, c=10, n=0.75, return_period_years=25)
    storm = design_hyetograph(60, 5, idf=idf)
    rain = storm["rain_mm"]
    depth_60 = 1000 * 25 ** 0.2 / (60 + 10) ** 0.75 * 60 / 60
    assert rain.sum() == pytest.approx(depth_60)
    peak = int(np.argmax(rain))
    assert peak == 6
    assert rain[peak] == pytest.approx(1000 * 25 ** 0.2 / 15 ** 0.75 * 5 / 60)
    assert all(np.diff(rain[:peak + 1]) >= 0) and all(np.diff(rain[peak:]) <= 0)


def test_convolucion_conserva_el_volumen_y_un_pulso_da_el_hu():
    flood = flood_hydrograph(rain_mm=np.array([40.0, 0, 0, 0]), dt_min=10, area_km2=1.0, curve_number=100, tc_min=30)
    # CN 100: todo escurre; el hidrograma es el HU escalado por 40 mm
    assert flood["runoff_mm"] == pytest.approx(40)
    assert flood["volume_m3"] == pytest.approx(40 * 1000, rel=1e-9)
    uh = unit_hydrograph(1.0, 30, 10)
    assert flood["peak_m3_s"] == pytest.approx(40 * max(uh["ordinates_m3_s_mm"]))


def test_factor_de_frecuencia_hec22():
    assert [rational_frequency_factor(t) for t in (2, 10, 25, 50, 100, 500)] == [1.0, 1.0, 1.1, 1.2, 1.25, 1.25]


BASE = dict(precipitation_mm=45, intensity_mm_h=45, duration_minutes=60, area_km2=0.6, runoff_coefficient=0.45,
            curve_number=75, concentration_minutes=30, impervious_pct=20, vegetation_pct=30)


def test_api_hidrograma_coincide_con_la_lamina_scs():
    body = client.post("/api/hidrograma", json=BASE).json()
    runoff = client.post("/api/runoff", json=BASE).json()
    assert body["flood"]["runoff_mm"] == pytest.approx(runoff["scs_cn"]["runoff_mm"], rel=1e-9)
    assert body["flood"]["volume_m3"] == pytest.approx(runoff["scs_cn"]["volume_m3"], rel=1e-9)
    assert body["dt_min"] <= 0.133 * 30 + 1e-9
    assert body["rational"]["peak_m3_s"] == pytest.approx(runoff["rational"]["peak_m3_s"])


def test_api_racional_con_idf_usa_la_intensidad_en_tc_y_cf():
    idf = dict(k=1000, m=0.2, c=10, n=0.75, return_period_years=50)
    body = client.post("/api/hidrograma", json={**BASE, "idf": idf}).json()["rational"]
    i_tc = 1000 * 50 ** 0.2 / (30 + 10) ** 0.75
    assert body["intensity_mm_h"] == pytest.approx(i_tc)
    assert body["peak_m3_s"] == pytest.approx(min(1, 0.465 * 1.2) * i_tc * 0.6 / 3.6)


@pytest.mark.parametrize("field, value", [("concentration_minutes", 0), ("duration_minutes", -5), ("dt_minutes", 0)])
def test_api_hidrograma_rechaza_valores_invalidos(field, value):
    assert client.post("/api/hidrograma", json={**BASE, field: value}).status_code == 422


def test_api_tiempo_concentracion():
    body = client.post("/api/tiempo-concentracion", json=dict(length_km=2.1, relief_m=180, curve_number=80)).json()
    assert len(body["methods"]) == 4 and body["min_min"] <= body["mean_min"] <= body["max_min"]
    assert client.post("/api/tiempo-concentracion", json=dict(length_km=-1, relief_m=10)).status_code == 422
