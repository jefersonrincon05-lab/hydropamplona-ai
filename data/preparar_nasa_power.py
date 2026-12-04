"""Resume la climatología NASA POWER para la cabecera de Pamplona.

Descarga (API pública, sin clave) la serie diaria 1981–2025 y la horaria 2001–2025 del punto
de la cabecera y escribe ``data/pamplona-nasa-power.json`` con estadísticos descriptivos.
No ajusta distribuciones de extremos ni curvas IDF: eso corresponde al motor científico y
debe hacerse con datos de estación (IDEAM). Ver docs/ciencia/15-datos-y-normativa.md.

NASA POWER (MERRA-2 para precipitación) tiene celdas de 0,5° × 0,625° (≈ 55 × 69 km): la
cota media de la celda que contiene Pamplona es 1763 m, frente a ≈ 2300 m en la cabecera. La
serie representa la región, no un aguacero urbano.

Uso::

    python data/preparar_nasa_power.py            # descarga y resume
    python data/preparar_nasa_power.py daily.json hourly.json   # resume archivos ya descargados
"""
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

DIRECTORY = Path(__file__).resolve().parent
LONGITUDE, LATITUDE = -72.6486, 7.3703
API = "https://power.larc.nasa.gov/api/temporal"
DAILY = ["PRECTOTCORR", "T2M", "RH2M", "ALLSKY_SFC_SW_DWN", "EVPTRNS", "GWETTOP"]


def fetch(kind: str, parameters: list[str], start: str, end: str) -> dict:
    url = (f"{API}/{kind}/point?parameters={','.join(parameters)}&community=AG&longitude={LONGITUDE}"
           f"&latitude={LATITUDE}&start={start}&end={end}&format=JSON&time-standard=LST")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HydroPamplona-AI"}), timeout=300) as response:
        return json.loads(response.read())


def series(document: dict, name: str):
    values = document["properties"]["parameter"][name]
    keys = sorted(values)
    data = np.array([values[key] for key in keys], dtype=float)
    data[data == document["header"]["fill_value"]] = np.nan
    return keys, data


def rolling_max_by_year(keys, values, window):
    years = np.array([int(key[:4]) for key in keys])
    filled = np.nan_to_num(values)
    sums = np.convolve(filled, np.ones(window), mode="full")[:len(filled)]
    return {int(year): round(float(sums[years == year].max()), 1) for year in np.unique(years)}


def summarize(daily: dict, hourly: dict) -> dict:
    keys, rain = series(daily, "PRECTOTCORR")
    years = np.array([int(key[:4]) for key in keys])
    months = np.array([int(key[4:6]) for key in keys])
    complete = [year for year in np.unique(years) if np.isfinite(rain[years == year]).sum() >= 360]
    annual = {int(year): round(float(np.nansum(rain[years == year])), 1) for year in complete}
    monthly = []
    for month in range(1, 13):
        totals = [np.nansum(rain[(years == year) & (months == month)]) for year in complete]
        monthly.append(round(float(np.mean(totals)), 1))
    max_daily = {int(year): round(float(np.nanmax(rain[years == year])), 1) for year in complete}
    climate = {}
    for name in ("T2M", "RH2M", "ALLSKY_SFC_SW_DWN", "EVPTRNS", "GWETTOP"):
        _, values = series(daily, name)
        climate[name] = {"media": round(float(np.nanmean(values)), 3), "unidad": daily["parameters"][name]["units"]}
    hour_keys, hourly_rain = series(hourly, "PRECTOTCORR")
    durations = {f"{hours}h": rolling_max_by_year(hour_keys, hourly_rain, hours) for hours in (1, 3, 6, 24)}
    return {
        "fuente": "NASA Langley Research Center (LaRC) POWER Project, financiado por el programa NASA Earth Science/Applied Science",
        "api": daily["header"]["api"],
        "consulta": {"longitud": LONGITUDE, "latitud": LATITUDE, "comunidad": "AG", "hora": "LST",
                     "diaria": f"{keys[0]}–{keys[-1]}", "horaria": f"{hour_keys[0]}–{hour_keys[-1]}"},
        "celda": {"elevacion_media_m": daily["geometry"]["coordinates"][2],
                  "nota": "Celda MERRA-2 de 0,5° × 0,625°; la cota media difiere ≈ 540 m de la cabecera."},
        "precipitacion": {
            "parametro": "PRECTOTCORR (precipitación corregida, MERRA-2), mm/día",
            "anual_mm": annual,
            "anual_media_mm": round(float(np.mean(list(annual.values()))), 1),
            "mensual_media_mm": monthly,
            "maxima_diaria_por_año_mm": max_daily,
            "dias_por_año_mayor_10_mm": round(float(np.mean([(rain[years == y] > 10).sum() for y in complete])), 1),
            "dias_por_año_mayor_20_mm": round(float(np.mean([(rain[years == y] > 20).sum() for y in complete])), 1),
            "maxima_por_duracion_y_año_mm": durations,
        },
        "clima_medio": climate,
        "advertencias": [
            "Reanálisis de baja resolución: suaviza los aguaceros convectivos; no sirve para construir curvas IDF urbanas.",
            "Útil como contexto: estacionalidad, balance hídrico regional, relleno exploratorio y contraste de órdenes de magnitud.",
            "Para diseño se requieren series de estación del IDEAM (ISER Pamplona 16015020; Universidad de Pamplona - AUT 16015120).",
        ],
    }


def main() -> None:
    if len(sys.argv) == 3:
        daily, hourly = (json.loads(Path(path).read_text()) for path in sys.argv[1:])
    else:
        daily = fetch("daily", DAILY, "19810101", "20251231")
        hourly = fetch("hourly", ["PRECTOTCORR"], "20010101", "20251231")
    summary = summarize(daily, hourly)
    (DIRECTORY / "pamplona-nasa-power.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(summary["precipitacion"]["anual_media_mm"], summary["precipitacion"]["mensual_media_mm"])


if __name__ == "__main__":
    main()
