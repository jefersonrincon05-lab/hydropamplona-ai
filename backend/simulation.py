"""Malla y tabla de exceso para la simulación de lluvia-escorrentía de la cabecera.

Qué calcula el servidor:

- Una malla D8 de 8 m (promedio 2×2 del DTM IGAC de 4 m, acondicionada con la misma quema
  de cauces que el análisis de terreno) con el índice de la celda receptora de cada celda.
- Un número de curva (CN) compuesto por celda: promedio ponderado por área de los CN de las
  coberturas presentes (TR-55, cap. 2, CN compuesto). Las coberturas salen de la textura del
  gemelo 3D (capas IGAC 1:1000 sobre ESA WorldCover). **Supuesto:** grupo hidrológico de
  suelo C en toda la cabecera, porque no hay mapa de suelos a esta escala.
- La velocidad de flujo concentrado superficial de TR-55 (NRCS 1986, ap. F, fig. 3-1):
  V = 6,196·√S m/s en superficie pavimentada y V = 4,918·√S m/s sin pavimentar, con S la
  pendiente D8 (mínimo 0,5 %) y V limitada a 0,1–4 m/s.
- La tabla de lámina de exceso acumulada por CN y por intervalo, con ``scs_cn_depths`` del
  módulo científico (no se reimplementa la ecuación).

El tránsito celda a celda (depósito lineal explícito por celda) lo hace el navegador para
animarlo. No es un modelo hidráulico: no calcula profundidades, velocidades de inundación
ni remanso.
"""
import math
from functools import lru_cache
from io import BytesIO

import numpy as np
import rasterio
import rasterio.errors
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.transform import Affine
from rasterio.warp import reproject

from .scs_cn import scs_cn_depths

CELL_M = 8.0
MAX_VELOCITY_M_S = 4.0
MIN_VELOCITY_M_S = 0.1
MIN_SLOPE = 0.005
PAVED_COEFFICIENT = 6.196    # m/s, TR-55 (20,3282 ft/s)
UNPAVED_COEFFICIENT = 4.918  # m/s, TR-55 (16,1345 ft/s)
STEPS = 30

# Clase de la textura del gemelo 3D → (CN para suelo del grupo C, ¿impermeable?).
# Referencias TR-55, tabla 2-2a/2-2c (condición hidrológica «buena»).
COVER_CN = {
    1: (70, False, "Arbolado (WorldCover): bosque, condición buena"),
    2: (65, False, "Matorral (WorldCover): rastrojo, condición buena"),
    3: (74, False, "Pastizal (WorldCover): pastos, condición buena"),
    4: (85, False, "Cultivos (WorldCover): cultivo en hileras rectas, condición buena"),
    5: (98, True, "Área construida (WorldCover): superficie impermeable"),
    6: (91, False, "Suelo desnudo (WorldCover): áreas recién niveladas"),
    7: (98, True, "Nieve y hielo (WorldCover)"),
    8: (98, True, "Agua (WorldCover): lluvia directa sobre la lámina"),
    9: (90, False, "Humedal (WorldCover): suelo saturado (supuesto)"),
    10: (70, False, "Manglar (WorldCover)"),
    11: (74, False, "Musgos y líquenes (WorldCover)"),
    20: (70, False, "Bosque IGAC: condición buena"),
    21: (74, False, "Zona verde IGAC: espacio abierto, condición buena"),
    22: (98, True, "Zona dura IGAC: pavimentos y plazas"),
    23: (98, True, "Cuerpo de agua IGAC: lluvia directa sobre la lámina"),
    24: (98, True, "Huella de construcción IGAC: cubiertas"),
    25: (98, True, "Borde de vía IGAC"),
    26: (98, True, "Eje de vía IGAC"),
    27: (98, True, "Muro IGAC"),
    28: (98, True, "Puente IGAC"),
    29: (98, True, "Drenaje sencillo IGAC: cauce"),
}
ASSUMPTIONS = [
    "Grupo hidrológico de suelo C en toda la cabecera (no hay mapa de suelos 1:1000).",
    "CN compuesto por celda como promedio ponderado por área de las coberturas (TR-55).",
    "Coberturas: capas IGAC 1:1000 sobre ESA WorldCover 2021 a 10 m.",
    "Hietograma uniforme durante la duración elegida; lluvia espacialmente uniforme.",
    "Velocidad de flujo concentrado superficial de TR-55 en todas las celdas, incluidos los cauces "
    "(sin geometría de canal para aplicar Manning).",
    "Sin alcantarillado: la red de tuberías disponible (0,5 km) no es un inventario del sistema.",
]


REGIONAL_CELL_M = 30.0
REGIONAL_ASSUMPTIONS = [
    "Zona completa: DSM Copernicus GLO-30 (incluye vegetación y edificios) remuestreado a 30 m en EPSG:9377 "
    "sobre el recuadro de 18 × 18 km del visor; D8 con quema de los cauces IGAC 1:25 000.",
    "Coberturas ESA WorldCover 2021 (10 m) en toda la zona; dentro de la cabecera se usan las capas IGAC 1:1000.",
    "Grupo hidrológico de suelo C en toda la zona (no hay un mapa de suelos detallado).",
    "Las celdas del borde del recuadro entregan su caudal fuera del dominio: los ríos que entran desde fuera "
    "no traen caudal de aguas arriba.",
]


def _texture_cover(city: "Path", manifest: dict, key: str = "urban"):
    """Clases de una textura de cobertura del gemelo 3D (PNG con paleta) y su transformación."""
    texture = manifest["textures"][key]
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(city / texture["file"]) as source:
            classes = source.read(1)
    minx, _, _, maxy = texture["extent"]
    origin = manifest["origin"]
    pixel = texture["pixel_m"]
    transform = Affine(pixel, 0, minx + origin["x"], 0, -pixel, maxy + origin["y"])
    return classes, transform


def _resample_mean(values: np.ndarray, source_transform, shape, target_transform, crs) -> np.ndarray:
    target = np.full(shape, np.nan, dtype="float32")
    reproject(values.astype("float32"), target, src_transform=source_transform, src_crs=crs,
              src_nodata=np.nan, dst_transform=target_transform, dst_crs=crs, dst_nodata=np.nan,
              resampling=Resampling.average)
    return target


def _geotiff(values: np.ndarray, transform, crs) -> bytes:
    buffer = BytesIO()
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", height=values.shape[0], width=values.shape[1], count=1, dtype="float32",
                         crs=crs, transform=transform, nodata=np.nan) as target:
            target.write(values.astype("float32"), 1)
        buffer.write(memory.read())
    return buffer.getvalue()


def _assemble(terrain, transform, crs, cell_m: float, city, manifest: dict, cover_keys: list[str]) -> dict:
    """Malla de simulación: receptor D8, CN y % impermeable por cobertura, y velocidad TR-55 por celda.
    Las texturas de cover_keys se aplican en orden: una posterior reemplaza a la anterior donde tiene datos."""
    rows, columns = terrain.elevation.shape
    lookup_cn = np.full(256, np.nan, dtype="float32")
    lookup_imp = np.full(256, np.nan, dtype="float32")
    for code, (cn_value, impervious_flag, _label) in COVER_CN.items():
        lookup_cn[code] = cn_value
        lookup_imp[code] = 1.0 if impervious_flag else 0.0
    cn = np.full((rows, columns), np.nan, dtype="float32")
    impervious = np.full((rows, columns), np.nan, dtype="float32")
    for key in cover_keys:
        classes, texture_transform = _texture_cover(city, manifest, key)
        layer_cn = _resample_mean(lookup_cn[classes], texture_transform, (rows, columns), transform, crs)
        layer_imp = _resample_mean(lookup_imp[classes], texture_transform, (rows, columns), transform, crs)
        cn = np.where(np.isfinite(layer_cn), layer_cn, cn)
        impervious = np.where(np.isfinite(layer_imp), layer_imp, impervious)

    inside = np.isfinite(terrain.elevation)
    cn = np.where(inside & np.isfinite(cn), np.clip(np.round(cn), 30, 100), 0).astype(np.uint8)
    impervious = np.where(np.isfinite(impervious), impervious, 0.0)

    downstream = terrain.downstream.astype(np.int32)
    flat = downstream.ravel()
    index = np.arange(flat.size)
    has_target = flat >= 0
    target = np.where(has_target, flat, index)
    diagonal = (index // columns != target // columns) & (index % columns != target % columns)
    length = np.where(diagonal, cell_m * np.sqrt(2), cell_m)
    routed = terrain.conditioned.ravel()
    raw = terrain.elevation.ravel()
    with np.errstate(invalid="ignore"):
        drop = np.fmax(routed - routed[target], raw - raw[target])
    slope = np.clip(np.nan_to_num(drop / length, nan=MIN_SLOPE), MIN_SLOPE, 1.0)
    coefficient = np.where(impervious.ravel() >= 0.5, PAVED_COEFFICIENT, UNPAVED_COEFFICIENT)
    velocity = np.clip(coefficient * np.sqrt(slope), MIN_VELOCITY_M_S, MAX_VELOCITY_M_S)
    velocity = np.where(inside.ravel(), velocity, 0.0)
    flat[~inside.ravel() | (cn.ravel() == 0)] = -1
    flat[(flat >= 0) & (cn.ravel()[np.maximum(flat, 0)] == 0)] = -1

    # Tiempo de viaje hasta la salida del dominio (Σ L/V por el camino D8): define cuánto dura el vaciado.
    residence = np.where(velocity > 0, length / np.maximum(velocity, 1e-6), 0.0)
    order = np.argsort(-terrain.accumulation.ravel(), kind="stable")  # aguas abajo primero
    travel = np.zeros(flat.size)
    for i in order:
        j = flat[i]
        travel[i] = residence[i] + (travel[j] if j >= 0 else 0.0)
    active = cn.ravel() > 0
    drain_min = float(np.percentile(travel[active], 99) / 60) if active.any() else 75.0

    origin = manifest["origin"]
    return {
        "rows": rows,
        "columns": columns,
        "cell_m": cell_m,
        # Esquina superior izquierda en coordenadas locales del gemelo 3D.
        "origin_local": [transform.c - origin["x"], transform.f - origin["y"]],
        # Esquina superior izquierda absoluta y CRS, para exportar GeoTIFF y CSV georreferenciados.
        "origin_world": [float(transform.c), float(transform.f)],
        "crs_wkt": crs.to_wkt() if crs else None,
        "downstream": flat.astype("<i4"),
        "cn": cn.ravel(),
        "velocity_cm_s": np.round(velocity * 100).astype("<u2"),
        "impervious_pct": np.round(impervious.ravel() * 100).astype(np.uint8),
        "accumulation": terrain.accumulation.ravel(),
        "conditioning": terrain.conditioning,
        "drain_min": max(75.0, drain_min),
    }


@lru_cache(maxsize=1)
def simulation_grid(dem_path: str, city_dir: str, streams_wkb: bytes | None, burn_depth_m: float) -> dict:
    """Cabecera: DTM IGAC de 4 m promediado a 8 m."""
    from pathlib import Path

    from .terrain import _process

    city = Path(city_dir)
    import json
    manifest = json.loads((city / "manifest.json").read_text(encoding="utf-8"))
    with rasterio.open(dem_path) as source:
        fine = source.read(1).astype("float64")
        if source.nodata is not None and np.isfinite(source.nodata):
            fine[fine == source.nodata] = np.nan
        fine_transform, crs = source.transform, source.crs
    factor = int(round(CELL_M / fine_transform.a))
    rows, columns = -(-fine.shape[0] // factor), -(-fine.shape[1] // factor)
    padded = np.full((rows * factor, columns * factor), np.nan)
    padded[:fine.shape[0], :fine.shape[1]] = fine
    blocks = padded.reshape(rows, factor, columns, factor)
    with np.errstate(invalid="ignore"):
        valid = np.isfinite(blocks).sum(axis=(1, 3))
        coarse = np.where(valid > 0, np.nansum(blocks, axis=(1, 3)) / np.maximum(valid, 1), np.nan)
    transform = Affine(CELL_M, 0, fine_transform.c, 0, -CELL_M, fine_transform.f)
    terrain = _process(_geotiff(coarse, transform, crs), True, streams_wkb, burn_depth_m)
    return {**_assemble(terrain, transform, crs, CELL_M, city, manifest, ["urban"]), "dominio": "cabecera"}


@lru_cache(maxsize=1)
def regional_simulation_grid(dem_path: str, city_dir: str, streams_wkb: bytes | None, burn_depth_m: float) -> dict:
    """Zona completa: DSM Copernicus municipal reproyectado a 30 m sobre el recuadro regional del visor."""
    import json
    from pathlib import Path

    from rasterio.crs import CRS

    from .terrain import _process

    city = Path(city_dir)
    manifest = json.loads((city / "manifest.json").read_text(encoding="utf-8"))
    origin = manifest["origin"]
    minx, miny, maxx, maxy = manifest["textures"]["regional"]["extent"]
    crs = CRS.from_epsg(9377)
    columns = int(round((maxx - minx) / REGIONAL_CELL_M))
    rows = int(round((maxy - miny) / REGIONAL_CELL_M))
    transform = Affine(REGIONAL_CELL_M, 0, minx + origin["x"], 0, -REGIONAL_CELL_M, maxy + origin["y"])
    elevation = np.full((rows, columns), np.nan, dtype="float32")
    with rasterio.open(dem_path) as source:
        values = source.read(1).astype("float32")
        if source.nodata is not None and np.isfinite(source.nodata):
            values[values == source.nodata] = np.nan
        reproject(values, elevation, src_transform=source.transform, src_crs=source.crs, src_nodata=np.nan,
                  dst_transform=transform, dst_crs=crs, dst_nodata=np.nan, resampling=Resampling.bilinear)
    terrain = _process(_geotiff(elevation, transform, crs), True, streams_wkb, burn_depth_m)
    return {**_assemble(terrain, transform, crs, REGIONAL_CELL_M, city, manifest, ["regional", "urban"]),
            "dominio": "zona"}


def grid_bytes(grid: dict) -> bytes:
    """Bloques consecutivos: receptor (int32), CN (uint8), velocidad (uint16, cm/s), % impermeable (uint8)
    y área contribuyente en celdas (float32), esta última para dibujar la red de drenaje."""
    return (grid["downstream"].tobytes() + grid["cn"].tobytes()
            + grid["velocity_cm_s"].tobytes() + grid["impervious_pct"].tobytes()
            + np.asarray(grid["accumulation"], dtype="<f4").tobytes())


def rain_event(grid: dict, precipitation_mm: float, duration_min: float, moisture: str = "normal") -> dict:
    if not (0 < precipitation_mm <= 500):
        raise ValueError("La precipitación debe estar entre 0 y 500 mm.")
    if not (5 <= duration_min <= 1440):
        raise ValueError("La duración debe estar entre 5 y 1440 minutos.")
    values = np.unique(grid["cn"][grid["cn"] > 0])
    times = np.linspace(0, duration_min, STEPS + 1)
    cumulative_rain = precipitation_mm * times / duration_min
    depths = scs_cn_depths(cumulative_rain[:, None], values[None, :].astype(float), moisture=moisture)
    runoff = np.broadcast_to(depths["runoff_mm"], (times.size, values.size))
    counts = np.array([(grid["cn"] == value).sum() for value in values])
    cell_area = grid["cell_m"] ** 2
    area_m2 = float(counts.sum() * cell_area)
    rain_m3 = precipitation_mm / 1000 * area_m2
    runoff_m3 = float((runoff[-1] * counts).sum() / 1000 * cell_area)
    outlet = int(np.argmax(np.where(grid["cn"] > 0, grid["accumulation"], 0)))
    return {
        "precipitation_mm": precipitation_mm,
        "duration_min": duration_min,
        "moisture": moisture,
        "times_min": times.tolist(),
        "cumulative_rain_mm": cumulative_rain.tolist(),
        "cn_values": values.astype(int).tolist(),
        "cumulative_runoff_mm": np.round(runoff, 4).tolist(),
        "grid": {**{key: grid[key] for key in ("rows", "columns", "cell_m", "origin_local")},
                 "drain_min": grid.get("drain_min", 75.0), "dominio": grid.get("dominio", "cabecera")},
        "outlet_index": outlet,
        "summary": {
            "area_km2": area_m2 / 1e6,
            "rain_volume_m3": rain_m3,
            "runoff_volume_m3": runoff_m3,
            "runoff_coefficient": runoff_m3 / rain_m3 if rain_m3 else 0.0,
            "mean_cn": float((values * counts).sum() / counts.sum()),
            "impervious_pct": float(grid["impervious_pct"][grid["cn"] > 0].mean()),
        },
        "cover_cn": [{"clase": code, "cn": cn, "impermeable": imp, "descripcion": label}
                     for code, (cn, imp, label) in COVER_CN.items()],
        "assumptions": (REGIONAL_ASSUMPTIONS + ASSUMPTIONS[1:2] + ASSUMPTIONS[3:] if grid.get("dominio") == "zona"
                        else ASSUMPTIONS),
        "method": ("Exceso SCS-CN por celda (módulo científico, CN compuesto por coberturas) y tránsito "
                   f"por depósitos lineales en cascada sobre la red D8 de {grid['cell_m']:g} m, con tiempo de "
                   "residencia L/V (velocidad TR-55). No es un modelo hidráulico 2D ni un mapa de inundación."),
    }


# --- Escala cromática de la escorrentía (compartida con frontend/src/runoffScale.ts) ---
RUNOFF_RAMP = ["#D5F3FF", "#9ADCF5", "#4DB7E5", "#238CC7", "#125A96", "#062C54"]
RUNOFF_CLASSES = ["Muy baja", "Baja", "Moderada", "Media", "Alta", "Muy alta"]
SCALE_MIN_M3_S = 1e-4
FIXED_SCALE_MAX_M3_S = 10.0


def equilibrium_discharge(grid: dict, event: dict) -> float:
    """Cota superior estable del caudal por celda para el evento (m³/s).

    Es el caudal de equilibrio de la celda con mayor área contribuyente activa si toda su área
    generara el exceso del CN más alto a ritmo constante durante la tormenta:
    q_eq = (Q_máx / D) · A_máx. No depende de la animación, así que la escala no cambia durante el evento.
    """
    final = np.asarray(event["cumulative_runoff_mm"][-1], dtype=float)
    rate = float(final.max()) / 1000 / (event["duration_min"] * 60) if final.size else 0.0
    active = grid["cn"] > 0
    area = float(np.max(np.where(active, grid["accumulation"], 0))) * grid["cell_m"] ** 2
    return max(rate * area, SCALE_MIN_M3_S * 10)


def runoff_scale(grid: dict, event: dict, mode: str = "auto") -> dict:
    maximum = FIXED_SCALE_MAX_M3_S if mode == "fija" else equilibrium_discharge(grid, event)
    low, high = math.log10(SCALE_MIN_M3_S), math.log10(maximum)
    edges = [10 ** (low + (high - low) * k / len(RUNOFF_RAMP)) for k in range(len(RUNOFF_RAMP) + 1)]
    edges[0], edges[-1] = SCALE_MIN_M3_S, maximum  # extremos exactos, sin error de redondeo
    return {
        "variable": "Caudal de tránsito por celda (modelo conceptual de depósitos lineales)",
        "unidad": "m³/s",
        "normalizacion": "logarítmica (log10) entre el mínimo y el máximo de la escala",
        "modo": mode,
        "minimo": SCALE_MIN_M3_S,
        "maximo": maximum,
        "colores": RUNOFF_RAMP,
        "clases": [{"clase": name, "desde": edges[k], "hasta": edges[k + 1], "color": RUNOFF_RAMP[k]}
                   for k, name in enumerate(RUNOFF_CLASSES)],
        "criterio_maximo": ("Escala fija de 10 m³/s para comparar escenarios." if mode == "fija" else
                            "Caudal de equilibrio de la celda con mayor área contribuyente: (Q_máx/D)·A_máx."),
    }


def classify(values: np.ndarray, scale: dict) -> np.ndarray:
    """Índice de clase 0–5 por valor; −1 para valores bajo el mínimo de la escala."""
    edges = np.array([c["desde"] for c in scale["clases"]] + [scale["clases"][-1]["hasta"]])
    index = np.searchsorted(edges, values, side="right") - 1
    index = np.clip(index, -1, len(RUNOFF_RAMP) - 1)
    return np.where(values < edges[0], -1, index)


def route_event(grid: dict, event: dict, end_min: float | None = None, max_steps: int = 20_000) -> dict:
    """Tránsito por depósitos lineales: el mismo esquema que RunoffSim (frontend/src/rainsim.ts).

    Esquema de Jacobi: el volumen que sale de una celda llega a su receptora en el paso siguiente.
    """
    cn = grid["cn"]
    downstream = grid["downstream"].astype(np.int64)
    velocity = grid["velocity_cm_s"].astype(float) / 100
    n = cn.size
    cell = grid["cell_m"]
    area = cell * cell
    columns = grid["columns"]
    active = np.flatnonzero(cn > 0)
    index = np.arange(n)
    target = np.where(downstream >= 0, downstream, index)
    diagonal = (index // columns != target // columns) & (index % columns != target % columns)
    length = np.where(diagonal, cell * math.sqrt(2), cell)
    residence = length / np.maximum(0.05, velocity)
    # Paso máximo 5 s en celdas de 8 m, proporcional al tamaño de celda; nunca mayor que el menor L/V (f ≤ 1).
    dt = float(max(0.5, min(5.0 * grid["cell_m"] / 8.0, residence[active].min())))
    fraction = np.minimum(1.0, dt / residence)
    receives = (downstream >= 0) & (cn[np.maximum(downstream, 0)] > 0)
    lookup = {value: k for k, value in enumerate(event["cn_values"])}
    cn_index = np.array([lookup.get(int(v), -1) for v in cn[active]])
    times = np.asarray(event["times_min"], dtype=float) * 60
    table = np.asarray(event["cumulative_runoff_mm"], dtype=float)

    duration_s = event["duration_min"] * 60
    drain = event["grid"].get("drain_min", 75.0)
    end = (end_min * 60) if end_min else duration_s + drain * 60
    steps = min(max_steps, int(math.ceil(end / dt)))
    dt = end / steps if steps == max_steps else dt
    fraction = np.minimum(1.0, dt / residence)
    m = active.size
    position = np.full(n, -1, dtype=np.int64)
    position[active] = np.arange(m)
    storage = np.zeros(m)
    inflow = np.zeros(m)
    peak_a = np.zeros(m)
    peak_time_a = np.zeros(m)
    generated = exported = 0.0
    outlet = event["outlet_index"]
    hydrograph = []
    sample = max(1, steps // 400)
    act_fraction = fraction[active]
    act_target = downstream[active]
    act_receives = receives[active]
    target_position = position[act_target[act_receives]]
    t = 0.0
    clock = dt * np.arange(steps + 1)
    cumulative = np.column_stack([np.interp(clock, times, table[:, c]) for c in range(table.shape[1])])
    increments = np.diff(cumulative, axis=0) / 1000 * area
    safe_index = np.maximum(cn_index, 0)
    has_cn = cn_index >= 0
    k_outlet = np.searchsorted(active, outlet)
    outlet_active = k_outlet < active.size and active[k_outlet] == outlet
    for step in range(steps):
        local = np.where(has_cn, increments[step][safe_index], 0.0)
        generated += float(local.sum())
        volume = storage + inflow + local
        out = volume * act_fraction
        storage = volume - out
        q = out / dt
        better = q > peak_a
        peak_a[better] = q[better]
        peak_time_a[better] = t + dt
        nxt = np.bincount(target_position, weights=out[act_receives], minlength=m)
        exported += float(out[~act_receives].sum())
        inflow = nxt
        t += dt
        if step % sample == 0 or step == steps - 1:
            q_out = float(q[k_outlet]) if outlet_active else 0.0
            rain = event["precipitation_mm"] * min(1.0, t / duration_s)
            hydrograph.append((t / 60, q_out, rain))
    transit = float(storage.sum() + inflow.sum())
    peak = np.zeros(n)
    peak[active] = peak_a
    peak_time = np.zeros(n)
    peak_time[active] = peak_time_a
    return {
        "dt_s": dt, "steps": steps, "end_min": t / 60,
        "peak": peak, "peak_time_s": peak_time, "active": active,
        "hydrograph": hydrograph,
        "generated_m3": generated, "exported_m3": exported, "in_transit_m3": transit,
        "balance_error_pct": (generated - exported - transit) / generated * 100 if generated else 0.0,
    }


def simulation_summary(grid: dict, event: dict, scale_mode: str = "auto", top: int = 200) -> dict:
    """Resultados del tránsito para exportar: hidrograma en la salida, distribución por clase y celdas."""
    routed = route_event(grid, event)
    scale = runoff_scale(grid, event, scale_mode)
    active = routed["active"]
    peaks = routed["peak"][active]
    classes = classify(peaks, scale)
    cell_area = grid["cell_m"] ** 2
    distribution = []
    for k, item in enumerate(scale["clases"]):
        count = int((classes == k).sum())
        distribution.append({**item, "celdas": count, "area_km2": count * cell_area / 1e6,
                             "porcentaje": count / active.size * 100 if active.size else 0.0})
    below = int((classes < 0).sum())
    order = np.argsort(-peaks)[:top]
    columns = grid["columns"]
    ox, oy = grid["origin_local"]
    cells = []
    for i in order:
        index = int(active[i])
        row, column = divmod(index, columns)
        cells.append({
            "celda": index, "fila": row, "columna": column,
            "x_local_m": ox + (column + 0.5) * grid["cell_m"], "y_local_m": oy - (row + 0.5) * grid["cell_m"],
            "caudal_pico_m3_s": float(peaks[i]), "tiempo_pico_min": float(routed["peak_time_s"][index] / 60),
            "area_contribuyente_km2": float(grid["accumulation"][index] * cell_area / 1e6),
            "clase": RUNOFF_CLASSES[int(classes[i])] if classes[i] >= 0 else "Bajo el mínimo",
        })
    hydro = routed["hydrograph"]
    outlet_peak = max((q for _, q, _ in hydro), default=0.0)
    return {
        "evento": {key: event[key] for key in ("precipitation_mm", "duration_min", "moisture")},
        "intensidad_mm_h": event["precipitation_mm"] / event["duration_min"] * 60,
        "resumen_evento": event["summary"],
        "malla": {**event["grid"], "celdas_activas": int(active.size), "crs": "EPSG:9377 (local del gemelo 3D)",
                  "descripcion": ("Zona completa 18×18 km" if event["grid"].get("dominio") == "zona" else "Cabecera urbana")
                  + f", celdas de {event['grid']['cell_m']:g} m"},
        "paso_s": routed["dt_s"], "pasos": routed["steps"], "fin_min": routed["end_min"],
        "volumen_generado_m3": routed["generated_m3"], "volumen_salido_m3": routed["exported_m3"],
        "volumen_en_transito_m3": routed["in_transit_m3"], "error_balance_pct": routed["balance_error_pct"],
        "caudal_pico_salida_m3_s": outlet_peak,
        "tiempo_pico_salida_min": next((t for t, q, _ in hydro if q == outlet_peak), None),
        "caudal_pico_max_celda_m3_s": float(peaks.max()) if peaks.size else 0.0,
        "hidrograma": [{"t_min": t, "q_m3_s": q, "lluvia_acum_mm": p} for t, q, p in hydro],
        "escala": scale,
        "distribucion": distribution,
        "celdas_bajo_minimo": below,
        "celdas_mayor_caudal": cells,
        "_peak_grid": routed["peak"],
        "metodo": event["method"],
        "supuestos": event["assumptions"],
    }
