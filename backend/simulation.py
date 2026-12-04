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


def _texture_cover(city: "Path", manifest: dict):
    """Clases de la textura urbana (PNG con paleta) como arreglo de índices y su transformación."""
    texture = manifest["textures"]["urban"]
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


@lru_cache(maxsize=1)
def simulation_grid(dem_path: str, city_dir: str, streams_wkb: bytes | None, burn_depth_m: float) -> dict:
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

    buffer = BytesIO()
    with MemoryFile() as memory:
        with memory.open(driver="GTiff", height=rows, width=columns, count=1, dtype="float32",
                         crs=crs, transform=transform, nodata=np.nan) as target:
            target.write(coarse.astype("float32"), 1)
        buffer.write(memory.read())
    terrain = _process(buffer.getvalue(), True, streams_wkb, burn_depth_m)

    classes, texture_transform = _texture_cover(city, manifest)
    lookup_cn = np.full(256, np.nan, dtype="float32")
    lookup_imp = np.full(256, np.nan, dtype="float32")
    for code, (cn, impervious, _label) in COVER_CN.items():
        lookup_cn[code] = cn
        lookup_imp[code] = 1.0 if impervious else 0.0
    cn = _resample_mean(lookup_cn[classes], texture_transform, (rows, columns), transform, crs)
    impervious = _resample_mean(lookup_imp[classes], texture_transform, (rows, columns), transform, crs)

    inside = np.isfinite(terrain.elevation)
    cn = np.where(inside & np.isfinite(cn), np.clip(np.round(cn), 30, 100), 0).astype(np.uint8)
    impervious = np.where(np.isfinite(impervious), impervious, 0.0)

    downstream = terrain.downstream.astype(np.int32)
    flat = downstream.ravel()
    index = np.arange(flat.size)
    has_target = flat >= 0
    target = np.where(has_target, flat, index)
    diagonal = (index // columns != target // columns) & (index % columns != target % columns)
    length = np.where(diagonal, CELL_M * np.sqrt(2), CELL_M)
    routed = terrain.conditioned.ravel()
    raw = terrain.elevation.ravel()
    with np.errstate(invalid="ignore"):
        drop = np.fmax(routed - routed[target], raw - raw[target])
    slope = np.clip(np.nan_to_num(drop / length, nan=MIN_SLOPE), MIN_SLOPE, 1.0)
    coefficient = np.where(impervious.ravel() >= 0.5, PAVED_COEFFICIENT, UNPAVED_COEFFICIENT)
    velocity = np.clip(coefficient * np.sqrt(slope), MIN_VELOCITY_M_S, MAX_VELOCITY_M_S)
    velocity = np.where(inside.ravel(), velocity, 0.0)
    flat[~inside.ravel()] = -1

    origin = manifest["origin"]
    return {
        "rows": rows,
        "columns": columns,
        "cell_m": CELL_M,
        # Esquina superior izquierda en coordenadas locales del gemelo 3D.
        "origin_local": [transform.c - origin["x"], transform.f - origin["y"]],
        "downstream": flat.astype("<i4"),
        "cn": cn.ravel(),
        "velocity_cm_s": np.round(velocity * 100).astype("<u2"),
        "impervious_pct": np.round(impervious.ravel() * 100).astype(np.uint8),
        "accumulation": terrain.accumulation.ravel(),
        "conditioning": terrain.conditioning,
    }


def grid_bytes(grid: dict) -> bytes:
    """Bloques consecutivos: receptor (int32), CN (uint8), velocidad (uint16, cm/s), % impermeable (uint8)."""
    return (grid["downstream"].tobytes() + grid["cn"].tobytes()
            + grid["velocity_cm_s"].tobytes() + grid["impervious_pct"].tobytes())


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
        "grid": {key: grid[key] for key in ("rows", "columns", "cell_m", "origin_local")},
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
        "assumptions": ASSUMPTIONS,
        "method": ("Exceso SCS-CN por celda (módulo científico, CN compuesto por coberturas) y tránsito "
                   "en el navegador por depósitos lineales en cascada sobre la red D8 de 8 m, con tiempo de "
                   "residencia L/V (velocidad TR-55). No es un modelo hidráulico 2D ni un mapa de inundación."),
    }
