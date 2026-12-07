"""Capas topográficas obtenidas de un DEM y exportaciones SIG.

D8 sigue la máxima caída por distancia entre centros de celda de Jenson y
Domingue (1988). Por defecto opera sobre un DEM acondicionado (hallazgo A-01):

1. Quema opcional de cauces conocidos: se descuenta una profundidad fija a las
   celdas atravesadas por las líneas de drenaje (Lindsay, 2016,
   doi:10.1002/esp.3888).
2. Relleno *priority-flood* con incremento ε (Barnes, Lehman y Mulla, 2014,
   doi:10.1016/j.cageo.2013.04.024): cada celda queda con un vecino
   estrictamente más bajo en el camino hacia el borde del DEM o hacia una celda
   sin datos, así que no quedan depresiones interiores ni mesetas sin dirección.
   ε es el siguiente número de coma flotante representable (``math.nextafter``),
   de modo que la elevación se altera lo mínimo posible.

La elevación, la pendiente y las curvas se calculan siempre con el DEM original;
solo la dirección, la acumulación y la delimitación usan el DEM acondicionado.
Con ``condition=False`` se reproduce el D8 sin acondicionar, con sumideros.
https://doc.esri.com/en/arcgis-online/latest/analyze/how-flow-direction-works.html
"""

import heapq
import json
import math
from collections import deque
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import contourpy
import numpy as np
from pyproj import CRS as Projection, Transformer
from rasterio.crs import CRS
from rasterio.errors import RasterioError
from rasterio.features import rasterize, shapes
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from rasterio.warp import Resampling, calculate_default_transform, reproject
from scipy.ndimage import binary_dilation, binary_erosion
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order
from shapely import from_wkb, make_valid, orient_polygons
from shapely.geometry import mapping, shape
from shapely.ops import transform as transform_geometry, unary_union

MAX_CELLS = 1_500_000
MAX_FEATURES = 8_000
MAX_CONTOUR_VERTICES = 60_000
MAX_SCENE_SIDE = 320  # Vértices por lado de la malla 3D (≈ 100 000 vértices como máximo).
MAX_NETWORK_SEGMENTS = 15_000
MIN_NETWORK_AREA_KM2 = 0.01
DIRECTIONS = (
    (0, 1, 1), (1, 1, 2), (1, 0, 4), (1, -1, 8),
    (0, -1, 16), (-1, -1, 32), (-1, 0, 64), (-1, 1, 128),
)
LAYER_UNITS = {
    "elevation": ("Elevación", "m"),
    "slope": ("Pendiente local", "degree"),
    "direction": ("Dirección D8 (E=1, SE=2, S=4, SO=8, O=16, NO=32, N=64, NE=128)", "1"),
    "accumulation": ("Acumulación D8, incluye la celda local", "cells"),
    "conditioned": ("Elevación acondicionada para D8 (quema de cauces y relleno con ε)", "m"),
}


@dataclass
class Terrain:
    elevation: np.ndarray
    transform: Affine
    crs: CRS
    vertical_units_assumed: bool
    direction: np.ndarray
    accumulation: np.ndarray
    downstream: np.ndarray
    conditioned: np.ndarray
    conditioning: dict


def _vertical_factor(unit: str | None) -> float:
    if unit is None or unit.lower().strip() in ("m", "meter", "metre", "meters", "metres"):
        return 1.0
    if unit.lower().strip() in ("ft", "foot", "feet", "international foot"):
        return 0.3048
    if unit.lower().strip() in ("us_survey_foot", "us survey foot", "us-ft"):
        return 1200 / 3937
    raise ValueError("La unidad vertical del DEM debe estar en metros o pies reconocidos.")


def _read_dem(contents: bytes) -> tuple[np.ndarray, Affine, CRS, bool]:
    if not contents:
        raise ValueError("El archivo del DEM está vacío.")
    try:
        with MemoryFile(contents) as memory, memory.open(driver="GTiff") as source:
            if source.driver != "GTiff":
                raise ValueError("Carga el DEM en formato GeoTIFF.")
            if not source.crs or source.transform == Affine.identity():
                raise ValueError("El GeoTIFF necesita CRS y una transformación afín.")
            if source.width * source.height > MAX_CELLS:
                raise ValueError("Recorta el DEM a un máximo de 1 500 000 celdas.")
            source_projection = Projection.from_wkt(source.crs.to_wkt())
            source_unit = source.units[0] or None
            factor = _vertical_factor(source_unit)
            elevation = source.read(1, masked=True).astype(np.float64).filled(np.nan)
            elevation = (elevation * source.scales[0] + source.offsets[0]) * factor
            elevation[~np.isfinite(elevation)] = np.nan
            transform, crs = source.transform, source.crs
            if (
                not source_projection.is_projected
                or source.crs.to_epsg() == 3857
                or not all(axis.unit_conversion_factor == 1 for axis in source_projection.axis_info[:2])
            ):
                crs = CRS.from_epsg(9377)
                transform, width, height = calculate_default_transform(
                    source.crs, crs, source.width, source.height, *source.bounds
                )
                if width * height > MAX_CELLS:
                    raise ValueError("Recorta el DEM a 1 500 000 celdas tras reproyectar.")
                projected = np.full((height, width), np.nan)
                reproject(
                    elevation, projected,
                    src_transform=source.transform, src_crs=source.crs, src_nodata=np.nan,
                    dst_transform=transform, dst_crs=crs, dst_nodata=np.nan,
                    resampling=Resampling.bilinear,
                )
                elevation = projected
    except RasterioError as error:
        raise ValueError("No se pudo leer o reproyectar el GeoTIFF del DEM.") from error
    if not np.isfinite(transform.determinant) or transform.determinant == 0:
        raise ValueError("La transformación del DEM es degenerada.")
    if not np.isfinite(elevation).any():
        raise ValueError("El DEM no contiene elevaciones válidas.")
    return elevation, transform, crs, source_unit is None


def _d8(elevation: np.ndarray, transform: Affine) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    height, width = elevation.shape
    valid = np.isfinite(elevation)
    padded = np.pad(elevation, 1, constant_values=np.nan)
    best_grade = np.zeros(elevation.shape)
    downstream = np.full(elevation.shape, -1, dtype=np.int32)
    indices = np.arange(height * width, dtype=np.int32).reshape(elevation.shape)
    direction = np.zeros(elevation.shape, dtype=np.uint8)
    direction[~valid] = 255
    for row, col, code in DIRECTIONS:
        distance = math.hypot(transform.a * col + transform.b * row, transform.d * col + transform.e * row)
        neighbor = padded[1 + row:1 + row + height, 1 + col:1 + col + width]
        grade = (elevation - neighbor) / distance
        better = grade > best_grade
        best_grade[better] = grade[better]
        direction[better] = code
        downstream[better] = indices[better] + row * width + col

    # Cada arco desciende estrictamente. El orden por altura permite propagar
    # la contribución completa de una celda antes de procesar su destino.
    accumulation = valid.astype(np.uint32).ravel()
    downstream_flat = downstream.ravel()
    flowing = np.flatnonzero(downstream_flat >= 0)
    highest_first = flowing[np.argsort(elevation.ravel()[flowing])[::-1]]
    for upstream in highest_first:
        accumulation[downstream_flat[upstream]] += accumulation[upstream]
    return direction, accumulation.reshape(elevation.shape), downstream


def _slope(elevation: np.ndarray, transform: Affine) -> np.ndarray:
    height, width = elevation.shape
    padded = np.pad(elevation, 1, constant_values=np.nan)
    derivatives = []
    for previous, following in (
        (padded[1:-1, :width], padded[1:-1, 2:]),
        (padded[:height, 1:-1], padded[2:, 1:-1]),
    ):
        gradient = np.where(
            np.isfinite(previous) & np.isfinite(following),
            (following - previous) / 2,
            np.where(np.isfinite(following), following - elevation, elevation - previous),
        )
        derivatives.append(gradient)
    gradient_col, gradient_row = derivatives
    inverse = ~transform
    gradient_x = gradient_col * inverse.a + gradient_row * inverse.d
    gradient_y = gradient_col * inverse.b + gradient_row * inverse.e
    slope = np.degrees(np.arctan(np.hypot(gradient_x, gradient_y)))
    slope[~np.isfinite(elevation)] = np.nan
    return slope


def _outlet_seeds(valid: np.ndarray) -> np.ndarray:
    """Celdas válidas en el borde de la cuadrícula o vecinas (8) de una celda sin datos."""
    interior = binary_erosion(np.pad(valid, 1, constant_values=False), structure=np.ones((3, 3), bool))
    return valid & ~interior[1:-1, 1:-1]


def priority_flood_epsilon(elevation: np.ndarray) -> np.ndarray:
    """Relleno de depresiones *priority-flood* + ε (Barnes, Lehman y Mulla, 2014, alg. 3).

    Devuelve una copia en float64 donde toda celda válida que no es semilla tiene un
    vecino (8) estrictamente más bajo. Las semillas son las celdas del borde y las
    vecinas de NoData; conservan su elevación. Las celdas de una depresión o de una
    meseta se elevan a la cota de desborde más ε acumulado, recorridas en anchura
    con una cola FIFO, lo que orienta las mesetas hacia el punto de desborde.
    """
    height, width = elevation.shape
    valid = np.isfinite(elevation)
    stride = width + 2
    padded = np.full((height + 2, width + 2), np.nan)
    padded[1:-1, 1:-1] = elevation
    closed = ~np.isfinite(padded).ravel()
    seeds = np.flatnonzero(np.pad(_outlet_seeds(valid), 1, constant_values=False))
    closed[seeds] = True
    values = padded.ravel().tolist()
    is_closed = closed.tolist()
    heap = list(zip(padded.ravel()[seeds].tolist(), seeds.tolist()))
    heapq.heapify(heap)
    pit = deque()
    offsets = (-stride - 1, -stride, -stride + 1, -1, 1, stride - 1, stride, stride + 1)
    push, pop, popleft, step, up = heapq.heappush, heapq.heappop, pit.popleft, math.nextafter, math.inf
    while heap or pit:
        level, cell = popleft() if pit else pop(heap)
        for offset in offsets:
            neighbor = cell + offset
            if is_closed[neighbor]:
                continue
            is_closed[neighbor] = True
            value = values[neighbor]
            if value <= level:
                value = step(level, up)
                values[neighbor] = value
                pit.append((value, neighbor))
            else:
                push(heap, (value, neighbor))
    return np.asarray(values).reshape(height + 2, width + 2)[1:-1, 1:-1]


def burn_streams(elevation: np.ndarray, transform: Affine, crs: CRS, streams_wkb: bytes | None,
                 depth_m: float) -> tuple[np.ndarray, np.ndarray]:
    """Descuenta ``depth_m`` en las celdas válidas que atraviesan los cauces (EPSG:4326)."""
    mask = np.zeros(elevation.shape, dtype=bool)
    if streams_wkb is None or depth_m <= 0:
        return elevation, mask
    to_grid = Transformer.from_crs(4326, crs, always_xy=True)
    streams = transform_geometry(to_grid.transform, from_wkb(streams_wkb))
    parts = list(getattr(streams, "geoms", [streams]))
    lines = [part for part in parts if part.geom_type in ("LineString", "MultiLineString") and not part.is_empty]
    areas = [part for part in parts if part.geom_type in ("Polygon", "MultiPolygon") and not part.is_empty]
    # Las líneas marcan las celdas que cruzan; los cauces de doble línea (polígonos),
    # a menudo más estrechos que la celda, marcan todas las celdas que tocan.
    for geometries, all_touched in ((lines, False), (areas, True)):
        if geometries:
            mask |= rasterize(
                geometries, out_shape=elevation.shape, transform=transform, fill=0, default_value=1,
                dtype="uint8", all_touched=all_touched,
            ).astype(bool)
    mask &= np.isfinite(elevation)
    return np.where(mask, elevation - depth_m, elevation), mask


# Dos entradas bastan para los dos DEM integrados (municipio y cabecera) y limitan la
# memoria en el plan gratuito de Render (512 MB).
@lru_cache(maxsize=2)
def _process(contents: bytes, condition: bool = True, streams_wkb: bytes | None = None,
             burn_depth_m: float = 0.0) -> Terrain:
    elevation, transform, crs, units_assumed = _read_dem(contents)
    conditioning = {"method": "Sin acondicionar: D8 sobre el DEM original", "conditioned": False}
    routed = elevation
    if condition:
        burned, stream_cells = burn_streams(elevation, transform, crs, streams_wkb, burn_depth_m)
        routed = priority_flood_epsilon(burned)
        raised = routed - burned
        filled = np.isfinite(raised) & (raised > 0)
        conditioning = {
            "conditioned": True,
            "method": (
                "Quema de cauces y relleno priority-flood + ε" if stream_cells.any()
                else "Relleno priority-flood + ε"
            ),
            "burned_cells": int(stream_cells.sum()),
            "burn_depth_m": float(burn_depth_m) if stream_cells.any() else 0.0,
            "filled_cells": int(filled.sum()),
            "max_fill_m": float(raised[filled].max()) if filled.any() else 0.0,
            "fill_volume_m3": float(raised[filled].sum() * abs(transform.determinant)),
            "references": [
                "Barnes, Lehman y Mulla (2014), doi:10.1016/j.cageo.2013.04.024",
                *(["Lindsay (2016), doi:10.1002/esp.3888"] if stream_cells.any() else []),
            ],
        }
    direction, accumulation, downstream = _d8(routed, transform)
    for array in (elevation, routed, direction, accumulation, downstream):
        array.flags.writeable = False
    return Terrain(elevation, transform, crs, units_assumed, direction, accumulation, downstream,
                   routed, conditioning)


def _positions(transform: Affine, columns, rows):
    x = transform.a * (columns + 0.5) + transform.b * (rows + 0.5) + transform.c
    y = transform.d * (columns + 0.5) + transform.e * (rows + 0.5) + transform.f
    return x, y


def _feature_collection(features: list) -> dict:
    return {"type": "FeatureCollection", "features": features}


def _flow_paths(terrain: Terrain, to_geo: Transformer) -> dict:
    area_km2 = abs(terrain.transform.determinant) / 1e6
    accumulation = terrain.accumulation.ravel()
    downstream = terrain.downstream.ravel()
    flows = np.flatnonzero(downstream >= 0)
    if not len(flows):
        return _feature_collection([])
    # En la vista de mapa se conservan los tramos más conectados de la red.
    minimum = np.percentile(accumulation[flows], 90)
    flows = flows[accumulation[flows] >= minimum]
    flows = flows[np.argsort(-accumulation[flows].astype(np.int64), kind="stable")[:500]]
    width = terrain.elevation.shape[1]
    row1, col1 = np.divmod(flows, width)
    row2, col2 = np.divmod(downstream[flows], width)
    lon1, lat1 = to_geo.transform(*_positions(terrain.transform, col1, row1))
    lon2, lat2 = to_geo.transform(*_positions(terrain.transform, col2, row2))
    segments = []
    for source, start_x, start_y, end_x, end_y in zip(flows, lon1, lat1, lon2, lat2):
        segments.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[start_x, start_y], [end_x, end_y]]},
            "properties": {
                "upstream_cells": int(accumulation[source]),
                "upstream_area_km2": float(accumulation[source] * area_km2),
            },
        })
    return _feature_collection(segments)


def _contours(terrain: Terrain, to_geo: Transformer) -> tuple[dict, float | None, bool]:
    from shapely.geometry import LineString

    elevation = terrain.elevation
    if min(elevation.shape) < 2:
        return _feature_collection([]), None, False
    minimum, maximum = float(np.nanmin(elevation)), float(np.nanmax(elevation))
    if maximum == minimum:
        return _feature_collection([]), None, False
    approximate = (maximum - minimum) / 12
    magnitude = 10 ** math.floor(math.log10(approximate))
    step = next(magnitude * unit for unit in (1, 2, 5, 10) if magnitude * unit >= approximate)
    generator = contourpy.contour_generator(z=np.ma.masked_invalid(elevation))
    features = []
    vertices = 0
    for level in np.arange(math.ceil(minimum / step) * step, maximum, step):
        for contour in generator.lines(float(level)):
            if len(contour) < 2:
                continue
            pixel_line = LineString(contour).simplify(0.35)
            columns, rows = np.asarray(pixel_line.coords).T
            if vertices + len(columns) > MAX_CONTOUR_VERTICES:
                return _feature_collection(features), step, True
            longitude, latitude = to_geo.transform(*_positions(terrain.transform, columns, rows))
            line = np.column_stack((longitude, latitude)).tolist()
            if line[0] == line[-1] and len(line) <= 3:
                continue
            features.append({
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": line},
                "properties": {"elevation_m": float(level)},
            })
            vertices += len(columns)
            if len(features) == MAX_FEATURES:
                return _feature_collection(features), step, True
    return _feature_collection(features), step, False


def _surface(terrain: Terrain) -> dict:
    height, width = terrain.elevation.shape
    rows, columns = np.meshgrid(
        np.linspace(0, height - 1, min(48, height), dtype=int),
        np.linspace(0, width - 1, min(48, width), dtype=int),
        indexing="ij",
    )
    x, y = _positions(terrain.transform, columns, rows)
    z = terrain.elevation[rows, columns]
    return {
        "x_m": x.tolist(),
        "y_m": y.tolist(),
        "elevation_m": np.where(np.isfinite(z), z, None).tolist(),
    }


def _block_mean(elevation: np.ndarray, factor: int) -> np.ndarray:
    """Promedia bloques de factor×factor celdas ignorando NoData (bloques vacíos quedan en NaN)."""
    height, width = elevation.shape
    rows, columns = -(-height // factor), -(-width // factor)
    padded = np.full((rows * factor, columns * factor), np.nan)
    padded[:height, :width] = elevation
    blocks = padded.reshape(rows, factor, columns, factor)
    valid = np.isfinite(blocks)
    counts = valid.sum(axis=(1, 3))
    sums = np.where(valid, blocks, 0).sum(axis=(1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(counts > 0, sums / counts, np.nan)


def _scene(terrain: Terrain, to_geo: Transformer) -> dict:
    """Malla de elevación para la vista 3D, en metros del CRS del DEM.

    La malla promedia bloques de celdas hasta un máximo de MAX_SCENE_SIDE vértices
    por lado. ``transform`` ubica el centro de cada vértice: x = a·(col+½) + b·(fila+½) + c,
    y = d·(col+½) + e·(fila+½) + f. ``geo_to_grid`` es un ajuste afín por mínimos
    cuadrados de longitud/latitud WGS84 a x/y, para situar capas vectoriales; su error
    máximo en los vértices muestreados se informa en ``geo_fit_max_error_m``.
    """
    factor = max(1, math.ceil(max(terrain.elevation.shape) / MAX_SCENE_SIDE))
    grid = _block_mean(terrain.elevation, factor)
    transform = terrain.transform * Affine.scale(factor)
    rows, columns = grid.shape
    sample_rows, sample_columns = np.meshgrid(
        np.linspace(0, rows - 1, min(rows, 25)), np.linspace(0, columns - 1, min(columns, 25)), indexing="ij",
    )
    x, y = _positions(transform, sample_columns.ravel(), sample_rows.ravel())
    longitude, latitude = to_geo.transform(x, y)
    design = np.column_stack((longitude, latitude, np.ones_like(longitude)))
    coefficients_x, *_ = np.linalg.lstsq(design, x, rcond=None)
    coefficients_y, *_ = np.linalg.lstsq(design, y, rcond=None)
    error = np.hypot(design @ coefficients_x - x, design @ coefficients_y - y)
    elevation = np.round(grid, 1).ravel()
    # Red D8 a resolución completa: tramos celda→destino con área contribuyente sobre
    # un umbral que limita el tamaño de la respuesta.
    cell_km2 = abs(terrain.transform.determinant) / 1e6
    area = terrain.accumulation.ravel() * cell_km2
    downstream = terrain.downstream.ravel()
    flowing = np.flatnonzero(downstream >= 0)
    threshold = MIN_NETWORK_AREA_KM2
    if flowing.size > MAX_NETWORK_SEGMENTS:
        threshold = max(threshold, float(np.sort(area[flowing])[-MAX_NETWORK_SEGMENTS]))
    channel = flowing[area[flowing] >= threshold]
    width = terrain.elevation.shape[1]
    row1, col1 = np.divmod(channel, width)
    row2, col2 = np.divmod(downstream[channel], width)
    x1, y1 = _positions(terrain.transform, col1, row1)
    x2, y2 = _positions(terrain.transform, col2, row2)
    return {
        "network": {
            "segments_m": np.round(np.column_stack((x1, y1, x2, y2)), 1).ravel().tolist(),
            "area_km2": np.round(area[channel], 4).tolist(),
            "threshold_km2": threshold,
            "note": "Área contribuyente topográfica D8 sobre el DEM acondicionado; no es una inundación.",
        },
        "rows": rows,
        "columns": columns,
        "transform": [transform.a, transform.b, transform.c, transform.d, transform.e, transform.f],
        "spacing_m": float(math.hypot(transform.a, transform.d)),
        "crs": terrain.crs.to_string(),
        "elevation_m": [float(value) if np.isfinite(value) else None for value in elevation],
        "geo_to_grid": [*map(float, coefficients_x), *map(float, coefficients_y)],
        "geo_fit_max_error_m": float(error.max()),
        "aggregation": f"Promedio de bloques de {factor}×{factor} celdas del DEM original",
    }


def analyze_dem(contents: bytes, condition: bool = True, streams_wkb: bytes | None = None,
                burn_depth_m: float = 0.0) -> dict:
    """Resume un DEM GeoTIFF y genera vectores y una malla de visualización."""
    terrain = _process(contents, condition, streams_wkb, burn_depth_m)
    slope = _slope(terrain.elevation, terrain.transform)
    area_km2 = abs(terrain.transform.determinant) / 1e6
    to_geo = Transformer.from_crs(terrain.crs, 4326, always_xy=True)
    contours, contour_interval, contours_truncated = _contours(terrain, to_geo)
    return {
        "width": terrain.elevation.shape[1],
        "height": terrain.elevation.shape[0],
        "crs": terrain.crs.to_string(),
        "resolution_m": [math.hypot(terrain.transform.a, terrain.transform.d), math.hypot(terrain.transform.b, terrain.transform.e)],
        "valid_cells": int(np.isfinite(terrain.elevation).sum()),
        "min_elevation_m": float(np.nanmin(terrain.elevation)),
        "max_elevation_m": float(np.nanmax(terrain.elevation)),
        "mean_slope_deg": float(np.nanmean(slope)) if np.isfinite(slope).any() else None,
        "outlet_cells": int(np.count_nonzero(terrain.direction == 0)),
        "largest_contributing_area_km2": float(terrain.accumulation.max() * area_km2),
        "vertical_units_assumed_m": terrain.vertical_units_assumed,
        "contour_interval_m": contour_interval,
        "contours_truncated": contours_truncated,
        "conditioning": terrain.conditioning,
        "contours": contours,
        "surface": _surface(terrain),
        "scene": _scene(terrain, to_geo),
        "flow_paths": _flow_paths(terrain, to_geo),
    }


def _contributing_cells(downstream: np.ndarray, row: int, column: int, with_order: bool = False):
    """Invierte los enlaces D8 y visita todas las celdas aguas arriba.

    Con ``with_order`` devuelve también el orden de visita (cada celda después de la celda
    a la que drena), útil para acumular longitudes de flujo.
    """
    flat = downstream.ravel()
    connected = np.flatnonzero(flat >= 0)
    upstream = csr_matrix(
        (np.ones(connected.size, dtype=np.uint8), (flat[connected], connected)),
        shape=(flat.size, flat.size),
    )
    outlet = row * downstream.shape[1] + column
    cells = breadth_first_order(upstream, outlet, directed=True, return_predecessors=False)
    mask = np.zeros(flat.size, dtype=bool)
    mask[cells] = True
    mask = mask.reshape(downstream.shape)
    return (mask, cells) if with_order else mask


def _snap_to_accumulation(terrain: "Terrain", row: int, column: int, radius_m: float) -> tuple[int, int]:
    """Celda de mayor área contribuyente dentro de un radio (desempate: la más cercana).

    Equivale al ajuste del punto de salida de r.water.outlet/«snap pour point»: evita que un
    clic sobre una calle o un talud genere una cuenca de pocas celdas junto al cauce.
    """
    cell = math.sqrt(abs(terrain.transform.determinant))
    reach = int(math.floor(radius_m / cell))
    if reach < 1:
        return row, column
    height, width = terrain.accumulation.shape
    r0, r1 = max(0, row - reach), min(height, row + reach + 1)
    c0, c1 = max(0, column - reach), min(width, column + reach + 1)
    rows, columns = np.mgrid[r0:r1, c0:c1]
    distance = np.hypot(rows - row, columns - column) * cell
    window = terrain.accumulation[r0:r1, c0:c1].astype(float)
    valid = (distance <= radius_m) & np.isfinite(terrain.elevation[r0:r1, c0:c1])
    if not valid.any():
        return row, column
    score = np.where(valid, window, -np.inf)
    best = np.flatnonzero(score.ravel() == score.max())
    choice = best[np.argmin(distance.ravel()[best])]
    return int(rows.ravel()[choice]), int(columns.ravel()[choice])


def _morphometry(terrain: "Terrain", mask: np.ndarray, order: np.ndarray, basin_projected) -> dict:
    """Parámetros morfométricos de la cuenca en el CRS proyectado del DEM."""
    cell = math.sqrt(abs(terrain.transform.determinant))
    width = mask.shape[1]
    flat_down = terrain.downstream.ravel()
    length = np.zeros(mask.size)
    for index in order[1:]:  # El orden visita cada celda después de su celda receptora.
        target = flat_down[index]
        diagonal = (index // width != target // width) and (index % width != target % width)
        length[index] = length[target] + cell * (math.sqrt(2) if diagonal else 1.0)
    elevation = terrain.elevation
    values = elevation[mask]
    gy, gx = np.gradient(np.where(np.isfinite(elevation), elevation, np.nan), cell)
    slope = np.hypot(gx, gy)[mask]
    area_m2 = float(mask.sum()) * cell * cell
    perimeter = float(basin_projected.length)
    longest = float(length.max())
    def finite(value):
        return float(value) if value is not None and math.isfinite(value) else None

    with np.errstate(invalid="ignore"):
        slope_mean = np.nanmean(slope) if np.isfinite(slope).any() else np.nan
    result = {
        "perimetro_km": perimeter / 1000,
        "coeficiente_compacidad_gravelius": 0.282 * perimeter / math.sqrt(area_m2) if area_m2 else None,
        "factor_forma_horton": area_m2 / longest**2 if longest else None,
        "longitud_maxima_flujo_km": longest / 1000,
        "cota_maxima_m": float(np.nanmax(values)),
        "cota_minima_m": float(np.nanmin(values)),
        "cota_media_m": float(np.nanmean(values)),
        "pendiente_media_cuenca_pct": slope_mean * 100,
        "pendiente_media_cauce_pct": float((np.nanmax(values) - np.nanmin(values)) / longest * 100) if longest else None,
        "nota": ("Calculado sobre el DEM sin acondicionar dentro de la máscara D8. La longitud de flujo "
                 "sigue las celdas D8 (sobreestima ligeramente en diagonales). La pendiente del cauce es "
                 "el desnivel total entre la longitud máxima de flujo. El perímetro sigue el borde escalonado "
                 "de las celdas, por lo que el coeficiente de Gravelius queda sobrestimado (hasta ≈ 4/π)."),
    }
    return {key: value if isinstance(value, str) else finite(value) for key, value in result.items()}


def _polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        for part in geometry.geoms:
            yield from _polygon_parts(part)


def delineate_catchment(contents: bytes, longitude: float, latitude: float, condition: bool = True,
                        streams_wkb: bytes | None = None, burn_depth_m: float = 0.0,
                        snap_radius_m: float = 0.0, stream_threshold_km2: float | None = None,
                        extended: bool = True) -> dict:
    """Delimita las celdas D8 que drenan al punto de salida seleccionado.

    La búsqueda inversa parte de la celda que contiene el punto introducido.
    Conserva la cuadrícula del DEM analizado como límite de resolución.
    https://grass.osgeo.org/grass-stable/manuals/r.water.outlet.html
    """
    if not (math.isfinite(longitude) and math.isfinite(latitude)
            and -180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError("El punto de salida requiere longitud y latitud WGS84 válidas.")
    terrain = _process(contents, condition, streams_wkb, burn_depth_m)
    to_grid = Transformer.from_crs(4326, terrain.crs, always_xy=True)
    to_geo = Transformer.from_crs(terrain.crs, 4326, always_xy=True)
    x, y = to_grid.transform(longitude, latitude)
    inverse = ~terrain.transform
    column_fraction = inverse.a * x + inverse.b * y + inverse.c
    row_fraction = inverse.d * x + inverse.e * y + inverse.f
    height, width = terrain.elevation.shape
    if not (0 <= row_fraction < height and 0 <= column_fraction < width):
        raise ValueError("El punto de salida cae fuera del DEM.")
    row, column = math.floor(row_fraction), math.floor(column_fraction)
    if not np.isfinite(terrain.elevation[row, column]):
        raise ValueError("El punto de salida cae en una celda sin datos en el DEM.")
    if not (math.isfinite(snap_radius_m) and 0 <= snap_radius_m <= 500):
        raise ValueError("El radio de ajuste debe estar entre 0 y 500 m.")
    clicked_row, clicked_column = row, column
    row, column = _snap_to_accumulation(terrain, row, column, snap_radius_m)

    mask, order = _contributing_cells(terrain.downstream, row, column, with_order=True)
    cells = int(mask.sum())
    area_km2 = float(cells * abs(terrain.transform.determinant) / 1e6)
    touches_dem_edge = bool(mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any())
    touches_nodata = bool((binary_dilation(mask, structure=np.ones((3, 3))) & ~np.isfinite(terrain.elevation)).any())
    # La conectividad vectorial de cuatro vecinos mantiene como piezas
    # separadas las celdas D8 que se tocan únicamente en una esquina.
    parts = [
        part
        for geometry, _ in shapes(mask.astype(np.uint8), mask=mask, connectivity=4, transform=terrain.transform)
        for part in _polygon_parts(make_valid(shape(geometry)))
    ]
    projected = unary_union(parts)
    basin = orient_polygons(transform_geometry(to_geo.transform, projected))
    center_x, center_y = _positions(terrain.transform, column, row)
    outlet_longitude, outlet_latitude = to_geo.transform(center_x, center_y)
    detail = None
    if extended:
        from .morphometry import extended_morphometry
        if stream_threshold_km2 is not None and not (math.isfinite(stream_threshold_km2) and stream_threshold_km2 > 0):
            raise ValueError("El umbral de área para los cauces debe ser mayor que cero.")
        detail = extended_morphometry(
            terrain, mask, order, projected, row * width + column, to_geo, stream_threshold_km2,
            reference_streams_wkb=streams_wkb, basin_geographic=basin,
        )
    return {
        "basin": {
            "type": "Feature",
            "geometry": mapping(basin),
            "properties": {"name": "Cuenca contribuyente D8", "area_km2": area_km2, "cells": cells},
        },
        "outlet": {
            "longitude": outlet_longitude,
            "latitude": outlet_latitude,
            "input_longitude": longitude,
            "input_latitude": latitude,
            "snap_distance_m": math.hypot(x - center_x, y - center_y),
            "row": row,
            "column": column,
            "snap_radius_m": snap_radius_m,
            "moved_to_higher_accumulation": (row, column) != (clicked_row, clicked_column),
        },
        "morphometry": _morphometry(terrain, mask, order, projected),
        "morfometria": detail,
        "area_km2": area_km2,
        "cells": cells,
        "crs": terrain.crs.to_string(),
        "touches_dem_edge": touches_dem_edge,
        "touches_nodata": touches_nodata,
        "method": "Trazado inverso sobre la dirección de flujo D8",
        "conditioning": terrain.conditioning,
        "limitations": (
            ("La salida se ajusta al centro de la celda que contiene el punto, sin desplazarla al "
             "cauce más cercano. " if snap_radius_m <= 0 else
             f"La salida se desplaza a la celda de mayor área contribuyente en un radio de {snap_radius_m:g} m. ")
            + ("El DEM se acondicionó (relleno de depresiones con ε y, si hay cauces, quema), así "
               "que las depresiones y mesetas drenan hacia su punto de desborde; una depresión real "
               "(cerrada) también se trata como drenante. " if terrain.conditioning["conditioned"]
               else "El trazado conserva las depresiones del DEM y no resuelve zonas planas. ")
            + "Solo usa celdas válidas dentro del DEM. El área se calcula con la superficie "
            "proyectada de las celdas contribuyentes. La cuenca podría estar incompleta si alcanza "
            "el borde del DEM o una celda sin datos."
        ),
    }


def export_dem(contents: bytes, layer: str, condition: bool = True, streams_wkb: bytes | None = None,
               burn_depth_m: float = 0.0) -> bytes:
    """Exporta una capa en GeoTIFF con CRS, unidades, escala y valor NoData."""
    if layer not in LAYER_UNITS:
        raise ValueError("Selecciona una capa de elevación, pendiente, dirección, acumulación o DEM acondicionado.")
    nodata = np.nan
    if layer in ("direction", "accumulation", "conditioned"):
        terrain = _process(contents, condition, streams_wkb, burn_depth_m)
        elevation, transform, crs = terrain.elevation, terrain.transform, terrain.crs
        if layer == "conditioned":
            band = terrain.conditioned.astype(np.float32)
        else:
            band, nodata = (terrain.direction, 255) if layer == "direction" else (terrain.accumulation, 0)
    else:
        elevation, transform, crs, _ = _read_dem(contents)
        band = (elevation if layer == "elevation" else _slope(elevation, transform)).astype(np.float32)
    description, unit = LAYER_UNITS[layer]
    with MemoryFile() as memory:
        with memory.open(
            driver="GTiff", height=band.shape[0], width=band.shape[1], count=1,
            dtype=band.dtype, crs=crs, transform=transform, nodata=nodata, compress="deflate",
        ) as target:
            target.write(band, 1)
            target.set_band_description(1, description)
            target.set_band_unit(1, unit)
        return memory.read()


def _property_types(features: list) -> dict:
    types = {}
    for feature in features:
        for name, value in (feature.get("properties") or {}).items():
            if name.lower() in {"fid", "geom"}:
                raise ValueError("Los nombres de atributos fid y geom están reservados en GeoPackage.")
            value_type = "int" if isinstance(value, int) else "float" if isinstance(value, float) else "str"
            if value is not None or name not in types:
                previous = types.get(name)
                if previous and previous != value_type:
                    value_type = "str" if "str" in (previous, value_type) else "float"
                types[name] = value_type if value is not None else None
    return {key: kind or "str" for key, kind in types.items()}


def _convert_property(value, kind: str):
    if value is None:
        return None
    if kind == "str" and not isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    return value


def export_geopackage(collection: dict) -> bytes:
    """Genera un GeoPackage WGS84 de una colección GeoJSON en disco temporal."""
    import fiona

    if not isinstance(collection, dict) or collection.get("type") != "FeatureCollection":
        raise ValueError("La capa a exportar debe ser un FeatureCollection GeoJSON.")
    features = collection.get("features")
    if not isinstance(features, list) or not 1 <= len(features) <= MAX_FEATURES:
        raise ValueError(f"El GeoPackage admite de una a {MAX_FEATURES} entidades.")
    geometry_types = set()
    for feature in features:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            raise ValueError("Todas las entidades deben ser de tipo Feature.")
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or not isinstance(geometry.get("type"), str):
            raise ValueError("Cada entidad debe tener una geometría definida.")
        if feature.get("properties") is not None and not isinstance(feature["properties"], dict):
            raise ValueError("Los atributos de las entidades deben ser objetos JSON.")
        geometry_types.add(geometry["type"])
    fields = _property_types(features)
    schema = {"geometry": next(iter(geometry_types)) if len(geometry_types) == 1 else "Unknown", "properties": fields}
    with TemporaryDirectory() as directory:
        path = Path(directory) / "resultados.gpkg"
        try:
            with fiona.open(path, "w", layer="resultados", driver="GPKG", crs="EPSG:4326", schema=schema) as output:
                output.writerecords({
                    "type": "Feature",
                    "geometry": entry["geometry"],
                    "properties": {
                        key: _convert_property((entry.get("properties") or {}).get(key), kind)
                        for key, kind in fields.items()
                    },
                } for entry in features)
        except (fiona.errors.FionaError, TypeError, ValueError, KeyError) as error:
            raise ValueError("La geometría o los atributos no son válidos para GeoPackage.") from error
        return path.read_bytes()
