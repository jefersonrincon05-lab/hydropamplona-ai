"""Lluvia observada del IDEAM: control de calidad, Gumbel, ajuste IDF y endpoints."""
import importlib.util
import math
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend import ideam
from backend.app import app

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("procesar_ideam", ROOT / "scripts" / "procesar_ideam.py")
proc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proc)
client = TestClient(app)


def test_control_de_calidad_descarta_picos_y_sensor_atascado():
    start = datetime(2017, 5, 1)
    series = {start + timedelta(minutes=10 * k): 0.2 for k in range(100)}  # 100 intervalos con lluvia: atascado
    series[datetime(2017, 5, 3, 14)] = 80.0  # 480 mm/h: imposible
    series[datetime(2017, 5, 4, 15)] = 6.0
    series[datetime(2017, 5, 6, 15)] = 24.0  # ráfaga aislada con firma de error
    series[datetime(2017, 5, 6, 15, 10)] = 3.2
    clean, spikes, stuck = proc.quality_control(series)
    assert spikes == [datetime(2017, 5, 3, 14), datetime(2017, 5, 6, 15), datetime(2017, 5, 6, 15, 10)]
    assert [d.isoformat() for d in stuck] == ["2017-05-01"]
    assert clean == {datetime(2017, 5, 4, 15): 6.0}


def test_racha_anomala_de_dias_humedos_se_descarta():
    series = {}
    for day in range(6):  # seis días seguidos con 60 intervalos de 1 mm: racha anómala
        for k in range(60):
            series[datetime(2012, 12, 1 + day) + timedelta(minutes=10 * k)] = 1.0
    series[datetime(2012, 12, 20, 15)] = 12.0  # aguacero corto aislado bajo el umbral de ráfaga: se conserva
    clean, _, stuck = proc.quality_control(series)
    assert len(stuck) == 6 and list(clean) == [datetime(2012, 12, 20, 15)]


def test_paso_de_registro():
    assert proc.time_step({datetime(2019, 1, 1, 0, m): 0.1 for m in range(0, 60, 5)}) == 5
    assert proc.time_step({datetime(2019, 1, 1, 0, m): 0.1 for m in range(0, 60, 10)}) == 10


def test_gumbel_por_momentos_coincide_con_la_formula_de_chow():
    values = np.array([20.0, 25.0, 30.0, 35.0, 40.0])
    kt = -math.sqrt(6) / math.pi * (0.5772 + math.log(math.log(10 / 9)))
    assert proc.gumbel(values, 10) == pytest.approx(30 + kt * values.std(ddof=1))
    assert proc.gumbel(values, 2) < values.mean()  # la mediana de Gumbel queda bajo la media


def test_ajuste_idf_recupera_coeficientes_conocidos():
    k, m, c, n = 900.0, 0.18, 12.0, 0.78
    table = {d: {T: k * T ** m / (d + c) ** n for T in proc.PERIODS} for d in proc.DURATIONS}
    fit = proc.fit_idf(table)
    assert fit["c"] == pytest.approx(c, abs=0.5)
    assert fit["m"] == pytest.approx(m, abs=1e-3)
    assert fit["n"] == pytest.approx(n, abs=5e-3)
    assert fit["r2"] > 0.999


def test_maximos_anuales_en_ventanas_moviles():
    series = {datetime(2018, 3, 1, 10, 0): 5.0, datetime(2018, 3, 1, 10, 10): 7.0, datetime(2018, 3, 1, 10, 20): 1.0}
    maxima = proc.annual_maxima(series, [2018])[2018]
    assert maxima[10] == 7.0 and maxima[20] == 12.0 and maxima[30] == 13.0 and maxima[1440] == 13.0


@pytest.mark.skipif(ideam.summary() is None, reason="data/ideam/resumen.json no generado")
def test_resumen_y_evento_ideam():
    data = client.get("/api/ideam").json()
    assert "s54a-sgyg" in data["fuente"]
    assert all("hietograma_10min" not in event for event in data["eventos_universidad"])
    main = next(s for s in data["estaciones"] if s["codigo"] == "0016015120")
    # El sensor atascado de dic. 2012 – ene. 2013 no entra en los totales.
    assert "2012" not in main["total_anual_mm"] and "2013" not in main["total_anual_mm"]
    assert main["registros_descartados"]["periodo_dias_atascados"][1] == "2013-01-14"
    event = client.get("/api/ideam/evento").json()
    assert len(event["stations"]) >= 4
    assert event["stations"][0]["id"].endswith("[0016015120]")
    assert sum(v for _, v in event["hietograma_10min"]) == pytest.approx(event["stations"][0]["precipitation_mm"], abs=0.2)
    complete = {s["codigo"]: s["anios_completos"] for s in data["estaciones"]}
    year = int(event["fecha"][:4])
    for station in event["stations"]:
        code = station["id"][-11:-1]
        assert year in complete[code]
    assert client.get("/api/ideam/evento", params={"fecha": "1900-01-01"}).status_code == 404
