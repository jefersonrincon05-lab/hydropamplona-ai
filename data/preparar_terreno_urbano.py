"""Genera el DTM de la cabecera y su red de drenaje a partir de la cartografía IGAC 1:1000.

Entrada: carpeta extraída de ``Carto1000_54518000_20250429_shp`` (IGAC, Colombia en Mapas).
Salidas en ``data/``:

- ``pamplona-dtm-cabecera-2m.tif``: DTM de 2 m (producto de referencia).
- ``pamplona-dtm-cabecera-4m.tif``: el mismo DTM promediado a 4 m, que cabe en el
  límite de celdas del análisis web.
- ``pamplona-drenaje-cabecera.geojson``: drenaje 1:1000 en EPSG:4326 para acondicionar
  el DTM (quema de cauces): líneas ``Drenaj_L`` (drenaje sencillo) y polígonos
  ``Drenaj_R`` (cauces de doble línea, entre ellos el río Pamplonita).
- ``pamplona-edificaciones-cabecera.geojson``: huellas de ``Constr_R`` en EPSG:4326, solo
  con la geometría y el código de dominio ``CTipo``. Se omiten ``CIdentif`` y ``CDescrip``.
  La fuente no trae alturas ni número de pisos.

Método: TIN lineal (triangulación de Delaunay) sobre los vértices de las curvas de
nivel ``CNivel`` (intervalo de 1 m), evaluado en el centro de cada celda y recortado
a la cobertura ``MDANMu``. Es el método más simple; produce aterrazamiento entre
curvas y no representa bordillos ni cunetas (docs/ciencia/12-evaluacion-datos-locales.md).

Datum vertical: no declarado en el paquete IGAC [verificar con el IGAC]. Las cotas se
conservan tal como vienen en ``CNAltura``; no se combinan con Copernicus (EGM2008).

Uso::

    python data/preparar_terreno_urbano.py /ruta/Carto1000_54518000_20250429_shp
"""

import argparse
import json
from pathlib import Path

import fiona
import numpy as np
import rasterio
import shapely
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import reproject
from scipy.interpolate import LinearNDInterpolator
from shapely import force_2d
from shapely.geometry import mapping, shape
from shapely.ops import transform as transform_geometry, unary_union

DIRECTORY = Path(__file__).resolve().parent
CRS = "EPSG:9377"
CREDIT = (
    "Instituto Geográfico Agustín Codazzi (IGAC), Cartografía básica 1:1000 de la cabecera "
    "de Pamplona (código 54518000, entrega 2025-04-29). Producto derivado: DTM por TIN."
)
LICENSE = "CC BY 4.0"
METADATA_URL = "https://metadatos.icde.gov.co/geonetwork/srv/api/records/6429b9d8-1c8d-4861-a6ec-f2e5bb436195"
VERTEX_STEP = 2  # Uno de cada dos vértices: separación típica ≤ 2 m, igual a la celda.


def contour_points(folder: Path) -> np.ndarray:
    points = []
    with fiona.open(folder / "CNivel.shp") as source:
        for record in source:
            height = float(record["properties"]["CNAltura"])
            coordinates = np.asarray(record["geometry"]["coordinates"], dtype=float)
            if coordinates.ndim != 2 or not np.isfinite(height):
                continue
            # La cota oficial es el atributo CNAltura; se usa en lugar de la Z del vértice.
            xy = coordinates[::VERTEX_STEP, :2]
            points.append(np.column_stack((xy, np.full(len(xy), height))))
    return np.vstack(points)


def coverage(folder: Path):
    with fiona.open(folder / "MDANMu.shp") as source:
        return force_2d(unary_union([shape(record["geometry"]) for record in source]))


def write_raster(path: Path, values: np.ndarray, transform, description: str) -> None:
    with rasterio.open(
        path, "w", driver="GTiff", height=values.shape[0], width=values.shape[1], count=1,
        dtype="float32", crs=CRS, transform=transform, nodata=np.nan,
        compress="deflate", predictor=3, tiled=True,
    ) as target:
        target.write(values.astype("float32"), 1)
        target.set_band_description(1, description)
        target.set_band_unit(1, "m")
        target.update_tags(
            fuente=CREDIT, licencia=LICENSE, metodo="TIN lineal de curvas CNivel (1 m)",
            metadatos_igac=METADATA_URL,
            datum_vertical="No declarado por la fuente [verificar]",
        )


def build_dtm(folder: Path, resolution_m: float = 2.0) -> None:
    points = contour_points(folder)
    area = coverage(folder)
    minx, miny, maxx, maxy = area.bounds
    minx, miny = np.floor(minx / 4) * 4, np.floor(miny / 4) * 4
    maxx, maxy = np.ceil(maxx / 4) * 4, np.ceil(maxy / 4) * 4
    width, height = int((maxx - minx) / resolution_m), int((maxy - miny) / resolution_m)
    transform = from_origin(minx, maxy, resolution_m, resolution_m)
    interpolator = LinearNDInterpolator(points[:, :2], points[:, 2])
    xs = minx + resolution_m * (np.arange(width) + 0.5)
    elevation = np.empty((height, width), dtype="float32")
    for row in range(height):  # Por filas para limitar la memoria.
        y = maxy - resolution_m * (row + 0.5)
        elevation[row] = interpolator(xs, np.full(width, y))
    inside = geometry_mask([area], (height, width), transform, invert=True)
    elevation[~inside] = np.nan
    write_raster(DIRECTORY / "pamplona-dtm-cabecera-2m.tif", elevation, transform,
                 "Elevación del terreno (DTM) de la cabecera, celda 2 m")

    coarse_transform = from_origin(minx, maxy, 2 * resolution_m, 2 * resolution_m)
    coarse = np.full((height // 2, width // 2), np.nan, dtype="float32")
    reproject(
        elevation, coarse, src_transform=transform, src_crs=CRS, src_nodata=np.nan,
        dst_transform=coarse_transform, dst_crs=CRS, dst_nodata=np.nan, resampling=Resampling.average,
    )
    write_raster(DIRECTORY / "pamplona-dtm-cabecera-4m.tif", coarse, coarse_transform,
                 "Elevación del terreno (DTM) de la cabecera, promedio a 4 m")
    print(f"DTM 2 m: {width}×{height}, {int(inside.sum())} celdas en la cobertura")


def build_drainage(folder: Path) -> None:
    to_geo = Transformer.from_crs(CRS, 4326, always_xy=True)
    features = []
    for layer, kind, field in (("Drenaj_L", "Drenaje sencillo (línea)", "DEstado"),
                               ("Drenaj_R", "Drenaje doble (polígono)", "DTipo")):
        with fiona.open(folder / f"{layer}.shp") as source:
            for record in source:
                geometry = force_2d(shape(record["geometry"])).simplify(0.5)
                geometry = shapely.set_precision(transform_geometry(to_geo.transform, geometry), 1e-7)
                features.append({
                    "type": "Feature",
                    "properties": {"capa_igac": layer, "tipo": kind,
                                   "codigo_dominio_igac": record["properties"][field]},
                    "geometry": mapping(geometry),
                })
    document = {
        "type": "FeatureCollection",
        "fuente": "IGAC, Cartografía básica 1:1000, capas Drenaj_L y Drenaj_R (cabecera de Pamplona, 54518000)",
        "licencia": LICENSE,
        "metadatos_igac": METADATA_URL,
        "nota": "Los códigos DEstado y DTipo son dominios IGAC; su significado se consulta en el catálogo de objetos.",
        "features": features,
    }
    (DIRECTORY / "pamplona-drenaje-cabecera.geojson").write_text(
        json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print(f"Drenaje: {len(features)} entidades")


def build_buildings(folder: Path) -> None:
    to_geo = Transformer.from_crs(CRS, 4326, always_xy=True)
    features = []
    with fiona.open(folder / "Constr_R.shp") as source:
        for record in source:
            geometry = force_2d(shape(record["geometry"])).simplify(0.3)
            if geometry.is_empty:
                continue
            # Seis decimales de grado ≈ 0,1 m: suficiente para huellas de 1:1000.
            geometry = shapely.transform(transform_geometry(to_geo.transform, geometry),
                                         lambda xy: np.round(xy, 6))
            features.append({
                "type": "Feature",
                "properties": {"codigo_dominio_igac": record["properties"]["CTipo"]},
                "geometry": mapping(geometry),
            })
    document = {
        "type": "FeatureCollection",
        "fuente": "IGAC, Cartografía básica 1:1000, capa Constr_R (cabecera de Pamplona, 54518000)",
        "licencia": LICENSE,
        "metadatos_igac": METADATA_URL,
        "nota": "Huellas sin altura: la fuente no informa altura ni pisos. CTipo es un dominio IGAC.",
        "features": features,
    }
    (DIRECTORY / "pamplona-edificaciones-cabecera.geojson").write_text(
        json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print(f"Edificaciones: {len(features)} huellas")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("carto1000", type=Path, help="Carpeta con los shapefiles IGAC 1:1000")
    folder = parser.parse_args().carto1000
    build_drainage(folder)
    build_buildings(folder)
    build_dtm(folder)


if __name__ == "__main__":
    main()
