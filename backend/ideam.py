"""Lluvia observada del IDEAM (datos.gov.co, conjunto s54a-sgyg, CC BY-SA 4.0).

Lee data/ideam/resumen.json, producido por scripts/procesar_ideam.py, y lo entrega en dos formas:
el resumen por estación (cobertura, totales anuales, climatología, IDF indicativa) y un evento diario
listo para Thiessen e isoyetas. No inventa estaciones ni rellena vacíos: un evento solo incluye las
estaciones cuyo año pasó el control de cobertura.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

RESUMEN = Path(__file__).resolve().parents[1] / "data" / "ideam" / "resumen.json"
SOURCE = "IDEAM, Precipitación (10 min), datos.gov.co conjunto s54a-sgyg, licencia CC BY-SA 4.0"


@lru_cache(maxsize=1)
def summary() -> dict | None:
    if not RESUMEN.is_file():
        return None
    return json.loads(RESUMEN.read_text(encoding="utf-8"))


def overview() -> dict | None:
    data = summary()
    if data is None:
        return None
    events = [{key: value for key, value in event.items() if key != "hietograma_10min"}
              for event in data["eventos_universidad"]]
    return {**data, "eventos_universidad": events}


def event(date: str | None) -> dict | None:
    """Evento diario como RainData: estaciones con lámina del día y el hietograma de 10 min de la principal."""
    data = summary()
    if data is None or not data["eventos_universidad"]:
        return None
    events = data["eventos_universidad"]
    # Sin fecha: el día con más estaciones válidas (y, entre ellos, el de más lluvia), el mejor para Thiessen.
    default = max(events, key=lambda item: (len(item["otras_estaciones_mm"]), item["universidad_mm"]))
    chosen = next((item for item in events if item["fecha"] == date), None) if date else default
    if chosen is None:
        return None
    by_code = {station["codigo"]: station for station in data["estaciones"]}
    main = by_code["0016015120"]
    stations = [{"id": f"{main['nombre']} [{main['codigo']}]", "longitude": main["lon"], "latitude": main["lat"],
                 "precipitation_mm": chosen["universidad_mm"]}]
    for code, depth in chosen["otras_estaciones_mm"].items():
        station = by_code[code]
        stations.append({"id": f"{station['nombre']} [{code}]", "longitude": station["lon"],
                         "latitude": station["lat"], "precipitation_mm": depth})
    excluded = [f"{s['nombre']} [{s['codigo']}]" for s in data["estaciones"]
                if s["codigo"] != main["codigo"] and s["codigo"] not in chosen["otras_estaciones_mm"]]
    return {
        "stations": stations,
        "fecha": chosen["fecha"],
        "hietograma_10min": chosen["hietograma_10min"],
        "inicio": chosen["inicio"], "fin": chosen["fin"], "max_10min_mm": chosen["max_10min_mm"],
        "excluidas": excluded,
        "provenance": (f"Lluvia diaria observada el {chosen['fecha']} ({SOURCE}). Control de calidad en "
                       "docs/datos-ideam.md. Solo estaciones con el año completo; un cero puede ser lluvia nula "
                       "o un vacío de registro dentro de ese año."),
    }
