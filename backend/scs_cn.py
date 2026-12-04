"""Event excess from SCS/NRCS curve numbers, including incremental volumes.

The first input axis of an event is time. Its remaining axes are independent
cells or hydrologic units. This module computes excess at its source.
"""

import numpy as np

from .hydro_units import as_scalar, depth_to_volume_m3, finite_number, nonnegative_array
from .water_balance import water_balance

DEFAULT_INITIAL_ABSTRACTION_RATIO = 0.20
MAX_EVENT_RAIN_MM = 100_000.0


def _antecedent_cn(curve_number, moisture):
    # Empirical ARC functions in SWAT 2009 theoretical documentation §2:1.1.1.2.
    if moisture == "normal":
        return curve_number
    deficit = 100 - curve_number
    if moisture == "dry":
        return curve_number - 20 * deficit / (deficit + np.exp(2.533 - 0.0636 * deficit))
    if moisture == "wet":
        return curve_number * np.exp(0.00673 * deficit)
    raise ValueError("La humedad antecedente debe ser dry, normal o wet.")


def scs_cn_depths(
    cumulative_rainfall_mm,
    curve_number,
    *,
    moisture="normal",
    initial_abstraction_ratio=DEFAULT_INITIAL_ABSTRACTION_RATIO,
):
    """Return cumulative depth partitions for a single event.

    See USACE HEC-HMS Technical Reference Manual, SCS Curve Number Loss Model,
    and USDA NRCS NEH 630, Estimation of Direct Runoff from Storm Rainfall.
    Initial abstraction and retention are conceptual losses in this method.
    """
    rain = nonnegative_array(cumulative_rainfall_mm, "Precipitación acumulada")
    if np.any(rain > MAX_EVENT_RAIN_MM):
        raise ValueError(f"La precipitación acumulada supera {MAX_EVENT_RAIN_MM:g} mm.")
    cn = nonnegative_array(curve_number, "Número de curva")
    if np.any((cn < 30) | (cn > 100)):
        raise ValueError("El número de curva de entrada debe estar entre 30 y 100.")
    ratio = finite_number(initial_abstraction_ratio, "Relación de abstracción inicial", maximum=1)

    adjusted_cn = _antecedent_cn(cn, moisture)
    retention = 254 * (100 - adjusted_cn) / adjusted_cn
    abstraction = ratio * retention
    abstraction_used = np.minimum(rain, abstraction)
    available = rain - abstraction_used
    denominator = available + retention
    fraction = np.divide(available, denominator, out=np.zeros_like(available), where=denominator > 0)
    runoff_depth = available * fraction
    # Independently evaluate F = S·(P−Ia)/(P−Ia+S).
    actual_retention = retention * fraction
    return {
        "input_cn": as_scalar(cn),
        "adjusted_cn": as_scalar(adjusted_cn),
        "retention_mm": as_scalar(retention),
        "initial_abstraction_ratio": ratio,
        "initial_abstraction_mm": as_scalar(abstraction),
        "initial_abstraction_used_mm": as_scalar(abstraction_used),
        "actual_retention_mm": as_scalar(actual_retention),
        "runoff_mm": as_scalar(runoff_depth),
        "losses_mm": as_scalar(abstraction_used + actual_retention),
    }


def _incremental_depths(rain, prior_rain, abstraction, retention):
    """Evaluate the algebraic differences of the cumulative depth equations.

    Subtracting nearly equal cumulative floats can give negative losses after
    a tiny rain increment. Use ΔF = ΔW S/(W0+S) S/(W1+S), where W = (P−Ia)₊.
    For ΔPe, expand 1 minus the two retention fractions without cancellation.
    """
    first_loss = np.minimum(rain, np.maximum(abstraction - prior_rain, 0))
    increment = rain - first_loss
    before = np.maximum(prior_rain - abstraction, 0)
    after = before + increment
    before_total, after_total = before + retention, after + retention
    possible_before = before_total > 0
    possible_after = after_total > 0
    retained_before = np.divide(retention, before_total, out=np.zeros_like(before), where=possible_before)
    retained_after = np.divide(retention, after_total, out=np.zeros_like(after), where=possible_after)
    excess_before = np.divide(before, before_total, out=np.ones_like(before), where=possible_before)
    excess_after = np.divide(after, after_total, out=np.ones_like(after), where=possible_after)
    return (
        increment * (excess_before + retained_before * excess_after),
        first_loss + increment * retained_before * retained_after,
    )


def scs_cn_event(
    rainfall_mm_by_interval,
    area_km2,
    curve_number,
    *,
    moisture="normal",
    initial_abstraction_ratio=DEFAULT_INITIAL_ABSTRACTION_RATIO,
):
    """Find interval increments and evaluate their water balance for one storm."""
    rain = nonnegative_array(rainfall_mm_by_interval, "Precipitación por intervalo")
    if rain.ndim == 0:
        raise ValueError("Se requiere una serie de intervalos de lluvia.")
    if np.any(rain > MAX_EVENT_RAIN_MM):
        raise ValueError(f"La precipitación de un intervalo supera {MAX_EVENT_RAIN_MM:g} mm.")
    input_area = nonnegative_array(area_km2, "Área en km²")
    input_cn = nonnegative_array(curve_number, "Número de curva")
    try:
        area = np.broadcast_to(input_area, rain.shape[1:])
        cn = np.broadcast_to(input_cn, rain.shape[1:])
    except ValueError as error:
        raise ValueError("El área y el CN deben corresponder a la forma espacial de la lluvia.") from error
    if np.any(area <= 0):
        raise ValueError("Cada área debe ser mayor que cero.")

    accumulated_rain = np.cumsum(rain, axis=0)
    depths = scs_cn_depths(
        accumulated_rain, cn, moisture=moisture, initial_abstraction_ratio=initial_abstraction_ratio,
    )
    accumulated_excess = depths["runoff_mm"]
    prior_rain = np.concatenate((np.zeros_like(rain[:1]), accumulated_rain[:-1]), axis=0)
    incremental_excess, incremental_losses = _incremental_depths(
        rain, prior_rain, depths["initial_abstraction_mm"], depths["retention_mm"],
    )
    rain_volume = depth_to_volume_m3(rain, area)
    excess_volume = depth_to_volume_m3(incremental_excess, area)
    loss_volume = depth_to_volume_m3(incremental_losses, area)
    interval_balance = water_balance(rain_volume, outflow_m3=excess_volume, other_losses_m3=loss_volume)
    total_balance = water_balance(
        np.sum(rain_volume), outflow_m3=np.sum(excess_volume), other_losses_m3=np.sum(loss_volume),
    )
    if not np.all(interval_balance["within_tolerance"]) or not total_balance["within_tolerance"]:
        error = max(np.max(interval_balance["absolute_error_m3"]), total_balance["absolute_error_m3"])
        raise ValueError(f"El balance del evento SCS-CN excedió la tolerancia. Residuo absoluto máximo: {error:.9g} m³.")
    return {
        "area_km2": as_scalar(area),
        "moisture": moisture,
        "rainfall_mm_by_interval": rain,
        "cumulative_rainfall_mm": accumulated_rain,
        "cumulative_runoff_mm": accumulated_excess,
        "incremental_runoff_mm": incremental_excess,
        "incremental_losses_mm": incremental_losses,
        "incremental_runoff_m3": excess_volume,
        "cumulative_runoff_m3": depth_to_volume_m3(accumulated_excess, area),
        "max_incremental_closure_error_mm": float(
            np.max(np.abs(np.cumsum(incremental_excess, axis=0) - accumulated_excess))
        ),
        "curve_number": {
            key: depths[key] for key in (
                "input_cn", "adjusted_cn", "retention_mm", "initial_abstraction_ratio", "initial_abstraction_mm",
            )
        },
        "cumulative_initial_abstraction_used_mm": depths["initial_abstraction_used_mm"],
        "cumulative_actual_retention_mm": depths["actual_retention_mm"],
        "interval_balance": interval_balance,
        "total_balance": total_balance,
    }
