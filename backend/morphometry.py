"""Red de drenaje y morfometría completa de una cuenca delimitada con D8.

Complementa, sin modificarla, ``terrain._morphometry``: sus claves se conservan y aquí se
agregan la red de cauces derivada del DEM, el orden de Strahler, las leyes de Horton, el perfil
del cauce principal, la curva hipsométrica y los índices de forma y relieve habituales.

Referencias:
- Horton, R. E. (1945). Erosional development of streams and their drainage basins. GSA Bull. 56.
- Strahler, A. N. (1952, 1957). Hypsometric analysis of erosional topography; Quantitative
  analysis of watershed geomorphology. GSA Bull. 63; Trans. AGU 38.
- Schumm, S. A. (1956). Evolution of drainage systems and slopes in badlands. GSA Bull. 67.
- Miller, V. C. (1953). A quantitative geomorphic study of drainage basin characteristics.
- Pike, R. J. y Wilson, S. E. (1971). Elevation-relief ratio, hypsometric integral. GSA Bull. 82.
- Taylor, A. B. y Schwarz, H. E. (1952). Unit-hydrograph lag and peak flow related to basin
  characteristics. Trans. AGU 33.
- Gravelius (1914); López Cadenas de Llano y Mintegui (1987) para el rectángulo equivalente.
"""
from __future__ import annotations

import math

import numpy as np
from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import LineString, mapping
from shapely.ops import transform as transform_geometry

from .hydrograph import concentration_times

MAX_STREAM_FEATURES = 6000
PROFILE_POINTS = 160
TAYLOR_SCHWARZ_REACHES = 10
MIN_REACH_SLOPE = 1e-4


def default_threshold_km2(area_km2: float, cell_m2: float) -> float:
    """Umbral de área para iniciar un cauce: 0,1 km², reducido en cuencas pequeñas.

    Nunca menor que 25 celdas, para no confundir el ruido del DEM con cauces.
    """
    threshold = min(0.1, max(area_km2 / 50, 0.0))
    return max(threshold, 25 * cell_m2 / 1e6)


def _step_lengths(down: np.ndarray, width: int, cell: float, cells: np.ndarray) -> np.ndarray:
    target = down[cells]
    diagonal = (cells // width != target // width) & (cells % width != target % width)
    return np.where(diagonal, cell * math.sqrt(2), cell)


def _strahler(stream: np.ndarray, down: np.ndarray, accumulation: np.ndarray):
    """Orden de Strahler por celda de cauce y lista de entradas de cada celda."""
    cells = np.flatnonzero(stream)
    # La acumulación crece estrictamente aguas abajo: ordenar por ella procesa primero lo de arriba.
    cells = cells[np.argsort(accumulation[cells], kind="stable")]
    order = np.zeros(stream.size, dtype=np.int16)
    inflows: dict[int, list[int]] = {}
    for cell in cells:
        target = int(down[cell])
        if target >= 0 and stream[target]:
            inflows.setdefault(target, []).append(int(cell))
    for cell in cells:
        upstream = inflows.get(int(cell))
        if not upstream:
            order[cell] = 1
            continue
        orders = [int(order[u]) for u in upstream]
        top = max(orders)
        order[cell] = top + 1 if orders.count(top) >= 2 else top
    return cells, order, inflows


def drainage_network(terrain, mask: np.ndarray, outlet_index: int, threshold_km2: float,
                     to_geo: Transformer) -> tuple[dict, dict]:
    """Cauces dentro de la máscara con área drenada ≥ umbral, ordenados según Strahler."""
    cell = math.sqrt(abs(terrain.transform.determinant))
    cell_km2 = cell * cell / 1e6
    width = mask.shape[1]
    down = terrain.downstream.ravel()
    accumulation = terrain.accumulation.ravel()
    flat_mask = mask.ravel()
    stream = flat_mask & (accumulation * cell_km2 >= threshold_km2)
    stream[outlet_index] = True  # La salida siempre pertenece a la red.
    cells, order, inflows = _strahler(stream, down, accumulation)

    def inside(index: int) -> bool:
        return index >= 0 and bool(stream[index])

    # Cada segmento de Strahler empieza donde ninguna entrada tiene su mismo orden.
    starts = [int(c) for c in cells if all(order[u] != order[c] for u in inflows.get(int(c), []))]
    max_order = int(order[cells].max()) if cells.size else 0
    counts = np.zeros(max_order + 1, dtype=int)
    lengths = np.zeros(max_order + 1)
    features = []
    rows_all, cols_all = np.divmod(np.arange(stream.size), width)
    for start in starts:
        level = int(order[start])
        path = [start]
        current = start
        while True:
            nxt = int(down[current])
            if current == outlet_index or not inside(nxt):
                break
            path.append(nxt)
            if order[nxt] != level:
                break
            current = nxt
        own = [c for c in path if order[c] == level]
        steps = [c for c in own if c != outlet_index and inside(int(down[c]))]
        length_m = float(_step_lengths(down, width, cell, np.array(steps, dtype=np.int64)).sum()) if steps else 0.0
        counts[level] += 1
        lengths[level] += length_m
        if len(features) < MAX_STREAM_FEATURES and len(path) >= 2:
            index = np.array(path, dtype=np.int64)
            x = terrain.transform.a * (cols_all[index] + 0.5) + terrain.transform.c
            y = terrain.transform.e * (rows_all[index] + 0.5) + terrain.transform.f
            line = LineString(np.column_stack([x, y])).simplify(cell * 0.5)
            geo = transform_geometry(to_geo.transform, line)
            features.append({
                "type": "Feature",
                "geometry": mapping(geo),
                "properties": {
                    "orden": level,
                    "longitud_km": length_m / 1000,
                    "area_drenada_km2": float(accumulation[path[-1]] * cell_km2),
                },
            })
    features.sort(key=lambda feature: feature["properties"]["orden"])
    table = []
    for level in range(1, max_order + 1):
        mean = lengths[level] / counts[level] / 1000 if counts[level] else None
        table.append({
            "orden": level,
            "numero": int(counts[level]),
            "longitud_total_km": float(lengths[level] / 1000),
            "longitud_media_km": mean,
            "relacion_bifurcacion": (float(counts[level] / counts[level + 1])
                                     if level < max_order and counts[level + 1] else None),
        })
    for row, nxt in zip(table, table[1:]):
        row["relacion_longitudes"] = (nxt["longitud_media_km"] / row["longitud_media_km"]
                                      if row["longitud_media_km"] and nxt["longitud_media_km"] else None)
    if table:
        table[-1]["relacion_longitudes"] = None
    ratios = [row["relacion_bifurcacion"] for row in table if row["relacion_bifurcacion"]]
    # Rb ponderada (Schumm, 1956): cada razón pesa por el número de cauces de los dos órdenes.
    weights = [table[i]["numero"] + table[i + 1]["numero"] for i in range(len(table) - 1)
               if table[i]["relacion_bifurcacion"]]
    stats = {
        "umbral_km2": threshold_km2,
        "orden_maximo": max_order,
        "numero_cauces": int(counts.sum()),
        "longitud_total_km": float(lengths.sum() / 1000),
        "por_orden": table,
        "relacion_bifurcacion_media": float(np.mean(ratios)) if ratios else None,
        "relacion_bifurcacion_ponderada": (float(np.dot(ratios, weights) / sum(weights)) if ratios else None),
        "segmentos_dibujados": len(features),
        "segmentos_omitidos": max(0, len(starts) - len(features)),
    }
    return {"type": "FeatureCollection", "features": features}, stats


def _main_channel(terrain, length_to_outlet: np.ndarray, mask: np.ndarray, outlet_index: int,
                  to_geo: Transformer) -> dict:
    """Trayectoria de flujo más larga, perfil longitudinal y pendientes."""
    cell = math.sqrt(abs(terrain.transform.determinant))
    width = mask.shape[1]
    down = terrain.downstream.ravel()
    elevation = terrain.elevation.ravel()
    masked = np.where(mask.ravel(), length_to_outlet, -1)
    head = int(np.argmax(masked))
    path = [head]
    while path[-1] != outlet_index and down[path[-1]] >= 0 and len(path) < mask.size:
        path.append(int(down[path[-1]]))
    index = np.array(path, dtype=np.int64)
    steps = np.r_[0.0, _step_lengths(down, width, cell, index[:-1])]
    distance = np.cumsum(steps)
    z = elevation[index]
    z = np.where(np.isfinite(z), z, np.nan)
    # Envolvente no creciente aguas abajo: elimina contrapendientes del DSM (puentes, árboles).
    envelope = np.fmin.accumulate(np.nan_to_num(z, nan=np.inf))
    total = float(distance[-1])
    relief = float(envelope[0] - envelope[-1])
    rows, cols = np.divmod(index, width)
    x = terrain.transform.a * (cols + 0.5) + terrain.transform.c
    y = terrain.transform.e * (rows + 0.5) + terrain.transform.f
    straight = math.hypot(x[-1] - x[0], y[-1] - y[0])
    # Pendiente equivalente de Taylor-Schwarz con tramos de igual longitud.
    taylor = taylor_schwarz_slope(distance, envelope)
    # Pendiente 10-85 (desnivel entre el 10 % y el 85 % de la longitud desde la salida).
    from_outlet = total - distance
    z10, z85 = np.interp([0.10 * total, 0.85 * total], from_outlet[::-1], envelope[::-1])
    slope_1085 = (z85 - z10) / (0.75 * total) if total else None
    sample = np.linspace(0, total, min(PROFILE_POINTS, len(index))) if total else np.array([0.0])
    line = transform_geometry(to_geo.transform, LineString(np.column_stack([x, y])).simplify(cell * 0.5)) \
        if len(index) > 1 else None
    return {
        "longitud_km": total / 1000,
        "cota_cabecera_m": float(envelope[0]),
        "cota_salida_m": float(envelope[-1]),
        "desnivel_m": relief,
        "pendiente_media_pct": relief / total * 100 if total else None,
        "pendiente_taylor_schwarz_pct": float(taylor * 100) if taylor is not None else None,
        "pendiente_10_85_pct": float(slope_1085 * 100) if slope_1085 is not None else None,
        "sinuosidad": total / straight if straight else None,
        "perfil": {
            "distancia_km": (sample / 1000).round(4).tolist(),
            "cota_m": np.interp(sample, distance, envelope).round(2).tolist(),
            "cota_dem_m": np.interp(sample, distance, np.nan_to_num(z, nan=float(envelope[-1]))).round(2).tolist(),
        },
        "geometria": ({"type": "Feature", "geometry": mapping(line),
                       "properties": {"name": "Cauce principal (trayectoria de flujo más larga)"}} if line else None),
    }


def taylor_schwarz_slope(distance: np.ndarray, elevation: np.ndarray,
                         reaches: int = TAYLOR_SCHWARZ_REACHES) -> float | None:
    """S = [n / Σ (1/√Sᵢ)]² con n tramos de igual longitud (Taylor y Schwarz, 1952)."""
    total = float(distance[-1] - distance[0])
    if total <= 0:
        return None
    edges = np.linspace(distance[0], distance[-1], reaches + 1)
    z = np.interp(edges, distance, elevation)
    slopes = np.maximum((z[:-1] - z[1:]) / (total / reaches), MIN_REACH_SLOPE)
    return float((reaches / np.sum(1 / np.sqrt(slopes))) ** 2)


def _hypsometry(values: np.ndarray) -> dict:
    values = values[np.isfinite(values)]
    low, high = float(values.min()), float(values.max())
    span = high - low
    relative = np.linspace(0, 1, 21)
    levels = low + relative * span
    above = [(values >= level).mean() for level in levels]
    integral = (float(values.mean()) - low) / span if span else None
    if integral is None:
        stage = None
    elif integral > 0.6:
        stage = "Juventud (desequilibrio): relieve con gran potencial erosivo"
    elif integral >= 0.35:
        stage = "Madurez (equilibrio)"
    else:
        stage = "Senectud (monadnock): cuenca muy erosionada"
    bands = np.linspace(low, high, 11)
    histogram, _ = np.histogram(values, bands)
    return {
        "altura_relativa": relative.round(3).tolist(),
        "area_relativa_sobre": [round(float(a), 4) for a in above],
        "cotas_m": levels.round(1).tolist(),
        "integral_hipsometrica": integral,
        "etapa": stage,
        "cota_mediana_m": float(np.median(values)),
        "bandas_m": bands.round(1).tolist(),
        "frecuencia_pct": (histogram / values.size * 100).round(2).tolist(),
    }


def _gravelius_class(kc: float | None) -> str | None:
    if kc is None:
        return None
    if kc < 1.25:
        return "Clase I: casi redonda a oval redonda (crecidas rápidas y concentradas)"
    if kc < 1.5:
        return "Clase II: oval redonda a oval oblonga"
    if kc < 1.75:
        return "Clase III: oval oblonga a rectangular oblonga"
    return "Alargada (Kc ≥ 1,75): picos atenuados"


def _equivalent_rectangle(kc: float | None, area_km2: float):
    if not kc or kc < 1.128:
        return None, None
    root = math.sqrt(1 - (1.128 / kc) ** 2)
    base = kc * math.sqrt(area_km2) / 1.128
    return base * (1 + root), base * (1 - root)


def extended_morphometry(terrain, mask: np.ndarray, order: np.ndarray, basin_projected,
                         outlet_index: int, to_geo: Transformer, threshold_km2: float | None = None,
                         reference_streams_wkb: bytes | None = None, basin_geographic=None) -> dict:
    cell = math.sqrt(abs(terrain.transform.determinant))
    width = mask.shape[1]
    down = terrain.downstream.ravel()
    length = np.zeros(mask.size)
    for index in order[1:]:
        target = down[index]
        diagonal = (index // width != target // width) and (index % width != target % width)
        length[index] = length[target] + cell * (math.sqrt(2) if diagonal else 1.0)
    area_km2 = float(mask.sum()) * cell * cell / 1e6
    threshold = threshold_km2 if threshold_km2 else default_threshold_km2(area_km2, cell * cell)
    network, stats = drainage_network(terrain, mask, outlet_index, threshold, to_geo)
    channel = _main_channel(terrain, length, mask, outlet_index, to_geo)
    values = terrain.elevation[mask]
    hypsometry = _hypsometry(values)

    # Perímetro sin escalones: Douglas-Peucker con tolerancia de una celda.
    smooth = basin_projected.simplify(cell, preserve_topology=True)
    perimeter_raw = float(basin_projected.length) / 1000
    perimeter = float(smooth.length) / 1000
    rows, cols = np.divmod(np.arange(mask.size)[mask.ravel()], width)
    outlet_row, outlet_col = divmod(outlet_index, width)
    axial = float(np.hypot(rows - outlet_row, cols - outlet_col).max() * cell / 1000)
    kc = 0.282 * perimeter / math.sqrt(area_km2) if area_km2 else None
    long_side, short_side = _equivalent_rectangle(kc, area_km2)
    relief = float(np.nanmax(values) - np.nanmin(values))
    total_length = stats["longitud_total_km"]
    density = total_length / area_km2 if area_km2 else None

    reference = None
    if reference_streams_wkb is not None and basin_geographic is not None:
        to_grid = Transformer.from_crs(4326, terrain.crs, always_xy=True)
        clipped = from_wkb(reference_streams_wkb).intersection(basin_geographic)
        projected = transform_geometry(to_grid.transform, clipped)
        lines = [g for g in getattr(projected, "geoms", [projected]) if g.geom_type in ("LineString", "MultiLineString")]
        reference_km = sum(g.length for g in lines) / 1000
        reference = {
            "longitud_km": reference_km,
            "densidad_drenaje_km_km2": reference_km / area_km2 if area_km2 else None,
        }

    tc = None
    if channel["longitud_km"] > 0 and channel["desnivel_m"] > 0:
        tc = concentration_times(channel["longitud_km"], channel["desnivel_m"])

    def finite(value):
        return float(value) if value is not None and math.isfinite(value) else None

    shape_params = {
        "area_km2": area_km2,
        "perimetro_km": perimeter,
        "perimetro_escalonado_km": perimeter_raw,
        "longitud_axial_km": axial,
        "ancho_medio_km": area_km2 / axial if axial else None,
        "coeficiente_compacidad": kc,
        "clase_compacidad": _gravelius_class(kc),
        "factor_forma": area_km2 / axial**2 if axial else None,
        "relacion_circularidad": 4 * math.pi * area_km2 / perimeter**2 if perimeter else None,
        "relacion_elongacion": 2 * math.sqrt(area_km2 / math.pi) / axial if axial else None,
        "rectangulo_lado_mayor_km": long_side,
        "rectangulo_lado_menor_km": short_side,
    }
    relief_params = {
        "cota_maxima_m": float(np.nanmax(values)),
        "cota_minima_m": float(np.nanmin(values)),
        "cota_media_m": float(np.nanmean(values)),
        "relieve_m": relief,
        "relacion_relieve": relief / (axial * 1000) if axial else None,
        "numero_rugosidad": density * relief / 1000 if density else None,
    }
    network_params = {
        "densidad_drenaje_km_km2": density,
        "frecuencia_cauces_km2": stats["numero_cauces"] / area_km2 if area_km2 else None,
        "constante_mantenimiento_km2_km": 1 / density if density else None,
        "longitud_flujo_superficial_km": 1 / (2 * density) if density else None,
    }
    clean = lambda group: {k: (v if isinstance(v, str) or v is None else finite(v)) for k, v in group.items()}
    return {
        "forma": clean(shape_params),
        "relieve": clean(relief_params),
        "drenaje": {**clean(network_params), **stats, "referencia_cartografica": reference},
        "cauce_principal": channel,
        "hipsometria": hypsometry,
        "tiempo_concentracion": tc,
        "red": network,
        "notas": [
            f"Red derivada del DEM con D8: una celda es cauce si drena al menos {threshold:g} km². "
            "La densidad de drenaje, el número de cauces y las relaciones de Horton dependen de ese umbral.",
            "El perímetro se suaviza con Douglas-Peucker (tolerancia de una celda) para no sobrestimar "
            "Kc por el borde escalonado; el perímetro escalonado se reporta aparte.",
            "La longitud axial es la distancia en línea recta desde la salida a la celda más lejana de la cuenca.",
            "El perfil del cauce usa la envolvente no creciente del DEM original (quita contrapendientes "
            "del DSM por puentes o vegetación). Taylor-Schwarz usa 10 tramos de igual longitud.",
            "Tc se calcula con la longitud y el desnivel del cauce principal; NRCS requiere el CN y no se incluye aquí.",
        ],
    }
