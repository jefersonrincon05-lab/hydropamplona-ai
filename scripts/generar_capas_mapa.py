"""Genera las capas raster del mapa 2D a la resolución completa de los datos.

- pamplona-relieve.png: sombreado multidireccional del DEM Copernicus GLO-30 a su resolución nativa
  (1 arcsec; antes se publicaba a la mitad). El navegador lo interpola al hacer zoom.
- pamplona-pendientes.png: pendiente en grados (diferencias centrales sobre la distancia geodésica de la
  celda) con una rampa sin blancos: los fondos de valle planos no deben confundirse con el mapa base.
- pamplona-cobertura.png: ESA WorldCover 10 m (paleta oficial, PNG con paleta).
Las filas se reproyectan a Web Mercator (EPSG:3857), que es como Leaflet estira una imagen entre sus límites.

Uso: python scripts/generar_capas_mapa.py  (lee y escribe en data/).
"""
import json
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

DATA = Path(__file__).resolve().parents[1] / "data"
SLOPE_COLORS = [[0, "#2f8f5b"], [5, "#7cbf5a"], [10, "#c9df6a"], [20, "#f5cf55"], [30, "#ec9440"], [45, "#cf4f2e"], [65, "#7e1f3f"]]


def hexrgb(value):
    return [int(value[i:i + 2], 16) for i in (1, 3, 5)]


def cell_size(dataset):
    """Tamaño de celda en metros (x, y) en la latitud central de un raster EPSG:4326."""
    lat = np.deg2rad((dataset.bounds.top + dataset.bounds.bottom) / 2)
    dy = dataset.res[1] * 111_320.0
    return dataset.res[0] * 111_320.0 * np.cos(lat), dy


def mercator_rows(values, top, bottom, nearest=False):
    """Reordena las filas de un raster EPSG:4326 para superponerlo en Leaflet (EPSG:3857) con los mismos límites."""
    rows = values.shape[0]
    merc = lambda lat: np.log(np.tan(np.pi / 4 + np.radians(lat) / 2))
    y = np.linspace(merc(top), merc(bottom), rows)
    lat = np.degrees(2 * np.arctan(np.exp(y)) - np.pi / 2)
    source = (top - lat) / (top - bottom) * rows - 0.5  # fila fuente fraccional (centros de celda)
    if nearest:
        return values[np.clip(np.rint(source).astype(int), 0, rows - 1)]
    low = np.clip(np.floor(source).astype(int), 0, rows - 1)
    high = np.clip(low + 1, 0, rows - 1)
    w = (source - low).clip(0, 1).reshape((-1,) + (1,) * (values.ndim - 1))
    return values[low] * (1 - w) + values[high] * w


def main():
    with rasterio.open(DATA / "pamplona-dem.tif") as dem:
        z = dem.read(1).astype("float64")
        nodata = dem.nodata
        dx, dy = cell_size(dem)
        top, bottom = dem.bounds.top, dem.bounds.bottom
    invalid = ~np.isfinite(z) | ((z == nodata) if nodata is not None else False)
    z = np.where(invalid, np.nanmedian(np.where(invalid, np.nan, z)), z)
    gy, gx = np.gradient(z, dy, dx)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    aspect = np.arctan2(-gx, gy)

    # Sombreado multidireccional (225°, 270°, 315°, 360° de azimut, 45° de altura).
    zen = np.radians(45)
    tan_slope = np.arctan(np.hypot(gx, gy))
    shade = np.zeros_like(z)
    for az, weight in ((315, 0.4), (270, 0.2), (360, 0.2), (225, 0.2)):
        a = np.radians(360 - az + 90)
        shade += weight * (np.cos(zen) * np.cos(tan_slope) + np.sin(zen) * np.sin(tan_slope) * np.cos(a - aspect))
    shade = np.clip(shade, 0, 1)
    dark, light = np.array([52.0, 74.0, 70.0]), np.array([236.0, 242.0, 234.0])  # tinte verde grisáceo del mapa
    hill = Image.fromarray(mercator_rows(dark + (light - dark) * shade[..., None], top, bottom).astype("uint8"), "RGB")
    hill.save(DATA / "pamplona-relieve.png", optimize=True)

    stops = np.array([value for value, _ in SLOPE_COLORS], dtype=float)
    colors = np.array([hexrgb(color) for _, color in SLOPE_COLORS], dtype=float)
    rgb = np.stack([np.interp(slope, stops, colors[:, c]) for c in range(3)], axis=-1)
    rgb *= (0.78 + 0.22 * shade)[..., None]  # relieve sutil bajo la pendiente
    Image.fromarray(mercator_rows(rgb, top, bottom).clip(0, 255).astype("uint8"), "RGB").save(
        DATA / "pamplona-pendientes.png", optimize=True)

    metadata = json.loads((DATA / "pamplona-metadatos.json").read_text(encoding="utf-8"))
    classes = {item["code"]: hexrgb(item["color"]) for item in metadata["land_cover_classes"]}
    with rasterio.open(DATA / "pamplona-cobertura.tif") as cover:
        codes = mercator_rows(cover.read(1), cover.bounds.top, cover.bounds.bottom, nearest=True)
    palette, lookup = [0, 0, 0], np.zeros(256, dtype="uint8")
    for index, (code, color) in enumerate(sorted(classes.items()), start=1):
        palette += color
        lookup[code] = index
    image = Image.fromarray(lookup[codes], "P")
    image.putpalette(palette + [0, 0, 0] * (256 - len(palette) // 3))
    image.info["transparency"] = 0
    image.save(DATA / "pamplona-cobertura.png", optimize=True, transparency=0)

    metadata["slope_degrees_colors"] = SLOPE_COLORS
    metadata["map_layers_note"] = ("Relieve y pendiente a partir del DEM Copernicus GLO-30 a resolución nativa (1 arcsec, ~30 m); "
                                   "cobertura ESA WorldCover a 10 m sin remuestrear.")
    (DATA / "pamplona-metadatos.json").write_text(json.dumps(metadata, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
