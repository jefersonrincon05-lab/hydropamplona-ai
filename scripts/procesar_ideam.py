"""Procesa la precipitación de 10 minutos del IDEAM descargada con scripts/descargar_ideam.py.

Control de calidad (documentado en data/ideam/resumen.json y en docs/datos-ideam.md):
1. Se eliminan fechas repetidas: el portal publica la misma estación con dos nombres («... - AUT» y el
   nombre nuevo) y algunos registros aparecen dos veces. El paso de registro (5 o 10 min) se detecta por
   estación a partir de los minutos de las fechas.
2. Se descartan registros de más de 50 mm en 10 minutos (300 mm/h), por encima de lo físicamente plausible,
   y las ráfagas aisladas: 15 mm o más en 20 minutos o menos sin lluvia 30 minutos antes ni después. Son
   pocas y con firma de error: la estación Puente Capira repite tres veces la pareja 24,0 y 3,2 mm, y la
   Universidad de Pamplona marca 53,7 mm en 20 min el 14 de julio de 2016 sin lluvia antes ni después.
3. Sensor atascado: se descartan los días con lluvia en 2/3 o más de sus intervalos, y las rachas de 5 o más
   días seguidos con lluvia en 1/3 o más de los intervalos y 50 mm o más por día. En la estación
   Universidad de Pamplona marca la racha del 3 de diciembre de 2012 al 14 de enero de 2013: 43 días
   seguidos de 50 a 274 mm, unos 6170 mm en plena temporada seca (unas siete veces la media anual).
4. Un año es «completo» si tiene al menos el 80 % de los registros esperados y no perdió más de 7 días por
   el control 3 (una racha anómala hace sospechar del resto del año). Se descarta además el año cuyo total
   sea menor que el 40 % de la mediana de los demás años completos (sensor que registra solo ceros). Los
   totales, la climatología y los máximos anuales usan solo años completos.

IDF: máximos anuales de la lluvia acumulada en ventanas móviles de 10 min a 24 h, ajuste de Gumbel por
momentos (Chow, Maidment y Mays, 1988, §12.2) y ajuste de i = K·T^m/(t + c)^n por mínimos cuadrados en
logaritmos. Con menos de 10 años completos la curva es solo indicativa.

Uso: python scripts/procesar_ideam.py
"""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

DIR = Path(__file__).resolve().parents[1] / "data" / "ideam"
DURATIONS = [10, 20, 30, 60, 120, 180, 360, 720, 1440]
PERIODS = [2, 5, 10, 25, 50, 100]
MAX_10MIN = 50.0
BURST_MM = 15.0
STUCK_FRACTION = 2 / 3
RUN_FRACTION, RUN_MM, RUN_DAYS = 1 / 3, 50.0, 5
COMPLETE = 0.8
MAX_DROPPED_DAYS = 7
LOW_YEAR = 0.4
MINUTES_PER_YEAR = 525600


def load(code: str) -> dict[datetime, float]:
    path = DIR / f"{code}-lluvia.csv"
    series: dict[datetime, float] = {}
    if not path.exists():
        return series
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            series.setdefault(datetime.fromisoformat(row["fecha"]), float(row["valor_mm"]))
    return series


def time_step(series: dict[datetime, float]) -> int:
    """Paso de registro en minutos (5 o 10): 5 si hay fechas en minutos que no son múltiplos de 10."""
    off = sum(1 for t in series if t.minute % 10)
    return 5 if off > 0.2 * max(1, len(series)) else 10


def quality_control(series: dict[datetime, float], step: int = 10):
    removed_spikes = [t for t, v in series.items() if v > MAX_10MIN * step / 10]
    for t in removed_spikes:
        del series[t]
    # Ráfagas aisladas: 15 mm o más en 20 min o menos, sin lluvia en los 30 min anteriores ni posteriores.
    times = sorted(series)
    runs, current = [], []
    for t in times:
        if current and t - current[-1] > timedelta(minutes=step):
            runs.append(current)
            current = []
        current.append(t)
    if current:
        runs.append(current)
    for index, run in enumerate(runs):
        before = runs[index - 1][-1] if index else None
        after = runs[index + 1][0] if index + 1 < len(runs) else None
        isolated = ((before is None or run[0] - before > timedelta(minutes=30)) and
                    (after is None or after - run[-1] > timedelta(minutes=30)))
        if isolated and len(run) * step <= 20 and sum(series[t] for t in run) >= BURST_MM:
            removed_spikes += run
            for t in run:
                del series[t]
    per_day = 1440 // step
    by_day = defaultdict(list)
    for t in series:
        by_day[t.date()].append(t)
    total = {day: sum(series[t] for t in items) for day, items in by_day.items()}
    stuck = {day for day, items in by_day.items() if len(items) >= STUCK_FRACTION * per_day}
    wet = sorted(day for day, items in by_day.items() if len(items) >= RUN_FRACTION * per_day and total[day] >= RUN_MM)
    run: list = []
    for day in wet + [None]:
        if run and (day is None or (day - run[-1]).days != 1):
            if len(run) >= RUN_DAYS:
                stuck.update(run)
            run = []
        if day is not None:
            run.append(day)
    stuck = sorted(stuck)
    for day in stuck:
        for t in by_day[day]:
            del series[t]
    return series, removed_spikes, stuck


def gumbel(values: np.ndarray, period: float) -> float:
    """Cuantil de Gumbel por momentos: x_T = μ + K_T·σ, K_T = −(√6/π)(0,5772 + ln ln(T/(T−1)))."""
    k = -math.sqrt(6) / math.pi * (0.5772 + math.log(math.log(period / (period - 1))))
    return float(values.mean() + k * values.std(ddof=1))


def fit_idf(table: dict[int, dict[int, float]]):
    """Ajusta i = K·T^m/(t + c)^n a la tabla i(T, t) [mm/h] por mínimos cuadrados en logaritmos."""
    best = None
    rows = [(T, t, i) for t, by_T in table.items() for T, i in by_T.items() if i > 0]
    T = np.array([r[0] for r in rows], float)
    t = np.array([r[1] for r in rows], float)
    y = np.log([r[2] for r in rows])
    for c in np.arange(0, 60.5, 0.5):
        X = np.column_stack([np.ones_like(T), np.log(T), -np.log(t + c)])
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        error = float(((X @ coef - y) ** 2).mean())
        if best is None or error < best[0]:
            best = (error, c, coef)
    error, c, (log_k, m, n) = best
    fitted = math.exp(log_k) * T ** m / (t + c) ** n
    r2 = 1 - ((np.exp(y) - fitted) ** 2).sum() / ((np.exp(y) - np.exp(y).mean()) ** 2).sum()
    return {"k": round(math.exp(log_k), 2), "m": round(float(m), 4), "c": round(float(c), 2), "n": round(float(n), 4),
            "r2": round(float(r2), 4), "rmse_log": round(math.sqrt(error), 4)}


def annual_maxima(series: dict[datetime, float], years: list[int]):
    result: dict[int, dict[int, float]] = {}
    for year in years:
        start = datetime(year, 1, 1)
        n = (datetime(year + 1, 1, 1) - start) // timedelta(minutes=10) + 144  # +1 día para eventos de fin de año
        values = np.zeros(n)
        for t, v in series.items():
            k = (t - start) // timedelta(minutes=10)
            if 0 <= k < n:
                values[k] += v  # los registros de 5 min se suman en su intervalo de 10 min
        cumulative = np.concatenate([[0.0], np.cumsum(values)])
        result[year] = {d: float((cumulative[d // 10:] - cumulative[:-(d // 10)]).max()) for d in DURATIONS}
    return result


def main():
    meta = json.loads((DIR / "cobertura.json").read_text(encoding="utf-8"))
    stations_out, all_series = [], {}
    for station in meta["estaciones"]:
        code = station["codigo"]
        raw = load(code)
        step = time_step(raw)
        expected = MINUTES_PER_YEAR // step
        series, spikes, stuck = quality_control(raw, step)
        all_series[code] = series
        counts = {int(y): n for y, n in meta["registros_por_anio"].get(code, {}).items()}
        stuck_by_year = defaultdict(int)
        for day in stuck:
            stuck_by_year[day.year] += 1
        complete = sorted(y for y, n in counts.items()
                          if n >= COMPLETE * expected and stuck_by_year[y] <= MAX_DROPPED_DAYS and y < 2026)
        annual = defaultdict(float)
        monthly = defaultdict(float)
        daily = defaultdict(float)
        for t, v in series.items():
            annual[t.year] += v
            monthly[(t.year, t.month)] += v
            daily[t.date()] += v
        low_years = []
        if len(complete) >= 3:
            for y in list(complete):
                others = [annual[x] for x in complete if x != y]
                if annual[y] < LOW_YEAR * float(np.median(others)):
                    low_years.append(y)
            complete = [y for y in complete if y not in low_years]
        climatology = [round(float(np.mean([monthly[(y, m)] for y in complete])), 1) if complete else None for m in range(1, 13)]
        entry = {
            **station,
            "paso_min": step,
            "anios_con_registro": {str(y): round(min(100.0, n / expected * 100), 1) for y, n in sorted(counts.items())},
            "anios_completos": complete,
            "registros_descartados": {"picos_y_rafagas_aisladas": len(spikes), "dias_sensor_atascado": len(stuck),
                                      "ejemplos_dias_atascados": [d.isoformat() for d in stuck[:6]],
                                      "periodo_dias_atascados": [stuck[0].isoformat(), stuck[-1].isoformat()] if stuck else None,
                                      "anios_con_total_anomalo_bajo": low_years},
            "total_anual_mm": {str(y): round(annual[y], 1) for y in complete},
            "precipitacion_media_anual_mm": round(float(np.mean([annual[y] for y in complete])), 1) if complete else None,
            "climatologia_mensual_mm": climatology,
            "max_diario_mm": max(((round(v, 1), d.isoformat()) for d, v in daily.items() if d.year in complete), default=None),
        }
        if len(complete) >= 5:
            maxima = annual_maxima(series, complete)
            entry["maximos_anuales_mm"] = {str(y): {str(d): round(v, 1) for d, v in row.items()} for y, row in maxima.items()}
            table = {d: {T: gumbel(np.array([maxima[y][d] for y in complete]), T) * 60 / d for T in PERIODS} for d in DURATIONS}
            entry["idf"] = {
                "metodo": "Máximos anuales en ventanas móviles, Gumbel por momentos y ajuste i = K·T^m/(t + c)^n",
                "anios": len(complete),
                "intensidades_mm_h": {str(d): {str(T): round(i, 1) for T, i in row.items()} for d, row in table.items()},
                "ajuste": fit_idf(table),
                "advertencia": ("Indicativa: menos de 10 años completos." if len(complete) < 10 else
                                "Serie corta para períodos de retorno mayores que 2·n años; contrastar con la IDF oficial del IDEAM."),
            }
        stations_out.append(entry)

    # Eventos: los días de mayor lluvia en la Universidad de Pamplona y lo registrado el mismo día en las
    # demás estaciones (solo estaciones con el año completo; un cero puede ser lluvia nula o un vacío).
    main_code = "0016015120"
    main = next(s for s in stations_out if s["codigo"] == main_code)
    daily_by_station = {}
    for code, series in all_series.items():
        daily = defaultdict(float)
        for t, v in series.items():
            daily[t.date()] += v
        daily_by_station[code] = daily
    complete_by = {s["codigo"]: set(s["anios_completos"]) for s in stations_out}
    events = []
    for day, total in sorted(daily_by_station[main_code].items(), key=lambda item: -item[1]):
        if day.year not in complete_by[main_code]:
            continue
        others = {code: round(daily_by_station[code].get(day, 0.0), 1) for code in daily_by_station
                  if code != main_code and day.year in complete_by[code]}
        records = sorted((t, v) for t, v in all_series[main_code].items() if t.date() == day)
        start, end = records[0][0], records[-1][0]
        peak = max(v for _, v in records)
        events.append({"fecha": day.isoformat(), "universidad_mm": round(total, 1), "otras_estaciones_mm": others,
                       "inicio": start.strftime("%H:%M"), "fin": (end + timedelta(minutes=10)).strftime("%H:%M"),
                       "max_10min_mm": peak,
                       "hietograma_10min": [[t.strftime("%H:%M"), v] for t, v in records]})
        if len(events) == 20:
            break

    (DIR / "resumen.json").write_text(json.dumps({
        "fuente": meta["fuente"], "descargado": meta["descargado"],
        "control_de_calidad": {
            "duplicados": "Se conserva un registro por fecha (la estación aparece con dos nombres).",
            "picos": (f"Se descartan registros mayores de {MAX_10MIN:g} mm en 10 min y ráfagas aisladas de {BURST_MM:g} mm "
                      "o más en 20 min o menos, sin lluvia 30 min antes ni después."),
            "sensor_atascado": (f"Se descartan los días con lluvia en 2/3 o más de sus intervalos y las rachas de {RUN_DAYS} "
                                f"o más días seguidos con lluvia en 1/3 o más de los intervalos y {RUN_MM:g} mm o más por día."),
            "anio_completo": (f"Año completo: ≥ {COMPLETE * 100:.0f} % de los registros esperados (52 560 a 10 min; 105 120 a 5 min), "
                              f"≤ {MAX_DROPPED_DAYS} días descartados y total no menor que el {LOW_YEAR * 100:.0f} % de la mediana."),
        },
        "estaciones": stations_out,
        "eventos_universidad": events,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    for s in stations_out:
        print(s["codigo"], s["nombre"], "completos", s["anios_completos"], "media", s["precipitacion_media_anual_mm"],
              "descartes", s["registros_descartados"]["dias_sensor_atascado"], s.get("idf", {}).get("ajuste"))


if __name__ == "__main__":
    main()
