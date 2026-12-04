"""Capas topográficas obtenidas de un DEM y exportaciones SIG.

D8 sigue la máxima caída por distancia entre centros de celda de Jenson y
Domingue (1988). Se conserva el relieve del DEM, con sumideros sin salida y
mesetas sin dirección cuando no hay un vecino estrictamente descendente.
https://doc.esri.com/en/arcgis-online/latest/analyze/how-flow-direction-works.html
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import contourpy
import numpy as np
from pyproj import CRS as Projection, Transformer
from rasterio.crs import CRS
from rasterio.errors import RasterioError
from rasterio.features import shapes
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from rasterio.warp import Resampling, calculate_default_transform, reproject
from scipy.ndimage import binary_dilation
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order
from shapely import make_valid, orient_polygons
from shapely.geometry import mapping, shape
from shapely.ops import transform as transform_geometry, unary_union

MAX_CELLS = 1_500_000
MAX_FEATURES = 8_000
MAX_CONTOUR_VERTICES = 60_000
DIRECTIONS = (
    (0, 1, 1), (1, 1, 2), (1, 0, 4), (1, -1, 8),
    (0, -1, 16), (-1, -1, 32), (-1, 0, 64), (-1, 1, 128),
)
LAYER_UNITS = {
    "elevation": ("Elevación", "m"),
    "slope": ("Pendiente local", "degree"),
    "direction": ("Dirección D8 (E=1, SE=2, S=4, SO=8, O=16, NO=32, N=64, NE=128)", "1"),
    "accumulation": ("Acumulación D8, incluye la celda local", "cells"),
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


def _process(contents: bytes) -> Terrain:
    elevation, transform, crs, units_assumed = _read_dem(contents)
    direction, accumulation, downstream = _d8(elevation, transform)
    return Terrain(elevation, transform, crs, units_assumed, direction, accumulation, downstream)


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


def analyze_dem(contents: bytes) -> dict:
    """Resume un DEM GeoTIFF y genera vectores y una malla de visualización."""
    terrain = _process(contents)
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
        "contours": contours,
        "surface": _surface(terrain),
        "flow_paths": _flow_paths(terrain, to_geo),
    }


def _contributing_cells(downstream: np.ndarray, row: int, column: int) -> np.ndarray:
    """Invierte los enlaces D8 y visita todas las celdas aguas arriba."""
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
    return mask.reshape(downstream.shape)


def _polygon_parts(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry
    elif geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        for part in geometry.geoms:
            yield from _polygon_parts(part)


def delineate_catchment(contents: bytes, longitude: float, latitude: float) -> dict:
    """Delimita las celdas D8 que drenan al punto de salida seleccionado.

    La búsqueda inversa parte de la celda que contiene el punto introducido.
    Conserva la cuadrícula del DEM analizado como límite de resolución.
    https://grass.osgeo.org/grass-stable/manuals/r.water.outlet.html
    """
    if not (math.isfinite(longitude) and math.isfinite(latitude)
            and -180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError("El punto de salida requiere longitud y latitud WGS84 válidas.")
    terrain = _process(contents)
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

    mask = _contributing_cells(terrain.downstream, row, column)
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
    basin = orient_polygons(transform_geometry(to_geo.transform, unary_union(parts)))
    center_x, center_y = _positions(terrain.transform, column, row)
    outlet_longitude, outlet_latitude = to_geo.transform(center_x, center_y)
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
        },
        "area_km2": area_km2,
        "cells": cells,
        "crs": terrain.crs.to_string(),
        "touches_dem_edge": touches_dem_edge,
        "touches_nodata": touches_nodata,
        "method": "Trazado inverso sobre la dirección de flujo D8",
        "limitations": (
            "La salida se ajusta al centro de la celda que contiene el punto. El trazado conserva "
            "las depresiones, no resuelve zonas planas y solo usa celdas válidas dentro del DEM. "
            "El área se calcula con la superficie proyectada de las celdas contribuyentes. "
            "La cuenca podría estar incompleta si alcanza el borde del DEM o una celda sin datos."
        ),
    }


def export_dem(contents: bytes, layer: str) -> bytes:
    """Exporta una capa en GeoTIFF con CRS, unidades, escala y valor NoData."""
    if layer not in LAYER_UNITS:
        raise ValueError("Selecciona una capa de elevación, pendiente, dirección o acumulación.")
    elevation, transform, crs, _ = _read_dem(contents)
    nodata = np.nan
    if layer in ("direction", "accumulation"):
        direction, accumulation, _ = _d8(elevation, transform)
        band, nodata = (direction, 255) if layer == "direction" else (accumulation, 0)
    else:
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
