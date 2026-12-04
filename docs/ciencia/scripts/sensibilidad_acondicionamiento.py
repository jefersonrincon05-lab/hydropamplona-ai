"""Reproduce las tablas de sensibilidad de docs/ciencia/13-acondicionamiento-y-terreno-urbano.md.

Uso, desde la raíz del repositorio::

    python docs/ciencia/scripts/sensibilidad_acondicionamiento.py
"""

import json
import sys
from pathlib import Path

import numpy as np
from pyproj import Transformer
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt
from shapely import to_wkb
from shapely.geometry import shape
from shapely.ops import transform as transform_geometry, unary_union

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from backend.terrain import _process  # noqa: E402

DATA = ROOT / "data"


def load(name):
    return unary_union([shape(f["geometry"]) for f in json.loads((DATA / name).read_text())["features"]])


def masks(terrain, geometry):
    to_grid = Transformer.from_crs(4326, terrain.crs, always_xy=True)
    projected = transform_geometry(to_grid.transform, geometry)
    return rasterize([projected], out_shape=terrain.elevation.shape, transform=terrain.transform,
                     all_touched=projected.geom_type.endswith("Polygon")).astype(bool)


def municipality():
    print("\nDSM del municipio (30 m), drenaje IGAC 1:25 000")
    contents = (DATA / "pamplona-dem.tif").read_bytes()
    streams = load("pamplona-hidrografia.geojson")
    urban = load("pamplona-urbano.geojson")
    for condition, depth in [(False, 0.0), (True, 0.0), (True, 2.0), (True, 5.0), (True, 10.0), (True, 20.0)]:
        terrain = _process(contents, condition, to_wkb(streams) if depth else None, depth)
        cell_km2 = abs(terrain.transform.determinant) / 1e6
        size = abs(terrain.transform.a)
        stream_mask = masks(terrain, streams) & np.isfinite(terrain.elevation)
        distance = distance_transform_edt(~stream_mask) * size
        channels = terrain.accumulation * cell_km2 >= 1.0
        inside = masks(terrain, urban)
        print(f"acondicionar={condition!s:5} quema={depth:4} m  A_max={terrain.accumulation.max() * cell_km2:7.1f} km²  "
              f"A_max_cabecera={terrain.accumulation[inside].max() * cell_km2:5.1f} km²  "
              f"salidas={int(((terrain.direction == 0) & np.isfinite(terrain.elevation)).sum()):5d}  "
              f"concordancia={np.mean(distance[channels] <= 2 * size) * 100:5.1f} %  "
              f"rellenadas={terrain.conditioning.get('filled_cells', '-')}")


def urban_dtm():
    print("\nDTM de la cabecera (4 m), drenaje IGAC 1:1000")
    contents = (DATA / "pamplona-dtm-cabecera-4m.tif").read_bytes()
    streams = load("pamplona-drenaje-cabecera.geojson")
    for depth in (0.0, 1.0, 2.0):
        terrain = _process(contents, True, to_wkb(streams) if depth else None, depth)
        cell_km2 = abs(terrain.transform.determinant) / 1e6
        size = abs(terrain.transform.a)
        stream_mask = masks(terrain, streams) & np.isfinite(terrain.elevation)
        to_stream = distance_transform_edt(~stream_mask) * size
        row = [f"quema={depth} m"]
        for threshold in (0.01, 0.05, 0.2):
            channels = terrain.accumulation * cell_km2 >= threshold
            to_channel = distance_transform_edt(~channels) * size
            row.append(f"{threshold} km²: precisión {np.mean(to_stream[channels] <= 8) * 100:4.1f} % "
                       f"cobertura {np.mean(to_channel[stream_mask] <= 8) * 100:4.1f} %")
        print(" | ".join(row))


if __name__ == "__main__":
    municipality()
    urban_dtm()
