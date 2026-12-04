"""Genera los productos de visualización de la ciudad 3D de Pamplona (data/ciudad3d/).

Entradas:
- Carpeta de la Cartografía básica IGAC 1:1000 (``Carto1000_54518000_20250429_shp``).
- ``data/pamplona-dtm-cabecera-2m.tif`` y ``-4m.tif`` (DTM urbano, data/preparar_terreno_urbano.py).
- ``data/pamplona-dem.tif`` (Copernicus GLO-30, DSM regional, EGM2008).
- ``data/pamplona-cobertura.tif`` (ESA WorldCover 2021, 10 m).

Salidas (todas en EPSG:9377, coordenadas locales = x − x0, y − y0 del manifiesto):
- ``manifest.json``: origen, rejillas, codificación, clases, fuentes y advertencias.
- ``urbano-dtm-4m.bin``: DTM urbano, Uint16 little-endian en centímetros sobre ``offset``.
- ``regional-dsm-30m.bin``: DSM regional desplazado verticalmente (ver ``vertical_shift_m``),
  Uint16 en decímetros, con hueco bajo la cobertura del DTM urbano.
- ``urbano-cobertura.png``: textura de 1,25 m con capas IGAC sobre fondo WorldCover.
- ``regional-cobertura.png``: WorldCover a 10 m en la rejilla regional.
- ``edificaciones.json``: huellas IGAC ``Constr_R`` con cota mínima y máxima del terreno bajo
  cada huella. **Sin altura**: la fuente no la informa; la altura de extrusión es un parámetro
  del visor, rotulado como estimado.
- ``nombres.json``: nombres geográficos IGAC ``NGeogr`` (texto, códigos de categoría, cota).
- ``arboles.json``: copas individuales de ``Bosque`` (< 150 m²) como puntos con radio
  equivalente, para dibujar símbolos de árbol (altura simbólica, no medida).

El terreno científico (DTM de 2 m) y el acondicionado (backend/terrain.py) se conservan por
separado; estos archivos son solo para visualización.

Uso::

    python data/preparar_ciudad3d.py /ruta/Carto1000_54518000_20250429_shp
"""

import argparse
import json
from pathlib import Path

import fiona
import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.features import geometry_mask, rasterize
from rasterio.transform import from_origin
from rasterio.warp import reproject
from shapely import force_2d, make_valid
from shapely.geometry import shape
from shapely.ops import unary_union

DATA = Path(__file__).resolve().parent
OUT = DATA / "ciudad3d"
CRS = "EPSG:9377"
TEXTURE_M = 1.25
REGIONAL_HALF_M = 9_000  # Ventana regional de 18 km × 18 km centrada en la cabecera.
REGIONAL_M = 30.0
TREE_MAX_AREA_M2 = 150.0

# Clases de la textura. 1–11: ESA WorldCover (fondo); 20+: capas IGAC 1:1000.
CLASSES = {
    0: ("Sin datos", None),
    1: ("WorldCover · arbolado", "#6d8a58"),
    2: ("WorldCover · matorral", "#98a066"),
    3: ("WorldCover · pastizal", "#aab67d"),
    4: ("WorldCover · cultivos", "#c3bb80"),
    5: ("WorldCover · área construida (en la cabecera, sobre todo calles)", "#d3cfc8"),
    6: ("WorldCover · suelo desnudo", "#c8b899"),
    7: ("WorldCover · nieve y hielo", "#eeeeee"),
    8: ("WorldCover · agua", "#6b9bc3"),
    9: ("WorldCover · humedal", "#7ea499"),
    10: ("WorldCover · manglar", "#4f8a60"),
    11: ("WorldCover · musgos y líquenes", "#b9b99b"),
    20: ("IGAC · bosque y vegetación arbórea", "#4e7a3b"),
    21: ("IGAC · zona verde", "#8dbf62"),
    22: ("IGAC · zona dura", "#d2cdc3"),
    23: ("IGAC · cuerpo de agua (río, quebrada, depósito)", "#4a8cc8"),
    24: ("IGAC · huella de construcción", "#9a8878"),
    25: ("IGAC · borde de vía", "#575757"),
    26: ("IGAC · eje de vía", "#efe9da"),
    27: ("IGAC · muro", "#7a6e65"),
    28: ("IGAC · puente", "#d9a441"),
    29: ("IGAC · drenaje sencillo", "#3f86c9"),
}
WORLDCOVER = {10: 1, 20: 2, 30: 3, 40: 4, 50: 5, 60: 6, 70: 7, 80: 8, 90: 9, 95: 10, 100: 11}
CREDIT_IGAC = "IGAC, Cartografía básica 1:1000 de la cabecera de Pamplona (54518000, 2025-04-29), CC BY 4.0"
CREDIT_COP = (
    "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
    "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved"
)
CREDIT_WC = "© ESA WorldCover project / Contains modified Copernicus Sentinel data (2021), CC BY 4.0"


def geometries(folder: Path, name: str):
    with fiona.open(folder / f"{name}.shp") as source:
        for record in source:
            if record["geometry"] is None:
                continue
            geometry = make_valid(force_2d(shape(record["geometry"])))
            if not geometry.is_empty:
                yield geometry, dict(record["properties"])


def encode(values: np.ndarray, scale: float, offset: float) -> tuple[bytes, dict]:
    nodata = 65535
    encoded = np.full(values.shape, nodata, dtype="<u2")
    valid = np.isfinite(values)
    scaled = np.round((values[valid] - offset) / scale)
    assert scaled.min() >= 0 and scaled.max() < nodata, "Rango fuera de Uint16"
    encoded[valid] = scaled.astype("<u2")
    return encoded.tobytes(), {"dtype": "uint16-le", "scale": scale, "offset": offset, "nodata": nodata}


def palette_png(path: Path, classes: np.ndarray) -> None:
    image = Image.fromarray(classes.astype("uint8"), mode="P")
    palette = [0] * 768
    for index, (_, color) in CLASSES.items():
        if color:
            palette[index * 3:index * 3 + 3] = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    image.putpalette(palette)
    image.save(path, optimize=True, transparency=0)


def worldcover_on(grid_shape, transform) -> np.ndarray:
    with rasterio.open(DATA / "pamplona-cobertura.tif") as source:
        target = np.zeros(grid_shape, dtype="uint8")
        reproject(source.read(1), target, src_transform=source.transform, src_crs=source.crs,
                  dst_transform=transform, dst_crs=CRS, resampling=Resampling.nearest, src_nodata=0, dst_nodata=0)
    lookup = np.zeros(256, dtype="uint8")
    for code, index in WORLDCOVER.items():
        lookup[code] = index
    return lookup[target]


def sample(array: np.ndarray, transform, xs, ys) -> np.ndarray:
    inverse = ~transform
    columns, rows = inverse * (np.asarray(xs), np.asarray(ys))
    columns, rows = np.floor(columns).astype(int), np.floor(rows).astype(int)
    inside = (rows >= 0) & (rows < array.shape[0]) & (columns >= 0) & (columns < array.shape[1])
    values = np.full(len(columns), np.nan)
    values[inside] = array[rows[inside], columns[inside]]
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("carto1000", type=Path)
    folder = parser.parse_args().carto1000
    OUT.mkdir(exist_ok=True)

    # --- DTM urbano (4 m para visualización) -------------------------------------------
    with rasterio.open(DATA / "pamplona-dtm-cabecera-4m.tif") as source:
        urban = source.read(1).astype("float64")
        if source.nodata is not None and np.isfinite(source.nodata):
            urban[urban == source.nodata] = np.nan
        urban_transform = source.transform
    with rasterio.open(DATA / "pamplona-dtm-cabecera-2m.tif") as source:
        fine = source.read(1).astype("float64")
        fine_transform = source.transform
    height, width = urban.shape
    x0 = urban_transform.c + width * urban_transform.a / 2
    y0 = urban_transform.f + height * urban_transform.e / 2
    x0, y0 = round(x0), round(y0)
    urban_offset = float(np.floor(np.nanmin(urban)))
    payload, encoding = encode(urban, 0.01, urban_offset)
    (OUT / "urbano-dtm-4m.bin").write_bytes(payload)
    urban_grid = {
        "file": "urbano-dtm-4m.bin", "rows": height, "columns": width,
        "transform": [urban_transform.a, 0, urban_transform.c - x0, 0, urban_transform.e, urban_transform.f - y0],
        "encoding": encoding, "min_m": float(np.nanmin(urban)), "max_m": float(np.nanmax(urban)),
        "source": "DTM IGAC 1:1000 por TIN lineal (2 m), promediado a 4 m para visualización",
        "vertical_datum": "No declarado por la fuente [verificar con el IGAC]",
    }
    coverage = np.isfinite(urban)

    # --- Textura urbana de 1,25 m -------------------------------------------------------
    texture_transform = from_origin(urban_transform.c, urban_transform.f, TEXTURE_M, TEXTURE_M)
    tex_shape = (round(height * 4 / TEXTURE_M), round(width * 4 / TEXTURE_M))
    texture = worldcover_on(tex_shape, texture_transform)
    layers = [
        ("Bosque", 20, False), ("ZVerde", 21, False), ("ZDura", 22, False), ("Constr_R", 24, False),
        ("Drenaj_R", 23, True), ("DAgua_R", 23, True), ("Drenaj_L", 29, False), ("Via", 26, False),
        ("LVia", 25, False), ("Muro", 27, False), ("Puente_L", 28, True),
    ]
    for name, value, touched in layers:
        shapes = [(geometry, value) for geometry, _ in geometries(folder, name)]
        if shapes:
            burned = rasterize(shapes, out_shape=tex_shape, transform=texture_transform, fill=0,
                               all_touched=touched, dtype="uint8")
            texture = np.where(burned > 0, burned, texture)
    # La textura cubre la rejilla del DTM; fuera de la cobertura la malla no tiene triángulos.
    palette_png(OUT / "urbano-cobertura.png", texture)

    # --- DSM regional con hueco urbano y desfase vertical medido -----------------------
    regional_transform = from_origin(x0 - REGIONAL_HALF_M, y0 + REGIONAL_HALF_M, REGIONAL_M, REGIONAL_M)
    side = int(2 * REGIONAL_HALF_M / REGIONAL_M)
    regional = np.full((side, side), np.nan)
    with rasterio.open(DATA / "pamplona-dem.tif") as source:
        reproject(source.read(1).astype("float64"), regional, src_transform=source.transform, src_crs=source.crs,
                  src_nodata=source.nodata, dst_transform=regional_transform, dst_crs=CRS,
                  dst_nodata=np.nan, resampling=Resampling.bilinear)
    # Desfase: mediana de DSM − DTM en celdas de traslape que WorldCover no clasifica como
    # arbolado ni construido (reduce el efecto de vegetación y edificios del DSM).
    dtm_on_regional = np.full_like(regional, np.nan)
    reproject(urban, dtm_on_regional, src_transform=urban_transform, src_crs=CRS, src_nodata=np.nan,
              dst_transform=regional_transform, dst_crs=CRS, dst_nodata=np.nan, resampling=Resampling.average)
    cover_regional = worldcover_on(regional.shape, regional_transform)
    open_ground = ~np.isin(cover_regional, [WORLDCOVER[10], WORLDCOVER[50]])
    difference = (regional - dtm_on_regional)[np.isfinite(regional) & np.isfinite(dtm_on_regional) & open_ground]
    shift = float(np.median(difference))
    regional_shifted = regional - shift
    # Hueco donde la celda regional cae completa bajo el DTM urbano (evita superposición).
    fraction = np.zeros_like(regional, dtype="float32")
    reproject(coverage.astype("float32"), fraction,
              src_transform=urban_transform, src_crs=CRS, dst_transform=regional_transform, dst_crs=CRS,
              resampling=Resampling.average)
    full = fraction > 0.999
    regional_shifted[full] = np.nan
    regional_offset = float(np.floor(np.nanmin(regional_shifted)))
    payload, regional_encoding = encode(regional_shifted, 0.1, regional_offset)
    (OUT / "regional-dsm-30m.bin").write_bytes(payload)
    regional_grid = {
        "file": "regional-dsm-30m.bin", "rows": side, "columns": side,
        "transform": [REGIONAL_M, 0, -REGIONAL_HALF_M, 0, -REGIONAL_M, REGIONAL_HALF_M],
        "encoding": regional_encoding,
        "min_m": float(np.nanmin(regional_shifted)), "max_m": float(np.nanmax(regional_shifted)),
        "source": "Copernicus GLO-30 (DSM, EGM2008), reproyectado a 30 m",
        "vertical_shift_m": -shift,
        "vertical_shift_note": (
            f"Se restaron {shift:.2f} m: mediana de DSM − DTM urbano en {difference.size} celdas de traslape "
            "sin arbolado ni construcción según WorldCover. Es una alineación visual, no una transformación "
            "geodésica entre datums; el DSM incluye vegetación y edificios."
        ),
        "hole": "Celdas totalmente cubiertas por el DTM urbano",
    }
    regional_texture_transform = from_origin(x0 - REGIONAL_HALF_M, y0 + REGIONAL_HALF_M, 10, 10)
    regional_texture = worldcover_on((side * 3, side * 3), regional_texture_transform)
    palette_png(OUT / "regional-cobertura.png", regional_texture)

    # --- Edificaciones -----------------------------------------------------------------
    buildings, skipped = [], 0
    for geometry, properties in geometries(folder, "Constr_R"):
        for polygon in getattr(geometry, "geoms", [geometry]):
            if polygon.geom_type != "Polygon" or polygon.area < 1:
                continue
            polygon = polygon.simplify(0.15)
            boundary = polygon.exterior.segmentize(2.0)
            xs, ys = np.asarray(boundary.coords).T
            centroid = polygon.representative_point()
            z = sample(fine, fine_transform, np.append(xs, centroid.x), np.append(ys, centroid.y))
            if not np.isfinite(z).all():
                skipped += 1
                continue
            rings = [polygon.exterior] + list(polygon.interiors)
            buildings.append({
                "r": [[[round(x - x0, 1), round(y - y0, 1)] for x, y in ring.coords[:-1]] for ring in rings],
                "z0": round(float(z.min()), 2),
                "z1": round(float(z.max()), 2),
                "a": round(polygon.area, 1),
                "t": properties.get("CTipo"),
                **({"d": properties["CDescrip"]} if properties.get("CDescrip") else {}),
            })
    (OUT / "edificaciones.json").write_text(json.dumps({
        "fuente": CREDIT_IGAC + ", capa Constr_R",
        "campos": {
            "r": "anillos (exterior y huecos) en metros locales",
            "z0": "cota mínima del DTM de 2 m bajo la huella (m)",
            "z1": "cota máxima del DTM de 2 m bajo la huella (m)",
            "a": "área de la huella (m²)",
            "t": "CTipo (código de dominio IGAC; significado en el catálogo de objetos)",
            "d": "CDescrip de la fuente, si existe",
        },
        "altura": "No informada por la fuente. El visor extruye una altura estimada configurable.",
        "omitidas_fuera_del_dtm": skipped,
        "edificaciones": buildings,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # --- Nombres geográficos -----------------------------------------------------------
    names = []
    with fiona.open(folder / "NGeogr.shp") as source:
        for record in source:
            x, y = record["geometry"]["coordinates"][:2]
            z = sample(fine, fine_transform, [x], [y])[0]
            text = record["properties"]["NGNPrincip"]
            if not text:
                continue
            names.append({
                "n": text, "x": round(x - x0, 1), "y": round(y - y0, 1),
                "z": round(float(z), 1) if np.isfinite(z) else None,
                "c": record["properties"]["NGCategori"], "s": record["properties"]["NGSubcateg"],
            })
    (OUT / "nombres.json").write_text(json.dumps({
        "fuente": CREDIT_IGAC + ", capa NGeogr",
        "campos": {"n": "nombre principal", "c": "NGCategori (código IGAC)", "s": "NGSubcateg (código IGAC)"},
        "nombres": names,
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # --- Árboles individuales (símbolos) -----------------------------------------------
    trees = []
    for geometry, _ in geometries(folder, "Bosque"):
        if geometry.area >= TREE_MAX_AREA_M2:
            continue
        point = geometry.representative_point()
        z = sample(fine, fine_transform, [point.x], [point.y])[0]
        if np.isfinite(z):
            trees.append([round(point.x - x0, 1), round(point.y - y0, 1), round(float(z), 1),
                          round(float(np.sqrt(geometry.area / np.pi)), 1)])
    (OUT / "arboles.json").write_text(json.dumps({
        "fuente": CREDIT_IGAC + ", capa Bosque (polígonos < 150 m²)",
        "campos": ["x", "y", "cota del terreno (m)", "radio equivalente de la copa (m)"],
        "nota": "Símbolos: la altura dibujada es simbólica; la fuente no informa alturas de árboles.",
        "arboles": trees,
    }, separators=(",", ":")), encoding="utf-8")

    to_geo = Transformer.from_crs(CRS, 4326, always_xy=True)
    lon0, lat0 = to_geo.transform(x0, y0)
    # Ajustes afines local ↔ lon/lat sobre la ventana regional, para situar capas WGS84
    # (cuencas de la API) y para mostrar coordenadas geográficas en el visor.
    grid_x, grid_y = np.meshgrid(np.linspace(-REGIONAL_HALF_M, REGIONAL_HALF_M, 31),
                                 np.linspace(-REGIONAL_HALF_M, REGIONAL_HALF_M, 31))
    gx, gy = grid_x.ravel(), grid_y.ravel()
    lon, lat = to_geo.transform(gx + x0, gy + y0)
    ones = np.ones_like(gx)
    to_local_x, *_ = np.linalg.lstsq(np.column_stack((lon, lat, ones)), gx, rcond=None)
    to_local_y, *_ = np.linalg.lstsq(np.column_stack((lon, lat, ones)), gy, rcond=None)
    to_lon, *_ = np.linalg.lstsq(np.column_stack((gx, gy, ones)), lon, rcond=None)
    to_lat, *_ = np.linalg.lstsq(np.column_stack((gx, gy, ones)), lat, rcond=None)
    design = np.column_stack((lon, lat, ones))
    fit_error = float(np.hypot(design @ to_local_x - gx, design @ to_local_y - gy).max())
    manifest = {
        "version": 1,
        "crs": CRS,
        "origin": {"x": x0, "y": y0, "longitude": lon0, "latitude": lat0},
        "geo_to_local": [*map(float, to_local_x), *map(float, to_local_y)],
        "local_to_geo": [*map(float, to_lon), *map(float, to_lat)],
        "geo_fit_max_error_m": fit_error,
        "urban_terrain": urban_grid,
        "regional_terrain": regional_grid,
        "textures": {
            "urban": {"file": "urbano-cobertura.png", "pixel_m": TEXTURE_M,
                      "extent": [urban_transform.c - x0, urban_transform.f - y0 + urban_transform.e * height,
                                 urban_transform.c - x0 + urban_transform.a * width, urban_transform.f - y0]},
            "regional": {"file": "regional-cobertura.png", "pixel_m": 10,
                         "extent": [-REGIONAL_HALF_M, -REGIONAL_HALF_M, REGIONAL_HALF_M, REGIONAL_HALF_M]},
        },
        "classes": [{"index": index, "name": name, "color": color} for index, (name, color) in CLASSES.items() if color],
        "buildings": {"file": "edificaciones.json", "count": len(buildings), "height": "estimada (configurable)"},
        "names": {"file": "nombres.json", "count": len(names)},
        "trees": {"file": "arboles.json", "count": len(trees)},
        "credits": [CREDIT_IGAC, CREDIT_COP, CREDIT_WC],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("origin", "buildings", "names", "trees")}, ensure_ascii=False))
    print("desfase vertical regional", shift, "celdas", difference.size)


if __name__ == "__main__":
    main()
