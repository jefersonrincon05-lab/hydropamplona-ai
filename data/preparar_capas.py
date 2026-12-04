"""Prepara capas de Pamplona a partir de los archivos fuente de docs/fuentes.md."""

import argparse
import json
from math import ceil, floor
from pathlib import Path

import numpy as np
import rasterio
import shapefile
import shapely
from contourpy import contour_generator
from PIL import Image, PngImagePlugin
from pyproj import Geod, Transformer
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import Window
from rasterio.windows import from_bounds as window_from_bounds
from shapely.geometry import LineString, Point, box, mapping, shape

DIRECTORY = Path(__file__).resolve().parent
BOUNDS = (-72.85, 7.23, -72.5, 7.5)
CREDIT = (
    "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus "
    "Defence and Space GmbH 2014-2018 provided under COPERNICUS by the "
    "European Union and ESA; all rights reserved"
)
WORLD = (
    "© ESA WorldCover project / Contains modified Copernicus Sentinel data "
    "(2021) processed by ESA WorldCover consortium."
)
STATION_CREDIT = "IDEAM, Catálogo Nacional de Estaciones, CC BY-SA 4.0"
CLASSES = {
    10: ("Arbolado", "#006400"),
    20: ("Matorral", "#ffbb22"),
    30: ("Pastizal", "#ffff4c"),
    40: ("Cultivos", "#f096ff"),
    50: ("Área construida", "#fa0000"),
    60: ("Suelo desnudo o vegetación escasa", "#b4b4b4"),
    70: ("Nieve y hielo", "#f0f0f0"),
    80: ("Agua permanente", "#0064c8"),
    90: ("Humedal herbáceo", "#0096a0"),
    95: ("Manglar", "#00cf75"),
    100: ("Musgos y líquenes", "#fae6a0"),
}


def write_json(name, document):
    (DIRECTORY / name).write_text(
        json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def feature(geometry, **properties):
    return {"type": "Feature", "properties": properties, "geometry": mapping(geometry)}


def collection(name, features):
    write_json(name, {"type": "FeatureCollection", "features": features})


def layer_territory(inputs):
    source = json.loads((inputs / "muni-1.geojson").read_text())["features"]
    assert len(source) == 1 and source[0]["properties"]["mpcodigo"] == "54518"
    municipality = shape(source[0]["geometry"])
    assert municipality.is_valid and not municipality.is_empty
    collection("pamplona.geojson", [
        feature(
            municipality, nombre="Pamplona", departamento="Norte de Santander", codigo="54518",
            fuente="IGAC, Límites de las Entidades Territoriales (vía CAS)",
            licencia="CC BY 4.0",
            uso="Referencia cartográfica. La fuente restringe el cálculo preciso de áreas y distancias.",
        )
    ])
    urban_file = inputs / "urban" / "MGN_ANM_ZU"
    source = shapefile.Reader(str(urban_file), encoding="utf-8")
    transformer = Transformer.from_crs(4686, 4326, always_xy=True)
    urban = []
    for index, row in enumerate(source.iterRecords()):
        if row["MPIO_CDPMP"] == "54518" and row["CLAS_CCDGO"] == "1":
            geometry = shapely.transform(
                shape(source.shape(index).__geo_interface__), transformer.transform, interleaved=False
            )
            assert geometry.is_valid and not geometry.is_empty
            urban.append(feature(
                geometry, nombre="Cabecera censal de Pamplona", codigo=row["ZU_CDIVI"],
                fuente="Departamento Administrativo Nacional de Estadística - DANE: www.dane.gov.co",
                version=int(row["VERSION"]), licencia="CC BY 4.0",
            ))
    assert len(urban) == 1
    collection("pamplona-urbano.geojson", urban)
    return municipality


def layer_stations(inputs, municipality):
    records = json.loads((inputs / "stations-p.geojson").read_text())
    meteorological = {"Pluviométrica", "Climatológica Principal", "Agrometeorológica"}
    stations = []
    for row in records:
        if row["categoria"] in meteorological:
            position = Point(float(row["longitud"]), float(row["latitud"]))
            assert municipality.covers(position)
            stations.append(feature(
                position, nombre=row["nombre"].strip(), codigo=row["codigo"],
                categoria=row["categoria"], estado=row["estado"],
                fuente=STATION_CREDIT, licencia="CC BY-SA 4.0",
            ))
    assert stations
    collection("pamplona-estaciones.geojson", stations)


def layer_hydrography(inputs):
    extent = box(*BOUNDS)
    zones = json.loads((inputs / "subzone-abierta.geojson").read_text())["features"]
    features = []
    for zone in zones:
        fields = zone["properties"]
        geometry = shape(zone["geometry"]).intersection(extent)
        if geometry.geom_type in {"Polygon", "MultiPolygon"} and not geometry.is_empty:
            features.append(feature(
                shapely.set_precision(geometry, 0.000001), codigo=int(fields["cod_szh"]),
                nombre=fields["nom_szh"], zona=fields["nom_zh"],
                fuente="IDEAM, Zonificación Hidrográfica Colombia, Datos Abiertos (recorte)",
                licencia="CC BY-SA 4.0",
            ))
    assert len(features) == 4
    collection("pamplona-subzonas.geojson", features)
    channels = json.loads((inputs / "drain-all.geojson").read_text())["features"]
    features = []
    for channel in channels:
        fields = channel["properties"]
        geometry = shape(channel["geometry"]).intersection(extent).simplify(0.0001)
        if geometry.geom_type in {"LineString", "MultiLineString"} and not geometry.is_empty:
            features.append(feature(
                shapely.set_precision(geometry, 0.000001),
                codigo=fields["OBJECTID"], nombre=fields["NOMBRE_GEOGRAFICO"] or "",
                estado=fields["ESTADO_DRENAJE"],
            ))
    write_json("pamplona-hidrografia.geojson", {
        "type": "FeatureCollection", "features": features,
        "fuente": "IGAC, Cartografía básica vectorial 1:25.000, Drenaje Sencillo (recorte)",
        "licencia": "CC BY 4.0",
    })


def crop(source, bounds, name, credit, unit=None):
    with rasterio.open(source) as dataset:
        raw_window = window_from_bounds(*bounds, transform=dataset.transform)
        col = floor(round(raw_window.col_off, 8))
        row = floor(round(raw_window.row_off, 8))
        stop_col = ceil(round(raw_window.col_off + raw_window.width, 8))
        stop_row = ceil(round(raw_window.row_off + raw_window.height, 8))
        window = Window(col, row, stop_col - col, stop_row - row)
        pixels = dataset.read(1, window=window)
        transform = dataset.window_transform(window)
        profile = dataset.profile.copy()
    profile.update(
        driver="GTiff", width=pixels.shape[1], height=pixels.shape[0], transform=transform,
        tiled=True, compress="deflate", blockxsize=256, blockysize=256,
    )
    with rasterio.open(DIRECTORY / name, "w", **profile) as target:
        target.write(pixels, 1)
        target.update_tags(credit=credit)
        if unit:
            target.set_band_unit(1, unit)
    return pixels, transform


def save_png(name, pixels, credit):
    info = PngImagePlugin.PngInfo()
    info.add_itxt("Attribution", credit)
    Image.fromarray(pixels).save(DIRECTORY / name, pnginfo=info, optimize=True)


def reproject_for_map(values, source_transform, target_transform, size, resampling):
    target = np.zeros((size[1], size[0]), dtype=values.dtype)
    reproject(
        values, target, src_transform=source_transform, src_crs="EPSG:4326",
        dst_transform=target_transform, dst_crs="EPSG:3857", resampling=resampling,
    )
    return target


def raster_layers(inputs, municipality):
    dem, source_transform = crop(
        inputs / "glo30.tif", BOUNDS, "pamplona-dem.tif", CREDIT, "m"
    )
    assert np.isfinite(dem).all() and dem.min() > 0
    west, south, east, north = BOUNDS
    width = 660
    area = transform_bounds(4326, 3857, *BOUNDS)
    height = round(width * (area[3] - area[1]) / (area[2] - area[0]))
    target_transform = from_bounds(*area, width, height)
    size = width, height
    geod = Geod(ellps="WGS84")
    center_x, center_y = (west + east) / 2, (south + north) / 2
    _, _, spacing_x = geod.inv(center_x, center_y, center_x + source_transform.a, center_y)
    _, _, spacing_y = geod.inv(center_x, center_y, center_x, center_y - source_transform.e)
    gradient_y, gradient_x = np.gradient(dem, spacing_y, spacing_x)
    slope = np.degrees(np.arctan(np.hypot(gradient_y, gradient_x))).astype(np.float32)
    projected = reproject_for_map(dem, source_transform, target_transform, size, Resampling.bilinear)
    projected_slope = reproject_for_map(
        slope, source_transform, target_transform, size, Resampling.bilinear
    )
    gradient_y, gradient_x = np.gradient(projected, target_transform.a * 0.8)
    illumination = (1 + gradient_x - gradient_y) / np.sqrt(
        3 * (1 + np.square(gradient_x) + np.square(gradient_y))
    )
    ramp = (projected - dem.min()) / (dem.max() - dem.min())
    color = np.array([137, 169, 147]) + ramp[:, :, None] * [76, 61, 70]
    relief = np.multiply(color, 0.8 + illumination[:, :, None] * 0.24)
    save_png("pamplona-relieve.png", relief.clip(0, 255).astype("uint8"), CREDIT)
    slope_palette = np.array([[233, 246, 225], [151, 207, 149], [252, 218, 116],
                              [225, 129, 67], [161, 53, 86]])
    slope_rgbs = np.stack([
        np.interp(projected_slope, [0, 10, 25, 40, 65], slope_palette[:, channel])
        for channel in range(3)
    ], axis=-1)
    save_png("pamplona-pendientes.png", slope_rgbs.astype("uint8"), CREDIT)
    with rasterio.open(DIRECTORY / "pamplona-dem.tif") as dataset:
        dem_bounds = list(dataset.bounds)
    metadata = {
        "bounds": [[south, west], [north, east]],
        "dem_bounds_wsen": dem_bounds,
        "center": [center_y, center_x],
        "image_crs": "EPSG:3857",
        "dem_crs": "EPSG:4326",
        "vertical_datum": "EGM2008",
        "dem_resolution_arcsec": 1,
        "dem_domain_min_elevation_m": round(float(dem.min()), 2),
        "dem_domain_max_elevation_m": round(float(dem.max()), 2),
        "dem_citation": CREDIT,
        "land_cover_citation": WORLD,
        "slope_degrees_colors": [[value, "#%02x%02x%02x" % tuple(color)] for value, color in
                                 zip([0, 10, 25, 40, 65], slope_palette)],
    }
    x = source_transform.c + (np.arange(dem.shape[1]) + 0.5) * source_transform.a
    y = source_transform.f + (np.arange(dem.shape[0]) + 0.5) * source_transform.e
    cg = contour_generator(x=x[::2], y=y[::2], z=dem[::2, ::2])
    contours = []
    for elevation in range(1200, 4501, 100):
        for line in cg.lines(elevation):
            if len(line) < 2:
                continue
            clipped = LineString(line).intersection(municipality)
            if clipped.geom_type in {"LineString", "MultiLineString"} and not clipped.is_empty:
                contours.append(feature(
                    shapely.set_precision(clipped, 0.000001), elevacion_m=elevation, fuente=CREDIT
                ))
    collection("pamplona-curvas.geojson", contours)
    land, land_transform = crop(inputs / "landcover.tif", BOUNDS, "pamplona-cobertura.tif", WORLD)
    land_on_map = reproject_for_map(land, land_transform, target_transform, size, Resampling.nearest)
    palette = np.zeros((256, 4), dtype="uint8")
    present = set(np.unique(land).tolist())
    for key, (_, color) in CLASSES.items():
        palette[key] = [int(color[i:i+2], 16) for i in (1, 3, 5)] + [255]
    assert present.issubset({0, *CLASSES})
    save_png("pamplona-cobertura.png", palette[land_on_map], WORLD)
    metadata["land_cover_classes"] = [
        {"code": key, "name": name, "color": color}
        for key, (name, color) in CLASSES.items() if key in present
    ]
    mesh = projected[::9, ::9]
    write_json("pamplona-malla.json", {
        "elevations_m": mesh.round(0).tolist(), "bounds": metadata["bounds"], "source": CREDIT,
    })
    write_json("pamplona-metadatos.json", metadata)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    args = parser.parse_args()
    municipality = layer_territory(args.inputs)
    layer_stations(args.inputs, municipality)
    raster_layers(args.inputs, municipality)
    layer_hydrography(args.inputs)


if __name__ == "__main__":
    main()
