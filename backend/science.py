"""Event precipitation and rainfall–runoff calculations with explicit units.

Spatial inputs and outputs follow RFC 7946 (WGS84 longitude, latitude).
An ellipsoidal Lambert azimuthal equal-area projection centered on each
basin supplies the planar areas and local distances used by the methods.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from math import ceil, fsum, hypot, isfinite
from statistics import fmean

import numpy as np
from pyproj import CRS, Transformer
from shapely import force_2d, line_merge, orient_polygons, segmentize, union_all
from shapely.errors import ShapelyError
from shapely.geometry import LineString, Polygon, mapping, shape
from shapely.ops import transform

from .hydro_units import SECONDS_PER_HOUR, depth_to_volume_m3, finite_number as _number
from .scs_cn import DEFAULT_INITIAL_ABSTRACTION_RATIO, scs_cn_depths
from .water_balance import water_balance


MAX_STATIONS = 150
MAX_GRID_CELLS = 16_000
MAX_BANDS = 30
# Snap at one micrometre to join interpolated triangles sharing a boundary.
GEOMETRY_PRECISION_M = 1e-6


def _local_basin(basin):
    if not isinstance(basin, Mapping):
        raise ValueError("El límite debe ser un objeto GeoJSON.")
    geometry = basin.get("geometry") if basin.get("type") == "Feature" else basin
    try:
        geographic = force_2d(shape(geometry))
    except (TypeError, ValueError, KeyError, AttributeError, IndexError, ShapelyError) as error:
        raise ValueError("No se pudo interpretar el límite GeoJSON.") from error
    if geographic.geom_type not in {"Polygon", "MultiPolygon"} or geographic.is_empty or not geographic.is_valid:
        raise ValueError("El límite debe ser un polígono o multipolígono GeoJSON válido.")
    min_x, min_y, max_x, max_y = geographic.bounds
    if not (-180 <= min_x <= max_x <= 180 and -90 <= min_y <= max_y <= 90):
        raise ValueError("El límite debe usar coordenadas WGS84 en grados de longitud y latitud.")
    if max_x - min_x > 10 or max_y - min_y > 10:
        raise ValueError("El análisis local admite límites de hasta 10° por eje.")
    center = geographic.centroid
    local = CRS.from_proj4(
        f"+proj=laea +lat_0={center.y:.10f} +lon_0={center.x:.10f} +datum=WGS84 +units=m +no_defs"
    )
    forward = Transformer.from_crs("EPSG:4326", local, always_xy=True)
    inverse = Transformer.from_crs(local, "EPSG:4326", always_xy=True)
    projected = transform(forward.transform, segmentize(geographic, 0.01))
    if not projected.is_valid or projected.area <= 0:
        raise ValueError("El límite no conserva una superficie válida en la proyección local.")
    return projected, forward, inverse, local.to_string()


def _station_arrays(stations, forward):
    if not 1 <= len(stations) <= MAX_STATIONS:
        raise ValueError(f"Carga entre 1 y {MAX_STATIONS} estaciones con datos del mismo evento.")
    labels, depths, coordinates = [], [], []
    for station in stations:
        if not isinstance(station, Mapping):
            raise ValueError("Cada estación debe incluir id, longitude, latitude y precipitation_mm.")
        label = str(station.get("id") or "").strip()
        if not label:
            raise ValueError("Cada estación requiere un identificador.")
        longitude = _number(station.get("longitude"), "Longitud", minimum=-180, maximum=180)
        latitude = _number(station.get("latitude"), "Latitud", minimum=-90, maximum=90)
        x, y = forward.transform(longitude, latitude)
        if not isfinite(x) or not isfinite(y):
            raise ValueError(f"La estación {label} queda fuera de la proyección local.")
        labels.append(label)
        depths.append(_number(station.get("precipitation_mm"), "Precipitación", maximum=100_000))
        coordinates.append((x, y))
    if len(set(labels)) != len(labels):
        raise ValueError("Los identificadores de estación deben ser únicos.")
    for index, (x, y) in enumerate(coordinates):
        if any(hypot(x - other_x, y - other_y) < 1e-4 for other_x, other_y in coordinates[:index]):
            raise ValueError("Las estaciones coincidentes deben consolidarse antes de interpolar.")
    return labels, np.asarray(depths), coordinates


def _polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry] if geometry.area > 0 else []
    if geometry.geom_type in {"MultiPolygon", "GeometryCollection"}:
        return [part for member in geometry.geoms for part in _polygon_parts(member)]
    return []


def _line_parts(geometry):
    if geometry.geom_type in {"LineString", "LinearRing"}:
        return [LineString(geometry.coords)] if geometry.length > 0 else []
    if geometry.geom_type in {"MultiLineString", "GeometryCollection"}:
        return [part for member in geometry.geoms for part in _line_parts(member)]
    return []


def _clip_halfplane(vertices, left_station, right_station):
    """Clip a rectangle to the side of the perpendicular bisector nearer left_station."""
    x0, y0 = left_station
    x1, y1 = right_station
    delta_x, delta_y = x1 - x0, y1 - y0
    middle_x, middle_y = x0 + delta_x / 2, y0 + delta_y / 2
    clipped = []
    previous = vertices[-1]
    previous_value = (previous[0] - middle_x) * delta_x + (previous[1] - middle_y) * delta_y
    for current in vertices:
        current_value = (current[0] - middle_x) * delta_x + (current[1] - middle_y) * delta_y
        if (previous_value <= 0) != (current_value <= 0):
            fraction = previous_value / (previous_value - current_value)
            clipped.append(
                (previous[0] + fraction * (current[0] - previous[0]),
                 previous[1] + fraction * (current[1] - previous[1]))
            )
        if current_value <= 0:
            clipped.append(current)
        previous, previous_value = current, current_value
    return clipped


def _validate_partition(basin, pieces, name):
    merged = union_all(pieces)
    tolerance_m2 = min(basin.area * 1e-4, max(basin.area * 1e-7, basin.length * GEOMETRY_PRECISION_M * 4))
    difference = basin.symmetric_difference(merged).area
    sum_of_areas = fsum(piece.area for piece in pieces)
    sum_minus_union = sum_of_areas - merged.area
    if merged.is_empty or difference > tolerance_m2:
        raise ValueError(f"Las áreas de {name} no cubren el límite por completo.")
    if sum_minus_union > tolerance_m2:
        raise ValueError(f"Las áreas de {name} se superponen.")
    return {
        "union_area_km2": merged.area / 1_000_000,
        "area_sum_km2": sum_of_areas / 1_000_000,
        "symmetric_difference_km2": difference / 1_000_000,
        "sum_minus_union_km2": sum_minus_union / 1_000_000,
        "tolerance_km2": tolerance_m2 / 1_000_000,
    }


def _thiessen(basin, labels, depths, coordinates):
    """Construct Voronoi cells by intersecting perpendicular-bisector half-planes.

    This handles one or two gauges, collinear gauges and exterior stations.
    Thiessen (1911), Precipitation Averages for Large Areas, Monthly Weather Review.
    """
    min_x, min_y, max_x, max_y = basin.bounds
    rectangle = [(min_x, min_y), (max_x, min_y), (max_x, max_y), (min_x, max_y)]
    pieces, properties = [], []
    for index, station in enumerate(coordinates):
        cell = rectangle
        for other_index, other in enumerate(coordinates):
            if index != other_index:
                cell = _clip_halfplane(cell, station, other)
            if len(cell) < 3:
                break
        polygon = Polygon(cell) if len(cell) >= 3 else Polygon()
        region = union_all(_polygon_parts(basin.intersection(polygon))) if polygon.area > 0 else Polygon()
        weight = region.area / basin.area
        properties.append({
            "station_id": labels[index],
            "precipitation_mm": float(depths[index]),
            "area_km2": region.area / 1_000_000,
            "weight": weight,
            "contribution_mm": float(depths[index]) * weight,
        })
        pieces.append(region)
    return pieces, properties, _validate_partition(basin, pieces, "Thiessen")


def _make_grid(basin, cell_size_m):
    min_x, min_y, max_x, max_y = basin.bounds
    width, height = max_x - min_x, max_y - min_y
    target = max(width, height) / 40 if cell_size_m is None else _number(cell_size_m, "Tamaño de celda")
    if target <= 0 or target < max(width, height) / MAX_GRID_CELLS:
        raise ValueError("Aumenta el tamaño de celda de la malla.")
    columns, rows = ceil(width / target), ceil(height / target)
    if columns * rows > MAX_GRID_CELLS:
        raise ValueError(f"La malla solicitada supera {MAX_GRID_CELLS:,} celdas.")
    return np.linspace(min_x, max_x, columns + 1), np.linspace(min_y, max_y, rows + 1), target


def _idw(xs, ys, coordinates, depths, power):
    """Shepard (1968), A two-dimensional interpolation function, doi:10.1145/800186.810616."""
    grid_x, grid_y = np.meshgrid(xs, ys)
    points = np.column_stack((grid_x.ravel(), grid_y.ravel()))
    values = np.empty(len(points))
    stations = np.asarray(coordinates)
    for start in range(0, len(points), 2048):
        stop = start + 2048
        deltas = points[start:stop, None] - stations[None, :]
        distances = np.hypot(deltas[:, :, 0], deltas[:, :, 1])
        nearest = distances.argmin(axis=1)
        minimum = distances[np.arange(len(nearest)), nearest]
        exact = minimum <= GEOMETRY_PRECISION_M
        estimates = depths[nearest].copy()
        if np.any(~exact):
            weights = (minimum[~exact, None] / distances[~exact]) ** power
            estimates[~exact] = (weights @ depths) / weights.sum(axis=1)
        values[start:stop] = np.clip(estimates, depths.min(), depths.max())
    return values.reshape(grid_x.shape)


def _clip_depth(vertices, level, *, keep_above):
    """A triangle is linear in depth, so its depth crossings lie on straight segments."""
    clipped = []
    previous = vertices[-1]
    previous_inside = previous[2] >= level if keep_above else previous[2] <= level
    for current in vertices:
        current_inside = current[2] >= level if keep_above else current[2] <= level
        if previous_inside != current_inside:
            fraction = (level - previous[2]) / (current[2] - previous[2])
            clipped.append(
                (previous[0] + fraction * (current[0] - previous[0]),
                 previous[1] + fraction * (current[1] - previous[1]), level)
            )
        if current_inside:
            clipped.append(current)
        previous, previous_inside = current, current_inside
    return clipped


def _depth_edges(depths, band_width_mm):
    minimum, maximum = float(depths.min()), float(depths.max())
    width = None if band_width_mm is None else _number(band_width_mm, "Intervalo de isoyetas")
    if width == 0:
        raise ValueError("El intervalo de isoyetas debe ser mayor que cero.")
    if minimum == maximum:
        return [minimum, maximum]
    if width is None:
        return np.unique(np.linspace(minimum, maximum, 7)).tolist()
    if width < (maximum - minimum) / MAX_BANDS * (1 - 1e-12):
        raise ValueError(f"El intervalo genera más de {MAX_BANDS} franjas de isoyetas.")
    edges = [minimum + index * width for index in range(1, MAX_BANDS)]
    interior = {edge for edge in edges if minimum < edge < maximum - 1e-12}
    return [minimum, *sorted(interior), maximum]


def _collect_triangle(triangle, edges, bands):
    lower = min(vertex[2] for vertex in triangle)
    upper = max(vertex[2] for vertex in triangle)
    first = min(bisect_right(edges, lower) - 1, len(bands) - 1)
    last = max(first, bisect_left(edges, upper) - 1)
    for band in range(first, last + 1):
        vertices = triangle
        if edges[band] > lower:
            vertices = _clip_depth(vertices, edges[band], keep_above=True)
        if edges[band + 1] < upper and vertices:
            vertices = _clip_depth(vertices, edges[band + 1], keep_above=False)
        if len(vertices) >= 3:
            polygon = Polygon([(x, y) for x, y, _ in vertices])
            if polygon.area > 0:
                bands[band].append(polygon)


def _isohyets(basin, depths, coordinates, cell_size_m, band_width_mm, power):
    """Integrate representative midpoint depths over bands of a triangulated IDW field."""
    xs, ys, target = _make_grid(basin, cell_size_m)
    edges = _depth_edges(depths, band_width_mm)
    if edges[0] == edges[-1]:
        regions = [basin]
    else:
        values = _idw(xs, ys, coordinates, depths, power)
        bands = [[] for _ in range(len(edges) - 1)]
        for row in range(len(ys) - 1):
            for column in range(len(xs) - 1):
                a = (xs[column], ys[row], values[row, column])
                b = (xs[column + 1], ys[row], values[row, column + 1])
                c = (xs[column + 1], ys[row + 1], values[row + 1, column + 1])
                d = (xs[column], ys[row + 1], values[row + 1, column])
                _collect_triangle((a, b, c), edges, bands)
                _collect_triangle((a, c, d), edges, bands)
        regions = [
            union_all(_polygon_parts(basin.intersection(union_all(band, grid_size=GEOMETRY_PRECISION_M))))
            for band in bands
        ]
    partition = _validate_partition(basin, regions, "isoyetas")
    properties = []
    for lower, upper, region in zip(edges[:-1], edges[1:], regions):
        weight = region.area / basin.area
        representative = (lower + upper) / 2
        properties.append({
            "lower_mm": lower,
            "upper_mm": upper,
            "representative_mm": representative,
            "area_km2": region.area / 1_000_000,
            "weight": weight,
            "contribution_mm": representative * weight,
        })
    grid = {"columns": len(xs) - 1, "rows": len(ys) - 1, "dx_m": float(xs[1] - xs[0]),
            "dy_m": float(ys[1] - ys[0]), "target_cell_size_m": target}
    return regions, properties, grid, partition


def _feature_collection(pieces, properties, inverse):
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature",
             "geometry": mapping(orient_polygons(transform(inverse.transform, segmentize(geometry, 1_000)))),
             "properties": row}
            for geometry, row in zip(pieces, properties)
            if not geometry.is_empty
        ],
    }


def precipitation(
    basin: Mapping,
    stations: Sequence[Mapping],
    *,
    cell_size_m: float | None = None,
    band_width_mm: float | None = None,
    power: float = 2.0,
) -> dict:
    """Return comparative event depths in mm and their spatial support as GeoJSON.

    The depth in each isohyet band is the mean of its two thresholds. Changing
    the grid or interval changes this numerical estimate. Sparse/outside gauges
    can interpolate but provide limited support. Inspect the gauge distribution.
    """
    idw_power = _number(power, "Potencia IDW", maximum=10)
    if idw_power == 0:
        raise ValueError("La potencia IDW debe ser mayor que cero.")
    projected, forward, inverse, projection = _local_basin(basin)
    labels, depths, coordinates = _station_arrays(stations, forward)
    thiessen_regions, thiessen_areas, thiessen_partition = _thiessen(projected, labels, depths, coordinates)
    isohyet_regions, isohyet_areas, grid, isohyet_partition = _isohyets(
        projected, depths, coordinates, cell_size_m, band_width_mm, idw_power
    )
    contours = [
        LineString() if lower.is_empty or upper.is_empty else
        line_merge(union_all(_line_parts(lower.boundary.intersection(upper.boundary))))
        for lower, upper in zip(isohyet_regions, isohyet_regions[1:])
    ]
    return {
        "area_km2": projected.area / 1_000_000,
        "arithmetic_mm": fmean(depths),
        "thiessen_mm": fsum(row["contribution_mm"] for row in thiessen_areas),
        "isohyet_mm": fsum(row["contribution_mm"] for row in isohyet_areas),
        "thiessen": _feature_collection(thiessen_regions, thiessen_areas, inverse),
        "isohyets": _feature_collection(isohyet_regions, isohyet_areas, inverse),
        "isohyet_lines": _feature_collection(
            contours, [{"precipitation_mm": row["upper_mm"]} for row in isohyet_areas[:-1]], inverse
        ),
        "thiessen_areas": thiessen_areas,
        "isohyet_areas": isohyet_areas,
        "grid_cell_size_m": grid["target_cell_size_m"],
        "grid": grid,
        "idw_power": idw_power,
        "area_projection": projection,
        "partition_checks": {"thiessen": thiessen_partition, "isohyets": isohyet_partition},
    }


def runoff(
    precipitation_mm: float,
    intensity_mm_h: float,
    area_km2: float,
    runoff_coefficient: float,
    curve_number: float,
    *,
    moisture: str = "normal",
    concentration_minutes: float | None = None,
    duration_minutes: float | None = None,
    initial_abstraction_ratio: float = DEFAULT_INITIAL_ABSTRACTION_RATIO,
) -> dict:
    """Compute rational peak and NRCS curve-number runoff depth.

    FHWA HEC-22 (4th ed., §4.2.2) supplies the rational peak equation.
    The rational volume is a separate event approximation using P_eff = C·P.
    USDA SCS TR-55 (1986, Ch. 2) supplies the reference ratio I_a/S = 0.20.
    An optional NRCS standard unit-hydrograph peak assumes one block of uniform
    excess rainfall of the specified duration. The peak factor is 484 in US
    customary units, approximately 0.208 m³/s per mm·km²/h in SI.
    """
    rain = _number(precipitation_mm, "Precipitación", maximum=100_000)
    intensity = _number(intensity_mm_h, "Intensidad", maximum=100_000)
    area = _number(area_km2, "Área", maximum=100_000_000)
    coefficient = _number(runoff_coefficient, "Coeficiente de escorrentía", maximum=1)
    concentration = (
        None if concentration_minutes is None
        else _number(concentration_minutes, "Tiempo de concentración", minimum=0.001)
    )
    duration = None if duration_minutes is None else _number(duration_minutes, "Duración", minimum=0.001)
    if area == 0:
        raise ValueError("El área debe ser mayor que cero.")
    scs = scs_cn_depths(
        rain, _number(curve_number, "Número de curva", minimum=30, maximum=100),
        moisture=moisture, initial_abstraction_ratio=initial_abstraction_ratio,
    )
    cn_depth = scs["runoff_mm"]
    rational_depth = coefficient * rain
    rational_losses = (1 - coefficient) * rain
    rain_volume = depth_to_volume_m3(rain, area)
    rational_volume = depth_to_volume_m3(rational_depth, area)
    scs_volume = depth_to_volume_m3(cn_depth, area)
    peak_time_h = None
    if concentration is not None and duration is not None:
        peak_time_h = duration / 120 + 0.6 * (concentration / 60)
    scs_peak = None if peak_time_h is None else 0.208 * area * cn_depth / peak_time_h
    rational_peak = coefficient * depth_to_volume_m3(intensity, area) / SECONDS_PER_HOUR
    within_area = area < 0.8
    duration_at_least_tc = None if concentration is None or duration is None else duration >= concentration
    rational_warnings = []
    if not within_area:
        rational_warnings.append("El área alcanza o supera 0,8 km², fuera del rango de referencia del método racional.")
    if duration_at_least_tc is None:
        rational_warnings.append("Hace falta la duración de lluvia y el tiempo de concentración para comparar D con Tc.")
    elif not duration_at_least_tc:
        rational_warnings.append("La lluvia es más corta que el tiempo de concentración de la cuenca.")
    return {
        "rational": {
            "runoff_mm": rational_depth,
            "volume_m3": rational_volume,
            "peak_m3_s": rational_peak,
            "losses_mm": rational_losses,
            "coefficient": coefficient,
            "duration_at_least_tc": duration_at_least_tc,
            "within_fhwa_recommended_area": within_area,
            "warnings": rational_warnings,
            "water_balance": water_balance(
                rain_volume, outflow_m3=rational_volume, other_losses_m3=depth_to_volume_m3(rational_losses, area),
            ),
        },
        "scs_cn": {
            **scs,
            "volume_m3": scs_volume,
            "peak_m3_s": scs_peak,
            "moisture": moisture,
            "unit_hydrograph_peak_time_h": peak_time_h,
            "water_balance": water_balance(
                rain_volume, outflow_m3=scs_volume, other_losses_m3=depth_to_volume_m3(scs["losses_mm"], area),
            ),
        },
    }
