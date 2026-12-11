"""Paquete ZIP de la exportación integral y serialización JSON de la instantánea.

Todos los archivos del paquete se generan a partir de la misma instantánea (mismo identificador de
escenario) y se describen en metadata.json con su tamaño y su huella SHA-256. Los datos espaciales
voluminosos (intensidad celda a celda, caudal pico en GeoTIFF y capas vectoriales) van aquí, no en
el libro de Excel.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import zipfile

import numpy as np

FILE_DESCRIPTIONS = {
    "xlsx": "Libro de Excel de 16 hojas con tablas, ecuaciones y gráficos editables",
    "pdf": "Memoria de cálculo hidrológico (secciones 1–27)",
    "json": "Instantánea completa del escenario (entradas, resultados y metadatos)",
}


def _plain(value):
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, np.ndarray):
        return _plain(value.tolist())
    if isinstance(value, np.generic):
        return _plain(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def snapshot_json(snapshot: dict) -> bytes:
    data = _plain({k: v for k, v in snapshot.items() if k != "imagenes"})
    data["imagenes"] = sorted((snapshot.get("imagenes") or {}).keys())
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")


def _safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        try:
            float(value)
        except ValueError:
            return "'" + value
    return value


def _csv(headers: list[str], rows) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([_safe(v) for v in row])
    return ("﻿" + buffer.getvalue()).encode("utf-8")  # BOM: Excel reconoce UTF-8


def intensity_files(simulation: dict, grid: dict) -> dict[str, bytes]:
    """CSV de todas las celdas activas con caudal pico ≥ mínimo de la escala y GeoTIFF del caudal pico."""
    from .simulation import classify

    peak = np.asarray(simulation["_peak_grid"], dtype=float)
    rows, columns, cell = grid["rows"], grid["columns"], grid["cell_m"]
    x0, y0 = grid["origin_world"]
    scale = simulation["escala"]
    active = grid["cn"] > 0
    index = np.flatnonzero(active & (peak >= scale["minimo"]))
    classes = classify(peak[index], scale)
    names = [c["clase"] for c in scale["clases"]]
    accumulation = np.asarray(grid["accumulation"], dtype=float)
    r, c = index // columns, index % columns
    table = (
        (int(i), int(rr), int(cc), round(x0 + (cc + 0.5) * cell, 2), round(y0 - (rr + 0.5) * cell, 2),
         round(float(q), 6), round(float(a * cell * cell / 1e6), 6), names[k] if k >= 0 else "Bajo el mínimo")
        for i, rr, cc, q, a, k in zip(index, r, c, peak[index], accumulation[index], classes)
    )
    files = {"intensidad-escorrentia.csv": _csv(
        ["celda", "fila", "columna", "x_EPSG9377_m", "y_EPSG9377_m", "caudal_pico_m3_s", "area_contribuyente_km2", "clase"],
        table)}

    import rasterio
    from rasterio.transform import from_origin

    raster = np.where(active, peak, np.nan).reshape(rows, columns).astype("float32")
    memory = io.BytesIO()
    with rasterio.MemoryFile() as handle:
        with handle.open(driver="GTiff", height=rows, width=columns, count=1, dtype="float32",
                         crs=grid.get("crs_wkt"), transform=from_origin(x0, y0, cell, cell), nodata=np.nan,
                         compress="deflate") as target:
            target.write(raster, 1)
            target.update_tags(variable="caudal pico de tránsito por celda", unidad="m3/s",
                               modelo="depósitos lineales sobre D8 (conceptual; no es profundidad)")
        memory.write(handle.read())
    files["caudal-pico.tif"] = memory.getvalue()
    return files


def build_package(snapshot: dict, payload: dict) -> bytes:
    from .memoria import build_report
    from .workbook import build_workbook

    meta = snapshot["meta"]
    stem = f"hydrolab-{meta['id'].lower()}"
    wanted = set(payload.get("files") or ["xlsx", "pdf", "json", "csv", "geojson", "gpkg", "tif"])
    files: dict[str, tuple[bytes, str]] = {}

    def add(name, content, description):
        files[name] = (content, description)

    flood, simulation = snapshot.get("crecida"), snapshot.get("simulacion")
    catchment = snapshot.get("cuenca")
    if "csv" in wanted:
        if payload.get("rows"):
            headers = list(dict.fromkeys(k for row in payload["rows"] for k in row))
            add("tablas/resultados-interfaz.csv", _csv(headers, ([row.get(h) for h in headers] for row in payload["rows"])),
                "Filas de resultados visibles en la interfaz")
        if flood:
            f = flood["flood"]
            add("tablas/hidrograma.csv", _csv(["t_min", "lluvia_mm", "exceso_mm", "perdidas_mm", "caudal_m3_s"], (
                (f["times_min"][j], f["rain_mm"][j - 1] if 0 < j <= len(f["rain_mm"]) else 0.0,
                 f["excess_mm"][j - 1] if 0 < j <= len(f["excess_mm"]) else 0.0,
                 f["losses_mm"][j - 1] if 0 < j <= len(f["losses_mm"]) else 0.0, f["flow_m3_s"][j])
                for j in range(len(f["times_min"])))), "Serie temporal del hidrograma de crecida")
        if snapshot.get("escenarios"):
            add("tablas/escenarios.csv", _csv(
                ["escenario", "metodo", "impermeable_pct", "vegetacion_pct", "lluvia_mm", "intensidad_mm_h",
                 "escorrentia_mm", "pico_m3_s", "volumen_m3"],
                ((s["nombre"], label, s["entradas"]["impervious_pct"], s["entradas"]["vegetation_pct"],
                  s["entradas"]["precipitation_mm"], s["entradas"]["intensity_mm_h"], s[key]["runoff_mm"],
                  s[key].get("peak_m3_s"), s[key]["volume_m3"])
                 for s in snapshot["escenarios"] for key, label in (("rational", "racional"), ("scs_cn", "scs_cn")))),
                "Comparación de escenarios")
        if simulation:
            add("tablas/simulacion-hidrograma.csv", _csv(["t_min", "caudal_m3_s", "lluvia_acumulada_mm"],
                                                         ((h["t_min"], h["q_m3_s"], h["lluvia_acum_mm"]) for h in simulation["hidrograma"])),
                "Hidrograma en la salida de la simulación 3D")
    if simulation and ("csv" in wanted or "tif" in wanted):
        from . import app as api
        spatial = intensity_files(simulation, api._simulation_grid(simulation.get("malla", {}).get("dominio", "zona")))
        if "csv" in wanted:
            add("espacial/intensidad-escorrentia.csv", spatial["intensidad-escorrentia.csv"],
                "Caudal pico y clase de intensidad de cada celda activa (EPSG:9377)")
        if "tif" in wanted:
            add("espacial/caudal-pico.tif", spatial["caudal-pico.tif"],
                "GeoTIFF float32 del caudal pico de tránsito por celda (m³/s, EPSG:9377)")
    layers = []
    if catchment:
        layers.append(("cuenca", {"type": "FeatureCollection", "features": [catchment["basin"]]}, "Polígono de la cuenca delimitada"))
        network = (catchment.get("morfometria") or {}).get("red")
        if network and network.get("features"):
            layers.append(("red-cauces", network, "Red de cauces D8 con orden de Strahler"))
    geography = payload.get("geography")
    if geography and geography.get("type") == "FeatureCollection" and geography.get("features"):
        layers.append(("capas-interfaz", geography, "Capas geográficas activas en la interfaz"))
    for name, collection, description in layers:
        if "geojson" in wanted:
            add(f"espacial/{name}.geojson", json.dumps(_plain(collection), ensure_ascii=False).encode("utf-8"), description)
        if "gpkg" in wanted:
            from .terrain import export_geopackage
            try:
                add(f"espacial/{name}.gpkg", export_geopackage(_plain(collection)), description + " (GeoPackage)")
            except ValueError:
                pass
    for key, url in (snapshot.get("imagenes") or {}).items():
        import base64
        add(f"imagenes/{key}.png", base64.b64decode(url.split(",", 1)[1]), "Captura real del visor")
    if "json" in wanted:
        add(f"{stem}.json", snapshot_json(snapshot), FILE_DESCRIPTIONS["json"])
    attachments = [(name, description) for name, (_, description) in files.items()]
    if "xlsx" in wanted:
        add(f"{stem}.xlsx", build_workbook(snapshot, attachments), FILE_DESCRIPTIONS["xlsx"])
    if "pdf" in wanted:
        add(f"{stem}.pdf", build_report(snapshot), FILE_DESCRIPTIONS["pdf"])

    metadata = {
        "escenario": meta["id"], "titulo": meta["titulo"], "generado": meta["generado"], "ubicacion": meta["ubicacion"],
        "version": meta.get("version"), "commit": meta.get("commit"), "estado_datos": meta["estado_datos"],
        "modo": "personalizada" if payload.get("files") or payload.get("modules") else "completa",
        "modulos": {k: {"estado": v["estado"], "incluido": v["incluido"], "motivo": v["motivo"]}
                    for k, v in snapshot["modulos"].items()},
        "archivos": [{"ruta": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(),
                      "descripcion": description} for name, (content, description) in sorted(files.items())],
        "advertencias": snapshot.get("advertencias") or [],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, (content, _) in sorted(files.items()):
            archive.writestr(f"{stem}/{name}", content)
        archive.writestr(f"{stem}/metadata.json", json.dumps(metadata, ensure_ascii=False, indent=1))
        archive.writestr(f"{stem}/LEEME.txt", (
            f"HydroLab · HydroPamplona AI — escenario {meta['id']}\n"
            f"Generado: {meta['generado']}\n\n"
            "Todos los archivos provienen de la misma instantánea del escenario. metadata.json lista cada archivo con su\n"
            "huella SHA-256 y el estado de cada módulo (calculado o no ejecutado, con el motivo).\n"
            "La simulación 3D es un modelo hidrológico conceptual: el caudal de tránsito por celda no es profundidad\n"
            "ni extensión de inundación.\n").encode("utf-8"))
    return buffer.getvalue()
