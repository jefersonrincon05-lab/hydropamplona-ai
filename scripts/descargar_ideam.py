"""Descarga la precipitación de 10 minutos del IDEAM para las estaciones cercanas a Pamplona.

Fuente: datos.gov.co, conjunto «Precipitación» (s54a-sgyg), IDEAM, licencia CC BY-SA 4.0.
La API Socrata no resiste agregaciones por fecha sobre una estación, así que se descargan:

1. Los registros con lluvia (> 0) de cada estación, solo fecha y valor (los ceros no aportan lámina).
2. El número total de registros por año y estación (cobertura), filtrando por municipio y año,
   que es la consulta que el portal responde en menos de un minuto.

Salida en data/ideam/: <codigo>-lluvia.csv (fecha,valor_mm) y cobertura.json.
Uso: python scripts/descargar_ideam.py  (tarda de 15 a 30 minutos; reintenta las consultas fallidas).
"""
from __future__ import annotations

import csv
import json
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

API = "https://www.datos.gov.co/resource/s54a-sgyg.json"
OUT = Path(__file__).resolve().parents[1] / "data" / "ideam"
YEARS = range(2010, 2027)

# Estaciones automáticas a menos de unos 25 km de la cabecera (consulta del catálogo del portal, dic. 2026).
STATIONS = [
    {"codigo": "0016015120", "nombre": "Universidad de Pamplona", "municipio": "PAMPLONA", "lat": 7.360944444, "lon": -72.66605556},
    {"codigo": "1602500063", "nombre": "Mutiscua", "municipio": "MUTISCUA", "lat": 7.299088889, "lon": -72.745761111},
    {"codigo": "0037017040", "nombre": "Puente López", "municipio": "CHITAGÁ", "lat": 7.203333333, "lon": -72.63388889},
    {"codigo": "0037015501", "nombre": "Labateca", "municipio": "LABATECA", "lat": 7.296058333, "lon": -72.49772778},
    {"codigo": "3701500114", "nombre": "Chinácota", "municipio": "TOLEDO", "lat": 7.401216667, "lon": -72.550275},
    {"codigo": "0016027300", "nombre": "Puente Capira", "municipio": "CUCUTILLA", "lat": 7.537194444, "lon": -72.77113889},
    {"codigo": "0016025501", "nombre": "Cucutilla", "municipio": "CUCUTILLA", "lat": 7.519455556, "lon": -72.79790278},
]


def query(params: dict, timeout: int = 240, attempts: int = 4):
    url = API + "?" + urllib.parse.urlencode(params)
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "HydroPamplona-AI"})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception as error:  # Portal lento: reintenta con espera creciente.
            if attempt == attempts - 1:
                raise RuntimeError(f"{params.get('$where')}: {error}") from error
            time.sleep(10 * (attempt + 1))


def rainy_records(station: dict) -> int:
    rows, offset = [], 0
    while True:
        page = query({"$select": "fechaobservacion,valorobservado",
                      "$where": f"codigoestacion='{station['codigo']}' AND valorobservado > 0",
                      "$order": "fechaobservacion", "$limit": 50000, "$offset": offset})
        rows += page
        if len(page) < 50000:
            break
        offset += 50000
    with open(OUT / f"{station['codigo']}-lluvia.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["fecha", "valor_mm"])
        for row in rows:
            writer.writerow([row["fechaobservacion"][:16], row["valorobservado"]])
    return len(rows)


def yearly_count(municipio: str, year: int) -> list:
    return query({"$select": "codigoestacion,count(valorobservado) as n",
                  "$where": f"municipio='{municipio}' AND departamento='NORTE DE SANTANDER' AND "
                            f"fechaobservacion >= '{year}-01-01T00:00:00' AND fechaobservacion < '{year + 1}-01-01T00:00:00'",
                  "$group": "codigoestacion"})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    codes = {s["codigo"] for s in STATIONS}
    with ThreadPoolExecutor(max_workers=6) as pool:
        counts = dict(zip([s["codigo"] for s in STATIONS], pool.map(rainy_records, STATIONS)))
        print("registros con lluvia:", counts, flush=True)
        tasks = [(m, y) for m in sorted({s["municipio"] for s in STATIONS}) for y in YEARS]
        coverage: dict[str, dict[str, int]] = {code: {} for code in codes}
        for (municipio, year), result in zip(tasks, pool.map(lambda t: yearly_count(*t), tasks)):
            for row in result:
                if row["codigoestacion"] in codes:
                    coverage[row["codigoestacion"]][str(year)] = int(row["n"])
    (OUT / "cobertura.json").write_text(json.dumps({
        "fuente": "IDEAM, conjunto Precipitación (s54a-sgyg) en datos.gov.co, CC BY-SA 4.0",
        "descargado": time.strftime("%Y-%m-%d"),
        "registros_esperados_por_anio": 52560,
        "estaciones": STATIONS,
        "registros_por_anio": coverage,
        "registros_con_lluvia": counts,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print("listo", flush=True)


if __name__ == "__main__":
    main()
