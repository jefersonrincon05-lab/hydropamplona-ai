"""Verificación de extremo a extremo de los resultados que muestra la interfaz.

Cada caso se resuelve a mano con las ecuaciones documentadas en docs/ciencia y se compara con
la respuesta de /api/runoff. Estas pruebas no cambian ninguna ecuación: comprueban que lo que
llega a la pantalla y a los informes es coherente con ellas.
"""
import math

import pytest
from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def run(**overrides):
    body = dict(
        precipitation_mm=28, intensity_mm_h=28, duration_minutes=60, concentration_minutes=30,
        area_km2=0.5, runoff_coefficient=0.45, curve_number=75, moisture="normal",
        initial_abstraction_ratio=0.2, impervious_pct=0, vegetation_pct=0,
    )
    body.update(overrides)
    response = client.post("/api/runoff", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_racional_a_mano():
    # Q = C·i·A/3,6 = 0,45 · 28 · 0,5 / 3,6 = 1,75 m³/s
    result = run()["rational"]
    assert result["peak_m3_s"] == pytest.approx(0.45 * 28 * 0.5 / 3.6, rel=1e-12)
    assert result["peak_m3_s"] == pytest.approx(1.75, rel=1e-12)
    # Lámina C·P = 12,6 mm; volumen = 12,6 mm · 0,5 km² · 1000 = 6300 m³
    assert result["runoff_mm"] == pytest.approx(12.6)
    assert result["volume_m3"] == pytest.approx(6300)
    assert result["losses_mm"] == pytest.approx(15.4)


def test_scs_cn_a_mano():
    # CN 80, P 50 mm: S = 25400/80 − 254 = 63,5 mm; Ia = 12,7 mm; Q = 37,3²/(37,3 + 63,5) = 13,802 mm
    result = run(precipitation_mm=50, intensity_mm_h=50, curve_number=80)["scs_cn"]
    s = 25400 / 80 - 254
    q = (50 - 0.2 * s) ** 2 / (50 - 0.2 * s + s)
    assert s == pytest.approx(63.5)
    assert result["runoff_mm"] == pytest.approx(q, rel=1e-9)
    assert result["runoff_mm"] == pytest.approx(13.802, abs=1e-3)
    assert result["volume_m3"] == pytest.approx(q * 0.5 * 1000, rel=1e-9)


def test_lluvia_bajo_abstraccion_inicial_no_escurre():
    # CN 75: S = 84,67 mm, Ia = 16,93 mm > P = 15 mm → Q = 0
    result = run(precipitation_mm=15, intensity_mm_h=15)["scs_cn"]
    assert result["runoff_mm"] == 0
    assert result["peak_m3_s"] == 0


def test_ponderacion_de_coberturas_a_mano():
    # 30 % impermeable (C 0,9; CN 98), 40 % vegetación (C 0,2; CN 61), 30 % resto (C 0,45; CN 75)
    body = run(impervious_pct=30, vegetation_pct=40)
    composition = body["composition"]
    c = 0.3 * 0.9 + 0.4 * 0.2 + 0.3 * 0.45
    cn = 0.3 * 98 + 0.4 * 61 + 0.3 * 75
    assert composition["effective_coefficient"] == pytest.approx(c)
    assert composition["effective_curve_number"] == pytest.approx(cn)
    assert composition["remainder_pct"] == pytest.approx(30)
    assert body["rational"]["peak_m3_s"] == pytest.approx(c * 28 * 0.5 / 3.6)


def test_pico_y_tiempo_al_pico_del_hidrograma_nrcs():
    # tp = D/2 + 0,6·Tc = 0,5 h + 0,3 h = 0,8 h; Qp = 0,208 · A · Q / tp
    body = run(precipitation_mm=50, intensity_mm_h=50, curve_number=80)
    scs = body["scs_cn"]
    assert scs["unit_hydrograph_peak_time_h"] == pytest.approx(0.8)
    assert scs["peak_m3_s"] == pytest.approx(0.208 * 0.5 * scs["runoff_mm"] / 0.8)


@pytest.mark.parametrize("p, cn, area, tc, d", [(28, 75, 0.5, 30, 60), (80, 90, 3.2, 45, 120), (12, 98, 0.05, 8, 15)])
def test_hidrograma_triangular_conserva_el_volumen(p, cn, area, tc, d):
    """El triángulo que dibuja la interfaz (tb = 2,67·tp) encierra el mismo volumen que la lámina SCS-CN."""
    scs = run(precipitation_mm=p, intensity_mm_h=p * 60 / d, curve_number=cn, area_km2=area,
              concentration_minutes=tc, duration_minutes=d)["scs_cn"]
    triangle_m3 = 0.5 * scs["peak_m3_s"] * 2.67 * scs["unit_hydrograph_peak_time_h"] * 3600
    assert triangle_m3 == pytest.approx(scs["volume_m3"], rel=2e-3)


@pytest.mark.parametrize("method", ["rational", "scs_cn"])
def test_balance_de_volumen_cierra(method):
    body = run(impervious_pct=25, vegetation_pct=35, precipitation_mm=60, intensity_mm_h=60)
    result = body[method]
    rain_m3 = 60 * 0.5 * 1000
    assert result["volume_m3"] + result["losses_mm"] * 0.5 * 1000 == pytest.approx(rain_m3)
    assert result["runoff_mm"] + result["losses_mm"] == pytest.approx(60)
    assert 0 <= result["runoff_mm"] <= 60


def test_indicadores_derivados_de_la_interfaz():
    """Los valores que la interfaz deriva sin el servidor: P = i·D, L/s·ha, piscinas olímpicas."""
    body = run(intensity_mm_h=45, duration_minutes=40, precipitation_mm=45 * 40 / 60)
    peak = body["rational"]["peak_m3_s"]
    area_ha = 0.5 * 100
    assert 45 * 40 / 60 == pytest.approx(30)
    # Caudal específico: el racional da q = C·i/0,36 L/s·ha, independiente del área
    assert peak * 1000 / area_ha == pytest.approx(0.45 * 45 / 0.36)
    assert body["rational"]["volume_m3"] / 2500 == pytest.approx(0.45 * 30 * 500 / 2500)


def test_humedad_antecedente_cambia_en_el_sentido_correcto():
    dry, normal, wet = (run(moisture=m, precipitation_mm=50, intensity_mm_h=50)["scs_cn"]["runoff_mm"]
                        for m in ("dry", "normal", "wet"))
    assert dry < normal < wet


def test_resultados_finitos_en_los_extremos_de_los_campos():
    for overrides in (dict(precipitation_mm=0, intensity_mm_h=0), dict(area_km2=1e-6),
                      dict(curve_number=100), dict(curve_number=30), dict(runoff_coefficient=0),
                      dict(runoff_coefficient=1), dict(impervious_pct=100), dict(vegetation_pct=100),
                      dict(concentration_minutes=0.001, duration_minutes=0.001)):
        body = run(**overrides)
        for method in ("rational", "scs_cn"):
            for key in ("runoff_mm", "volume_m3", "peak_m3_s"):
                assert math.isfinite(body[method][key]) and body[method][key] >= 0, (overrides, method, key)
