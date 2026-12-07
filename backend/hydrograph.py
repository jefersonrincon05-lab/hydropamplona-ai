"""Herramientas de hidrología de crecidas para cuencas pequeñas.

Este módulo complementa, sin modificarlos, los cálculos de science.py y scs_cn.py:

* Tiempo de concentración por varias fórmulas empíricas (Kirpich, Témez, California Culverts
  Practice y retardo NRCS), para contrastar estimaciones en lugar de depender de una sola.
* Hietograma de diseño: bloque uniforme o bloques alternos a partir de una curva IDF que
  ingresa el usuario (i = K·T^m / (t + c)^n). No hay coeficientes IDF por defecto: deben
  venir de una estación IDEAM o de un estudio local.
* Hidrograma de crecida: exceso de lluvia SCS-CN por intervalo (scs_cn.scs_cn_event) convolucionado
  con el hidrograma unitario adimensional curvilíneo del NRCS (NEH 630, cap. 16, tabla 16-1).
* Factor de frecuencia del método racional para períodos de retorno mayores de 10 años (HEC-22).

Referencias: USDA-NRCS NEH 630 caps. 15 y 16; Kirpich (1940); Témez (1978); California
Highways and Public Works (1942); FHWA HEC-22 (2024).
"""
from __future__ import annotations

import math

import numpy as np

from .scs_cn import scs_cn_event

# NEH 630, cap. 16, tabla 16-1: hidrograma unitario adimensional (t/tp, q/qp).
NRCS_DIMENSIONLESS_UH = np.array([
    (0.0, 0.000), (0.1, 0.030), (0.2, 0.100), (0.3, 0.190), (0.4, 0.310), (0.5, 0.470),
    (0.6, 0.660), (0.7, 0.820), (0.8, 0.930), (0.9, 0.990), (1.0, 1.000), (1.1, 0.990),
    (1.2, 0.930), (1.3, 0.860), (1.4, 0.780), (1.5, 0.680), (1.6, 0.560), (1.7, 0.460),
    (1.8, 0.390), (1.9, 0.330), (2.0, 0.280), (2.2, 0.207), (2.4, 0.147), (2.6, 0.107),
    (2.8, 0.077), (3.0, 0.055), (3.2, 0.040), (3.4, 0.029), (3.6, 0.021), (3.8, 0.015),
    (4.0, 0.011), (4.5, 0.005), (5.0, 0.000),
])
PEAK_FACTOR_SI = 0.208  # m³/s por mm·km²/h; equivale a 484 en unidades inglesas.

# HEC-22: factor de ajuste de frecuencia Cf del método racional; C·Cf no debe superar 1.
RATIONAL_FREQUENCY_FACTORS = ((10, 1.0), (25, 1.1), (50, 1.2), (100, 1.25))


def _positive(value, label):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"{label} debe ser un número mayor que cero.")
    return number


def concentration_times(length_km: float, relief_m: float, *, curve_number: float | None = None) -> dict:
    """Tc en minutos por fórmulas empíricas a partir del cauce principal.

    length_km: longitud del cauce principal hasta la divisoria; relief_m: desnivel entre el punto
    más alejado del cauce y la salida. La pendiente media es S = H / L.
    """
    length = _positive(length_km, "La longitud del cauce")
    relief = _positive(relief_m, "El desnivel")
    slope = relief / (length * 1000)
    methods = [
        {
            "id": "kirpich", "name": "Kirpich (1940)",
            "tc_min": 0.0195 * (length * 1000) ** 0.77 * slope ** -0.385,
            "formula": "Tc = 0,0195 · L^0,77 · S^-0,385  (L en m)",
            "range": "Cuencas rurales pequeñas con cauce definido y pendientes de 3 a 10 %.",
        },
        {
            "id": "temez", "name": "Témez (1978)",
            "tc_min": 60 * 0.3 * (length / slope ** 0.25) ** 0.76,
            "formula": "Tc = 0,3 · (L / S^0,25)^0,76 h  (L en km)",
            "range": "Cuencas naturales de 1 a 3000 km²; muy usada en Colombia y España.",
        },
        {
            "id": "california", "name": "California Culverts Practice (1942)",
            "tc_min": 60 * (0.87075 * length ** 3 / relief) ** 0.385,
            "formula": "Tc = (0,87075 · L³ / H)^0,385 h  (L en km, H en m)",
            "range": "Cuencas de montaña pequeñas; es la forma de Kirpich con L y H.",
        },
    ]
    if curve_number is not None:
        cn = float(curve_number)
        if not 30 <= cn <= 100:
            raise ValueError("El número de curva debe estar entre 30 y 100.")
        if cn < 100:
            retention_in = 1000 / cn - 10
            lag_h = (length * 3280.84) ** 0.8 * (retention_in + 1) ** 0.7 / (1900 * (slope * 100) ** 0.5)
            methods.append({
                "id": "nrcs_lag", "name": "Retardo NRCS (NEH 630, cap. 15)",
                "tc_min": 60 * lag_h / 0.6,
                "formula": "Tc = L^0,8 · (S' + 1)^0,7 / (1140 · Y^0,5) h  (L en pies, S' = 1000/CN - 10, Y en %)",
                "range": "Cuencas menores de unos 8 km² con CN entre 50 y 95.",
            })
    values = np.array([method["tc_min"] for method in methods])
    return {
        "length_km": length, "relief_m": relief, "slope_m_m": slope,
        "methods": methods,
        "mean_min": float(values.mean()), "median_min": float(np.median(values)),
        "min_min": float(values.min()), "max_min": float(values.max()),
        "spread_pct": float((values.max() - values.min()) / values.mean() * 100),
    }


def idf_intensity(duration_min, return_period_years: float, k: float, m: float, c: float, n: float):
    """i [mm/h] = K · T^m / (t + c)^n, con t en minutos."""
    duration = np.asarray(duration_min, dtype=float)
    return k * return_period_years ** m / (duration + c) ** n


def design_hyetograph(duration_min: float, dt_min: float, *, total_mm: float | None = None,
                      idf: dict | None = None, peak_position: float = 0.5) -> dict:
    """Lluvia por intervalo: bloque uniforme o bloques alternos desde una IDF.

    Bloques alternos (Chow, Maidment y Mays, 1988, §14.4): la profundidad acumulada para cada
    duración k·Δt sale de la IDF; los incrementos se ordenan con el mayor en la posición del pico
    y los siguientes alternando a cada lado.
    """
    duration = _positive(duration_min, "La duración")
    dt = _positive(dt_min, "El intervalo de cálculo")
    steps = int(round(duration / dt))
    if steps < 1 or abs(steps * dt - duration) > 1e-6 * duration:
        raise ValueError("La duración debe ser un múltiplo entero del intervalo de cálculo.")
    if steps > 1440:
        raise ValueError("La tormenta admite hasta 1440 intervalos.")
    if idf is None:
        if total_mm is None or total_mm < 0:
            raise ValueError("Indica la precipitación total del bloque uniforme.")
        depths = np.full(steps, total_mm / steps)
        return {"mode": "uniforme", "dt_min": dt, "rain_mm": depths, "total_mm": float(depths.sum())}

    period = _positive(idf["return_period_years"], "El período de retorno")
    durations = dt * np.arange(1, steps + 1)
    intensity = idf_intensity(durations, period, idf["k"], idf["m"], idf["c"], idf["n"])
    cumulative = intensity * durations / 60
    increments = np.diff(np.concatenate(([0.0], cumulative)))
    if np.any(increments < -1e-9):
        raise ValueError("La curva IDF produce lluvia acumulada decreciente; revisa los coeficientes.")
    increments = np.maximum(increments, 0)
    order = np.argsort(increments)[::-1]
    peak = min(steps - 1, max(0, int(math.floor(peak_position * steps))))
    positions = [peak]
    left, right = peak - 1, peak + 1
    while len(positions) < steps:
        if right < steps:
            positions.append(right)
            right += 1
        if left >= 0 and len(positions) < steps:
            positions.append(left)
            left -= 1
    depths = np.empty(steps)
    depths[positions] = increments[order]
    return {
        "mode": "bloques_alternos", "dt_min": dt, "rain_mm": depths, "total_mm": float(depths.sum()),
        "idf": {**idf, "intensity_for_duration_mm_h": float(idf_intensity(duration, period, idf["k"], idf["m"], idf["c"], idf["n"]))},
    }


def unit_hydrograph(area_km2: float, tc_min: float, dt_min: float) -> dict:
    """Ordenadas del HU adimensional NRCS para una lámina de 1 mm de exceso en Δt.

    tlag = 0,6·Tc; tp = Δt/2 + tlag; qp = 0,208·A/tp. Las ordenadas se interpolan en la tabla
    16-1 y se escalan para que encierren exactamente 1 mm sobre el área (conservación de masa);
    el factor de escala se informa.
    """
    area = _positive(area_km2, "El área")
    tc = _positive(tc_min, "El tiempo de concentración")
    dt = _positive(dt_min, "El intervalo de cálculo")
    lag_h = 0.6 * tc / 60
    tp_h = dt / 120 + lag_h
    qp = PEAK_FACTOR_SI * area / tp_h
    t_h = np.arange(0, 5 * tp_h + dt / 60, dt / 60)
    ratio = np.interp(t_h / tp_h, NRCS_DIMENSIONLESS_UH[:, 0], NRCS_DIMENSIONLESS_UH[:, 1], right=0.0)
    ordinates = qp * ratio
    volume = ordinates.sum() * dt * 60
    target = area * 1000  # m³ de 1 mm sobre A km²
    scale = target / volume if volume > 0 else 1.0
    return {"tp_h": tp_h, "lag_h": lag_h, "qp_m3_s_mm": qp, "dt_min": dt,
            "ordinates_m3_s_mm": ordinates * scale, "volume_scale": scale}


def flood_hydrograph(*, rain_mm: np.ndarray, dt_min: float, area_km2: float, curve_number: float, tc_min: float,
                     moisture: str = "normal", initial_abstraction_ratio: float = 0.2) -> dict:
    """Hidrograma de escorrentía directa por convolución discreta Q_n = sum(Pe_k · U_(n-k+1))."""
    event = scs_cn_event(rain_mm, area_km2, curve_number, moisture=moisture,
                         initial_abstraction_ratio=initial_abstraction_ratio)
    excess = np.asarray(event["incremental_runoff_mm"], dtype=float)
    uh = unit_hydrograph(area_km2, tc_min, dt_min)
    flow = np.convolve(excess, uh["ordinates_m3_s_mm"])
    flow = np.concatenate(([0.0], flow))  # el caudal se reporta al final de cada intervalo
    times = np.arange(flow.size) * dt_min
    volume = float(flow.sum() * dt_min * 60)
    excess_volume = float(excess.sum() * area_km2 * 1000)
    peak_index = int(np.argmax(flow))
    recommended_dt = 0.133 * tc_min
    warnings = []
    if dt_min > 0.25 * uh["tp_h"] * 60:
        warnings.append(f"El intervalo de {dt_min:g} min es grande frente a tp = {uh['tp_h'] * 60:.1f} min; "
                        f"NEH 630 recomienda Δt cercano a 0,133·Tc = {recommended_dt:.1f} min.")
    if area_km2 > 2000:
        warnings.append("El hidrograma unitario NRCS de una sola cuenca no es adecuado para áreas tan grandes; divide en subcuencas.")
    return {
        "times_min": times, "flow_m3_s": flow,
        "rain_mm": np.asarray(rain_mm, dtype=float), "excess_mm": excess,
        "losses_mm": np.asarray(event["incremental_losses_mm"], dtype=float),
        "peak_m3_s": float(flow[peak_index]), "time_to_peak_min": float(times[peak_index]),
        "volume_m3": volume, "excess_volume_m3": excess_volume,
        "volume_error_pct": 0.0 if excess_volume == 0 else (volume - excess_volume) / excess_volume * 100,
        "runoff_mm": float(excess.sum()), "rain_total_mm": float(np.sum(rain_mm)),
        "unit_hydrograph": {key: (value.tolist() if isinstance(value, np.ndarray) else value) for key, value in uh.items()},
        "curve_number": event["curve_number"],
        "recommended_dt_min": recommended_dt,
        "warnings": warnings,
    }


def rational_frequency_factor(return_period_years: float) -> float:
    """Cf de HEC-22: 1,0 hasta 10 años; 1,1 (25); 1,2 (50); 1,25 (100). Se toma el escalón tabulado igual o superior."""
    period = _positive(return_period_years, "El período de retorno")
    for years, factor in RATIONAL_FREQUENCY_FACTORS:
        if period <= years:
            return factor
    return RATIONAL_FREQUENCY_FACTORS[-1][1]
