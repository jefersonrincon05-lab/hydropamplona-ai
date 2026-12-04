"""Spatial comparison of event runoff depths over a common basin.

The rainfall field is uniform or derives from clipped gauge influence zones.
Each scenario scales the same relative rainfall pattern to its specified basin
mean. Land cover enters through a single effective C and CN per scenario.
This computation has no hydraulic routing, flood depth, timing or velocity.
"""

from collections.abc import Mapping
from math import fsum

from shapely import force_2d, union_all
from shapely.errors import ShapelyError
from shapely.geometry import shape
from shapely.ops import transform

from .hydro_units import finite_number, volume_to_depth_mm
from .science import (
    MAX_STATIONS,
    _feature_collection,
    _local_basin,
    _polygon_parts,
    runoff,
)
from .scs_cn import DEFAULT_INITIAL_ABSTRACTION_RATIO


METHODS = ("rational", "scs_cn")
SCOPE = (
    "Balance de láminas por zonas, sin tránsito hidráulico, calados, velocidad ni pronóstico de inundación."
)


def _zone_geometry(feature, basin, forward):
    if not isinstance(feature, Mapping) or feature.get("type") != "Feature":
        raise ValueError("Cada zona de lluvia debe ser un Feature GeoJSON.")
    try:
        geographic = force_2d(shape(feature.get("geometry")))
        if geographic.geom_type not in {"Polygon", "MultiPolygon"} or geographic.is_empty or not geographic.is_valid:
            raise ValueError("Las zonas de lluvia requieren polígonos o multipolígonos válidos.")
        west, south, east, north = geographic.bounds
        if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
            raise ValueError("Las zonas de lluvia deben usar coordenadas WGS84.")
        projected = transform(forward.transform, geographic)
        return union_all(_polygon_parts(basin.intersection(projected)))
    except (TypeError, AttributeError, IndexError, KeyError, ShapelyError) as error:
        raise ValueError("No se pudo interpretar una de las zonas de lluvia.") from error


def _rainfall_pattern(basin, forward, rainfall_zones):
    if rainfall_zones is None:
        return [basin], ["Cuenca"], [1.0], "uniform"
    if not isinstance(rainfall_zones, Mapping) or rainfall_zones.get("type") != "FeatureCollection":
        raise ValueError("Envía las zonas de lluvia como FeatureCollection de Thiessen.")
    features = rainfall_zones.get("features")
    if not isinstance(features, list) or not 1 <= len(features) <= MAX_STATIONS:
        raise ValueError(f"Envía entre 1 y {MAX_STATIONS} zonas de lluvia.")
    regions, labels, depths = [], [], []
    for index, feature in enumerate(features, start=1):
        region = _zone_geometry(feature, basin, forward)
        properties = feature.get("properties")
        if not isinstance(properties, Mapping):
            raise ValueError("Cada zona requiere precipitation_mm en properties.")
        depth = finite_number(properties.get("precipitation_mm"), "Precipitación de la zona", maximum=100_000)
        if not region.is_empty:
            regions.append(region)
            labels.append(str(properties.get("station_id") or f"Zona {index}"))
            depths.append(depth)
    covered = union_all(regions)
    # WGS84 exports undergo another pair of datum transforms on import.
    # Permit millimetre-scale boundary offsets without hiding missing zones.
    tolerance_m2 = min(basin.area * 0.01, max(basin.area * 1e-7, basin.length * 0.002))
    if not regions or basin.symmetric_difference(covered).area > tolerance_m2:
        raise ValueError("Las zonas de lluvia no cubren el límite por completo.")
    if fsum(region.area for region in regions) - covered.area > tolerance_m2:
        raise ValueError("Las zonas de lluvia se superponen.")
    maximum = max(depths, default=0)
    if maximum == 0:
        return [basin], ["Cuenca"], [1.0], "uniform"

    # Normalize before averaging so very small nonzero source values retain a
    # meaningful relative pattern. Zone areas are recalculated from geometry.
    relatives = [depth / maximum for depth in depths]
    area = fsum(region.area for region in regions)
    mean = fsum(relative * region.area / area for relative, region in zip(relatives, regions))
    return regions, labels, [relative / mean for relative in relatives], "thiessen"


def _zone_scenario(scenario, factor, area_km2):
    rain = finite_number(scenario.get("precipitation_mm"), "Precipitación del escenario", maximum=100_000) * factor
    if rain > 100_000:
        raise ValueError("La redistribución de lluvia supera 100 000 mm en una zona.")
    results = runoff(
        rain,
        scenario.get("intensity_mm_h"),
        area_km2,
        scenario.get("runoff_coefficient"),
        scenario.get("curve_number"),
        moisture=scenario.get("moisture", "normal"),
        initial_abstraction_ratio=scenario.get("initial_abstraction_ratio", DEFAULT_INITIAL_ABSTRACTION_RATIO),
    )
    return {"precipitation_mm": rain, **results}


def _summary(results, areas, covered_area):
    rain = fsum(row["precipitation_mm"] * area / covered_area for row, area in zip(results, areas))
    summary = {"precipitation_mm": rain}
    for method in METHODS:
        volume = fsum(row[method]["volume_m3"] for row in results)
        losses = fsum(row[method]["losses_mm"] * area / covered_area for row, area in zip(results, areas))
        summary[method] = {"runoff_mm": volume_to_depth_mm(volume, covered_area), "losses_mm": losses, "volume_m3": volume}
    return summary


def compare_runoff_map(
    basin: Mapping,
    baseline: Mapping,
    alternative: Mapping,
    *,
    rainfall_zones: Mapping | None = None,
) -> dict:
    """Compare runoff over uniform or fixed Thiessen rainfall pattern in WGS84.

    Both scenarios use the same boundary and area. Positive differences mean
    more runoff in the alternative. For totals, sum per-zone volumes and use
    the covered area to convert back to equivalent runoff depth.
    """
    if not isinstance(baseline, Mapping) or not isinstance(alternative, Mapping):
        raise ValueError("Se requieren los parámetros de ambos escenarios.")
    projected, forward, inverse, _ = _local_basin(basin)
    regions, labels, factors, spatial_model = _rainfall_pattern(projected, forward, rainfall_zones)
    areas = [region.area / 1_000_000 for region in regions]
    covered_area = fsum(areas)
    before = [_zone_scenario(baseline, factor, area) for factor, area in zip(factors, areas)]
    after = [_zone_scenario(alternative, factor, area) for factor, area in zip(factors, areas)]
    properties = []
    for zone_id, area, factor, base, next_scenario in zip(labels, areas, factors, before, after):
        row = {
            "zone_id": zone_id,
            "area_km2": area,
            "rainfall_pattern_factor": factor,
            "baseline_precipitation_mm": base["precipitation_mm"],
            "alternative_precipitation_mm": next_scenario["precipitation_mm"],
        }
        for method in METHODS:
            baseline_depth = base[method]["runoff_mm"]
            alternative_depth = next_scenario[method]["runoff_mm"]
            row[f"baseline_{method}_mm"] = baseline_depth
            row[f"alternative_{method}_mm"] = alternative_depth
            row[f"delta_{method}_mm"] = alternative_depth - baseline_depth
        properties.append(row)

    baseline_summary = _summary(before, areas, covered_area)
    alternative_summary = _summary(after, areas, covered_area)
    difference = {
        "precipitation_mm": alternative_summary["precipitation_mm"] - baseline_summary["precipitation_mm"]
    }
    for method in METHODS:
        difference[method] = {
            key: alternative_summary[method][key] - value for key, value in baseline_summary[method].items()
        }
    return {
        "map": _feature_collection(regions, properties, inverse),
        "area_km2": projected.area / 1_000_000,
        "covered_area_km2": covered_area,
        "spatial_model": spatial_model,
        "scope": SCOPE,
        "baseline": baseline_summary,
        "alternative": alternative_summary,
        "difference": difference,
    }
