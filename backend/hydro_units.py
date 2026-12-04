"""Unit conversions and area weighting for the hydrologic engine."""

from math import fsum, isfinite

import numpy as np

MM_KM2_TO_M3 = 1_000.0
SECONDS_PER_HOUR = 3_600.0


def finite_number(value, label, *, minimum=0, maximum=None):
    """Read a scalar with an explicit inclusive range."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{label} debe ser un número finito.") from error
    if isinstance(value, (bool, np.bool_)) or not isfinite(number):
        raise ValueError(f"{label} debe ser un número finito.")
    if number < minimum or (maximum is not None and number > maximum):
        interval = f"entre {minimum} y {maximum}" if maximum is not None else f"al menos {minimum}"
        raise ValueError(f"{label} debe ser {interval}.")
    return number


def nonnegative_array(values, label):
    """Read finite, nonnegative scalar or array quantities in float64."""
    try:
        source = np.asarray(values)
        if source.dtype.kind in {"b", "c"}:
            raise ValueError
        array = np.asarray(source, dtype=np.float64)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{label} debe contener números reales.") from error
    if array.size == 0 or not np.isfinite(array).all() or np.any(array < 0):
        raise ValueError(f"{label} debe contener valores finitos y no negativos.")
    return array


def as_scalar(value):
    """Keep arrays for scientific callers and return native JSON scalars for zero-dimensional results."""
    array = np.asarray(value)
    return array.item() if array.ndim == 0 else array


def depth_to_volume_m3(depth_mm, area_km2):
    """Convert mm over km² to m³. Arrays may use NumPy broadcasting."""
    depth = nonnegative_array(depth_mm, "Lámina en mm")
    area = nonnegative_array(area_km2, "Área en km²")
    with np.errstate(over="ignore", invalid="ignore"):
        volume = depth * area * MM_KM2_TO_M3
    if not np.isfinite(volume).all():
        raise ValueError("El volumen excede el rango numérico.")
    return as_scalar(volume)


def volume_to_depth_mm(volume_m3, area_km2):
    """Convert m³ over strictly positive km² to an equivalent depth in mm."""
    volume = nonnegative_array(volume_m3, "Volumen en m³")
    area = nonnegative_array(area_km2, "Área en km²")
    if np.any(area == 0):
        raise ValueError("El área debe ser mayor que cero.")
    with np.errstate(over="ignore", invalid="ignore"):
        depth = volume / MM_KM2_TO_M3 / area
    if not np.isfinite(depth).all():
        raise ValueError("La lámina excede el rango numérico.")
    return as_scalar(depth)


def area_weighted_mean(values, areas):
    """Average a nonnegative property over disjoint supports in a common area unit."""
    quantities = nonnegative_array(values, "Valores")
    weights = nonnegative_array(areas, "Áreas")
    if quantities.ndim != 1 or quantities.shape != weights.shape:
        raise ValueError("Se requiere un valor por cada área de la serie.")
    maximum_area = weights.max()
    if maximum_area == 0:
        raise ValueError("El área total debe ser mayor que cero.")
    scaled_weights = weights / maximum_area
    area_total = fsum(scaled_weights)
    return fsum(quantities * (scaled_weights / area_total))
