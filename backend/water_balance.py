"""Conservation diagnostics for explicit volumes over control volumes."""

import numpy as np

from .hydro_units import as_scalar, nonnegative_array

ABSOLUTE_TOLERANCE_M3 = 1e-9
RELATIVE_TOLERANCE = 1e-12


def water_balance(
    precipitation_m3,
    *,
    inflow_m3=0,
    infiltration_m3=0,
    evaporation_m3=0,
    outflow_m3=0,
    initial_storage_m3=0,
    final_storage_m3=0,
    other_losses_m3=0,
):
    """Check volume conservation for one control volume or elementwise arrays.

    Scalar terms apply to each array element. Supply initial and final storage
    at the same interval boundaries as the flux volumes. No term is adjusted
    to close the balance.
    """
    terms = {
        name: nonnegative_array(value, name)
        for name, value in {
            "precipitation_m3": precipitation_m3,
            "inflow_m3": inflow_m3,
            "infiltration_m3": infiltration_m3,
            "evaporation_m3": evaporation_m3,
            "outflow_m3": outflow_m3,
            "initial_storage_m3": initial_storage_m3,
            "final_storage_m3": final_storage_m3,
            "other_losses_m3": other_losses_m3,
        }.items()
    }
    try:
        terms = dict(zip(terms, np.broadcast_arrays(*terms.values()), strict=True))
    except ValueError as error:
        raise ValueError("Los volúmenes del balance deben tener formas compatibles.") from error

    with np.errstate(over="ignore", invalid="ignore"):
        delta = terms["final_storage_m3"] - terms["initial_storage_m3"]
        supplied = terms["precipitation_m3"] + terms["inflow_m3"] + np.maximum(-delta, 0)
        accounted = (
            terms["infiltration_m3"] + terms["evaporation_m3"] + terms["outflow_m3"]
            + terms["other_losses_m3"] + np.maximum(delta, 0)
        )
    if not np.isfinite(supplied).all() or not np.isfinite(accounted).all():
        raise ValueError("Los totales del balance exceden el rango numérico.")

    residual = supplied - accounted
    absolute_error = np.abs(residual)
    scale = np.maximum(supplied, accounted)
    relative_error = np.divide(absolute_error, scale, out=np.zeros_like(scale), where=scale > 0)
    tolerance = ABSOLUTE_TOLERANCE_M3 + RELATIVE_TOLERANCE * scale
    return {
        name: as_scalar(value)
        for name, value in (
            *terms.items(),
            ("storage_change_m3", delta),
            ("residual_m3", residual),
            ("absolute_error_m3", absolute_error),
            ("relative_error", relative_error),
            ("roundoff_tolerance_m3", tolerance),
            ("within_tolerance", absolute_error <= tolerance),
        )
    }
