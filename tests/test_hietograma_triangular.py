"""Hietograma sintético triangular (Yen y Chow, 1980) contra la solución analítica."""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import app
from backend.hyetograph import triangular_cumulative, triangular_hyetograph

client = TestClient(app)


@pytest.mark.parametrize("r", [0.0, 0.25, 0.375, 0.5, 1.0])
def test_blocks_sum_to_total_and_peak_at_ta(r):
    storm = triangular_hyetograph(60, 5, total_mm=40, peak_position=r)
    assert storm["total_mm"] == pytest.approx(40, abs=1e-9)
    assert (storm["rain_mm"] >= 0).all()
    assert storm["triangular"]["peak_intensity_mm_h"] == pytest.approx(2 * 40 / 60 * 60)
    assert storm["triangular"]["time_to_peak_min"] == pytest.approx(r * 60)
    # El bloque mayor contiene el pico ta (o lo toca por la izquierda).
    peak_block = int(np.argmax(storm["rain_mm"]))
    assert peak_block * 5 <= r * 60 + 5 + 1e-9 and (peak_block + 1) * 5 >= r * 60 - 5 - 1e-9


def test_cumulative_matches_hand_solution():
    # P = 40 mm, Td = 60 min, r = 0,5: F(30) = P/2; F(15) = 40·15²/(30·60) = 5 mm; F(45) = 40 − 40·15²/(30·60) = 35 mm.
    values = triangular_cumulative([0, 15, 30, 45, 60], 40, 60, 0.5)
    assert np.allclose(values, [0, 5, 20, 35, 40])


def test_api_uses_the_triangular_storm_and_conserves_volume():
    body = {"area_km2": 2.4, "precipitation_mm": 42, "intensity_mm_h": 42, "runoff_coefficient": 0.45, "curve_number": 78,
            "concentration_minutes": 35, "duration_minutes": 60, "impervious_pct": 38, "vegetation_pct": 30,
            "moisture": "normal", "peak_position": 0.375, "storm_shape": "triangular"}
    result = client.post("/api/hidrograma", json=body).json()
    assert result["storm"]["mode"] == "triangular"
    assert sum(result["storm"]["rain_mm"]) == pytest.approx(42, rel=1e-9)
    uniform = client.post("/api/hidrograma", json={**body, "storm_shape": "uniforme"}).json()
    # Misma lámina total, pico más alto con la lluvia concentrada en el triángulo.
    assert result["flood"]["runoff_mm"] == pytest.approx(uniform["flood"]["runoff_mm"], rel=1e-6)
    assert result["flood"]["peak_m3_s"] > uniform["flood"]["peak_m3_s"]
    assert client.post("/api/hidrograma", json={**body, "storm_shape": "otro"}).status_code == 422
