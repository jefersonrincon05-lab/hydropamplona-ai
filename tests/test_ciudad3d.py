"""Coherencia del gemelo urbano 3D (data/ciudad3d) y del indicador de versión."""
import json

import numpy as np
import pytest
import rasterio
from fastapi.testclient import TestClient
from pyproj import Transformer

from backend import app as application
from backend.app import DATA, app

client = TestClient(app)
CITY = DATA / "ciudad3d"


@pytest.fixture(scope="module")
def manifest():
    response = client.get("/data/ciudad3d/manifest.json")
    assert response.status_code == 200
    return response.json()


def decode(info):
    raw = np.frombuffer(client.get(f"/data/ciudad3d/{info['file']}").content, dtype="<u2")
    assert raw.size == info["rows"] * info["columns"]
    encoding = info["encoding"]
    values = encoding["offset"] + raw.astype(float) * encoding["scale"]
    values[raw == encoding["nodata"]] = np.nan
    return values.reshape(info["rows"], info["columns"])


def test_only_listed_files_are_served():
    assert client.get("/data/ciudad3d/..%2Fpamplona.geojson").status_code == 404
    assert client.get("/data/ciudad3d/inexistente.json").status_code == 404
    for name in application.CITY3D_FILES:
        assert (CITY / name).is_file(), name


def test_urban_terrain_matches_the_bundled_4m_dtm(manifest):
    info = manifest["urban_terrain"]
    heights = decode(info)
    with rasterio.open(DATA / "pamplona-dtm-cabecera-4m.tif") as source:
        reference = source.read(1)
        transform = source.transform
    a, _, c, _, e, f = info["transform"]
    assert a == transform.a and e == transform.e
    # El origen local más la traslación del manifiesto reproduce la georreferencia del GeoTIFF.
    assert c + manifest["origin"]["x"] == pytest.approx(transform.c)
    assert f + manifest["origin"]["y"] == pytest.approx(transform.f)
    assert heights.shape == reference.shape
    valid = np.isfinite(reference)
    assert np.array_equal(valid, np.isfinite(heights))
    # Codificación al centímetro.
    assert np.nanmax(np.abs(heights - reference)) <= info["encoding"]["scale"] / 2 + 1e-3


def test_regional_terrain_documents_its_vertical_shift(manifest):
    info = manifest["regional_terrain"]
    heights = decode(info)
    assert np.isfinite(heights).mean() > 0.9
    assert abs(info["vertical_shift_m"]) < 10
    assert "no una transformación geodésica" in info["vertical_shift_note"]


def test_geographic_fits_agree_with_pyproj(manifest):
    to_geo = Transformer.from_crs(manifest["crs"], 4326, always_xy=True)
    rng = np.random.default_rng(7)
    local = rng.uniform(-8000, 8000, size=(50, 2))
    lon, lat = to_geo.transform(local[:, 0] + manifest["origin"]["x"], local[:, 1] + manifest["origin"]["y"])
    g = manifest["geo_to_local"]
    x = g[0] * lon + g[1] * lat + g[2]
    y = g[3] * lon + g[4] * lat + g[5]
    assert np.hypot(x - local[:, 0], y - local[:, 1]).max() < max(2.0, manifest["geo_fit_max_error_m"] + 0.1)
    inverse = manifest["local_to_geo"]
    lon_fit = inverse[0] * local[:, 0] + inverse[1] * local[:, 1] + inverse[2]
    assert np.abs(lon_fit - lon).max() < 2e-5  # ≈ 2 m


def test_buildings_are_real_footprints_without_invented_heights(manifest):
    document = client.get("/data/ciudad3d/edificaciones.json").json()
    buildings = document["edificaciones"]
    assert len(buildings) == manifest["buildings"]["count"] > 4000
    assert "No informada por la fuente" in document["altura"]
    minx, miny, maxx, maxy = manifest["textures"]["urban"]["extent"]
    for building in buildings:
        assert set(building) <= {"r", "z0", "z1", "a", "t", "d"}  # sin altura ni identificadores
        assert building["z0"] <= building["z1"]
        ring = np.asarray(building["r"][0])
        assert ring.shape[1] == 2 and len(ring) >= 3
        assert minx <= ring[:, 0].min() and ring[:, 0].max() <= maxx
        assert miny <= ring[:, 1].min() and ring[:, 1].max() <= maxy


def test_trees_and_names_lie_inside_the_model(manifest):
    minx, miny, maxx, maxy = manifest["textures"]["urban"]["extent"]
    trees = np.asarray(client.get("/data/ciudad3d/arboles.json").json()["arboles"])
    assert len(trees) == manifest["trees"]["count"]
    assert (trees[:, 0] >= minx).all() and (trees[:, 0] <= maxx).all()
    names = client.get("/data/ciudad3d/nombres.json").json()["nombres"]
    assert any(name["n"] == "Río Pamplonita" for name in names)
    assert all(set(name) == {"n", "x", "y", "z", "c", "s"} for name in names)


def test_credits_cover_every_source(manifest):
    credits = " ".join(manifest["credits"])
    for source in ("IGAC", "Copernicus", "WorldCover"):
        assert source in credits


def test_version_reports_commit_build_and_engine(monkeypatch):
    application.build_info.cache_clear()
    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "abc1234def")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    try:
        data = client.get("/api/version").json()
    finally:
        application.build_info.cache_clear()
    assert data["commit"] == "abc1234def"
    assert data["platform"] == "Railway"
    assert data["version"] == app.version
    engine = data["motor_cientifico"]
    assert engine["hidraulica_2d"] is False
    assert all(module["disponible"] for module in engine["modulos"].values())
    json.dumps(data)
