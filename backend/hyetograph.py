"""Hietograma sintético triangular (Yen y Chow, 1980).

Complementa, sin modificarlo, design_hyetograph de hydrograph.py. La lluvia total P cae durante Td con
intensidad que crece linealmente hasta el pico h = 2P/Td en ta = r·Td y decrece linealmente hasta cero
en Td. r es el coeficiente de avance de la tormenta (0 = pico al inicio, 1 = pico al final).

La lámina de cada intervalo es la integral exacta del triángulo en ese intervalo, de modo que la suma
de los bloques es P sin error de discretización:

    F(t) = P · t² / (ta · Td)                    para 0 ≤ t ≤ ta
    F(t) = P − P · (Td − t)² / ((Td − ta) · Td)  para ta < t ≤ Td

Referencias: Yen, B. C. y Chow, V. T. (1980). Design hyetographs for small drainage structures.
Journal of the Hydraulics Division, ASCE, 106(6), 1055-1076. Chow, V. T., Maidment, D. R. y Mays, L. W.
(1988). Applied Hydrology, McGraw-Hill, §14.4.
"""
from __future__ import annotations

import numpy as np


def triangular_cumulative(t, total_mm: float, duration_min: float, peak_position: float):
    """Lámina acumulada F(t) [mm] del hietograma triangular."""
    t = np.clip(np.asarray(t, dtype=float), 0.0, duration_min)
    ta = peak_position * duration_min
    result = np.empty_like(t)
    rising = t <= ta
    if ta > 0:
        result[rising] = total_mm * t[rising] ** 2 / (ta * duration_min)
    else:
        result[rising] = 0.0
    tb = duration_min - ta
    result[~rising] = total_mm - total_mm * (duration_min - t[~rising]) ** 2 / (tb * duration_min)
    return result


def triangular_hyetograph(duration_min: float, dt_min: float, *, total_mm: float, peak_position: float = 0.5) -> dict:
    """Bloques de lluvia [mm] por intervalo Δt del hietograma triangular de lámina total P."""
    if not (duration_min > 0 and dt_min > 0):
        raise ValueError("La duración y el intervalo deben ser mayores que cero.")
    if total_mm is None or total_mm < 0:
        raise ValueError("Indica la precipitación total del hietograma triangular.")
    if not 0 <= peak_position <= 1:
        raise ValueError("El coeficiente de avance r debe estar entre 0 y 1.")
    steps = int(round(duration_min / dt_min))
    if steps < 1 or abs(steps * dt_min - duration_min) > 1e-6 * duration_min:
        raise ValueError("La duración debe ser un múltiplo entero del intervalo de cálculo.")
    if steps > 1440:
        raise ValueError("La tormenta admite hasta 1440 intervalos.")
    edges = dt_min * np.arange(steps + 1)
    cumulative = triangular_cumulative(edges, total_mm, duration_min, peak_position)
    depths = np.maximum(np.diff(cumulative), 0.0)
    peak_intensity = 2 * total_mm / duration_min * 60  # mm/h
    return {
        "mode": "triangular", "dt_min": dt_min, "rain_mm": depths, "total_mm": float(depths.sum()),
        "triangular": {
            "peak_intensity_mm_h": peak_intensity, "time_to_peak_min": peak_position * duration_min,
            "recession_min": (1 - peak_position) * duration_min, "advance_coefficient": peak_position,
            "equation": "h = 2P/Td; ta = r·Td; tb = Td − ta",
            "reference": "Yen y Chow (1980); Chow, Maidment y Mays (1988), §14.4",
        },
    }
