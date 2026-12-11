"""Instantánea única del escenario para todas las exportaciones (Excel, PDF, JSON y ZIP).

Recalcula en el servidor, con las mismas funciones de la API, todos los módulos que el usuario
tiene activos en la interfaz y los reúne con un identificador común. Excel, PDF y ZIP leen solo
de esta instantánea, de modo que los archivos de una misma exportación no pueden contradecirse.
Un módulo que no se ejecutó queda marcado como «no ejecutado» con su motivo; nunca se rellena
con valores ficticios.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone

MODULES = {
    "parametros": "Datos de entrada",
    "coberturas": "Composición de coberturas",
    "resultados": "Método racional y SCS-CN",
    "estaciones": "Estaciones y registros",
    "thiessen": "Polígonos de Thiessen",
    "isoyetas": "Isoyetas (IDW)",
    "hidrograma": "Hidrograma de crecida",
    "crecida": "Tormenta de diseño, IDF e hidrograma unitario",
    "escenarios": "Comparación de escenarios",
    "cuenca": "Cuenca, DEM y morfometría",
    "validacion": "Balance hídrico y comprobaciones",
    "trazabilidad": "Fuentes y metadatos",
    "simulacion": "Simulación 3D integrada",
    "intensidad": "Intensidad espacial de escorrentía",
}

LOCATION = "Pamplona, Norte de Santander (Colombia) · cuenca alta del río Pamplonita · 7,373° N, 72,648° O"

SOURCES = [
    ("DEM municipal", "Copernicus GLO-30 (DSM 30 m, EGM2008) © DLR e.V. 2010-2014 y © Airbus 2014-2018, Copernicus/ESA"),
    ("DTM de la cabecera", "TIN de curvas de nivel IGAC 1:1000, remuestreado a 4 m y 8 m"),
    ("Cobertura del suelo", "ESA WorldCover 2021 (10 m) y capas IGAC 1:1000"),
    ("Red hidrográfica", "IGAC drenaje sencillo y doble 1:25 000 y 1:1000"),
    ("Estaciones", "Catálogo de estaciones IDEAM (CC BY-SA 4.0); valores según la fuente cargada"),
    ("Lluvia observada", "IDEAM, Precipitación (registros de 10 min), datos.gov.co conjunto s54a-sgyg, CC BY-SA 4.0; "
                         "control de calidad e IDF indicativa de la plataforma (Gumbel por momentos, Chow et al., 1988, §12.2)"),
    ("Método racional", "Kuichling (1889); FHWA HEC-22 (2024) para el factor de frecuencia"),
    ("SCS-CN e hidrograma unitario", "USDA-NRCS National Engineering Handbook, parte 630, caps. 9, 10, 15 y 16"),
    ("Velocidad de flujo", "USDA-NRCS TR-55 (1986), apéndice F"),
    ("Drenaje D8 y acondicionamiento", "Jenson y Domingue (1988); Barnes, Lehman y Mulla (2014); Lindsay (2016)"),
    ("Morfometría", "Horton (1945); Strahler (1952, 1957); Schumm (1956); Miller (1953); Pike y Wilson (1971)"),
    ("Precipitación media areal", "Thiessen (1911), Monthly Weather Review 39(7); isoyetas sobre malla IDW de Shepard (1968)"),
    ("Tormenta de diseño", "Curva IDF de forma i = K·T^m/(t + c)^n; bloques alternos (Chow, Maidment y Mays, 1988, §14.4); "
                           "hietograma triangular de Yen y Chow (1980), J. Hydraulics Div. ASCE 106(6)"),
    ("Coeficiente C", "Ponderado por áreas; rangos de FHWA HEC-22 (2024), tabla 3-1, y Chow et al. (1988), tabla 15.1.1"),
    ("Clima de referencia", "NASA POWER (LaRC), serie diaria de precipitación de la celda de Pamplona"),
    ("Norma", "MVCT, Resolución 0330 de 2017 (RAS), art. 135 y tabla 16"),
    ("Desarrollo del software", "Código desarrollado con asistencia de agentes de IA: OpenAI Codex (motor hidrológico), "
                                "Google Antigravity (interfaz y cartografía) y Claude de Anthropic mediante Claude Code "
                                "(simulación 3D, exportación, datos IDEAM e interfaz). Los cálculos se verifican con pruebas automáticas."),
]


def _finite(value):
    return value if not isinstance(value, float) or math.isfinite(value) else None


def scenario_id(payload: dict) -> str:
    canonical = json.dumps({k: v for k, v in payload.items() if k not in ("images", "modules")},
                           sort_keys=True, ensure_ascii=False, default=str)
    return "HP-" + hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:10].upper()


def _status(computed: bool, reason: str = "") -> dict:
    return {"estado": "calculado" if computed else "no ejecutado", "motivo": "" if computed else reason}


def build_snapshot(payload: dict, build: dict) -> dict:
    """payload: el cuerpo validado de SnapshotInput (dict). build: versión y commit del servidor."""
    from . import app as api

    selected = set(payload.get("modules") or MODULES)
    hydrology = api.RunoffInput(**payload["hydrology"])
    inputs = hydrology.model_dump()
    method = payload.get("method", "rational")
    status: dict[str, dict] = {}
    warnings: list[str] = []
    snapshot: dict = {
        "meta": {
            "id": scenario_id(payload),
            "generado": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "titulo": payload.get("title") or "Memoria de cálculo hidrológico",
            "proyecto": payload.get("project") or "HydroLab · HydroPamplona AI",
            "ubicacion": LOCATION,
            "version": build.get("version"),
            "commit": build.get("commit"),
            "plataforma": build.get("platform"),
            "estado_datos": payload.get("data_status") or "Escenario ilustrativo con parámetros editables",
            "metodo_activo": "Racional" if method == "rational" else "SCS-CN",
        },
        "modulos_seleccionados": sorted(selected),
    }

    # --- Escorrentía de evento ---
    result = api.runoff_api(hydrology)
    snapshot["entradas"] = inputs
    snapshot["composicion"] = result.get("composition")
    snapshot["escorrentia"] = {"rational": result["rational"], "scs_cn": result["scs_cn"]}
    for key in ("rational", "scs_cn"):
        warnings.extend(result[key].get("warnings") or [])
    status["parametros"] = status["coberturas"] = status["resultados"] = _status(True)

    # --- Hidrograma de crecida ---
    design = payload.get("design") or {}
    snapshot["tormenta"] = design or {"mode": "uniforme"}
    flood = None
    if (inputs.get("concentration_minutes") or 0) >= 1 and (inputs.get("duration_minutes") or 0) >= 1:
        try:
            flood = api.hydrograph_api(api.HydrographInput(
                **inputs, idf=design.get("idf") if design.get("mode") == "idf" else None,
                storm_shape="triangular" if design.get("mode") == "triangular" else "uniforme",
                peak_position=design.get("peak_position", 0.5),
                return_period_years=design.get("return_period_years", 10),
            ))
        except ValueError as error:
            warnings.append(f"Hidrograma no calculado: {error}")
    snapshot["crecida"] = flood
    reason = "Requiere Tc y duración de al menos 1 min y una tormenta de diseño válida."
    status["hidrograma"] = status["crecida"] = _status(flood is not None, reason)
    if flood:
        warnings.extend(flood["flood"].get("warnings") or [])

    # --- Precipitación espacial ---
    stations = payload.get("stations") or []
    snapshot["estaciones"] = {"fuente": payload.get("rain_source") or "", "sinteticas": bool(payload.get("synthetic")),
                              "actuales": stations, "registros": payload.get("records") or stations}
    status["estaciones"] = _status(bool(stations), "No se cargaron estaciones en Precipitación.")
    rain = None
    if stations:
        try:
            rain = api.precipitation_api(api.PrecipitationInput(
                basin=payload.get("basin"), stations=stations,
                cell_size_m=payload.get("cell_size_m"), band_width_mm=payload.get("band_width_mm"),
                power=payload.get("power") or 2,
            ))
        except ValueError as error:
            warnings.append(f"Precipitación espacial no calculada: {error}")
    snapshot["precipitacion"] = rain
    reason = "Requiere estaciones cargadas en Precipitación (al menos una)."
    status["thiessen"] = status["isoyetas"] = _status(rain is not None, reason)

    # --- Escenarios ---
    scenario_rows = []
    for item in (payload.get("scenarios") or [])[:20]:
        try:
            scenario_input = api.RunoffInput(**item["input"])
        except (ValueError, KeyError, TypeError) as error:
            warnings.append(f"Escenario «{item.get('name')}» omitido: {error}")
            continue
        output = api.runoff_api(scenario_input)
        scenario_rows.append({"nombre": item.get("name") or "Escenario", "entradas": scenario_input.model_dump(),
                              "rational": output["rational"], "scs_cn": output["scs_cn"],
                              "composicion": output["composition"]})
    snapshot["escenarios"] = scenario_rows
    status["escenarios"] = _status(bool(scenario_rows), "No se enviaron escenarios para comparar.")

    # --- Cuenca y morfometría ---
    catchment = None
    spec = payload.get("catchment")
    if spec:
        try:
            if spec.get("tipo") == "pamplonita":
                catchment = api.pamplonita_catchment(spec.get("umbral_km2"))
            else:
                catchment = api._bundled_catchment(float(spec["longitude"]), float(spec["latitude"]),
                                                   spec.get("fuente", "municipio"), True,
                                                   float(spec.get("ajuste_m", 0.0)), spec.get("umbral_km2"))
        except (ValueError, KeyError, TypeError) as error:
            warnings.append(f"Cuenca no delimitada: {error}")
    snapshot["cuenca"] = catchment
    status["cuenca"] = _status(catchment is not None, "No hay una cuenca delimitada en Territorio.")

    # --- Simulación 3D integrada ---
    sim_spec = payload.get("simulation")
    simulation = None
    if sim_spec and ("simulacion" in selected or "intensidad" in selected):
        try:
            simulation = api.simulation_snapshot(float(sim_spec["precipitation_mm"]), float(sim_spec["duration_min"]),
                                                 sim_spec.get("moisture", "normal"), sim_spec.get("scale_mode", "auto"),
                                                 sim_spec.get("domain", "zona"))
            simulation = {**simulation, "estado_visor": sim_spec.get("viewer_state")}
        except (ValueError, KeyError, TypeError, OSError) as error:
            warnings.append(f"Simulación 3D no calculada: {error}")
    snapshot["simulacion"] = simulation
    reason = "La simulación 3D no se incluyó en esta exportación."
    status["simulacion"] = status["intensidad"] = _status(simulation is not None, reason)

    snapshot["validacion"] = _validations(inputs, result, flood, rain, catchment, simulation, payload)
    status["validacion"] = status["trazabilidad"] = _status(True)
    snapshot["advertencias"] = list(dict.fromkeys(w for w in warnings if w))
    snapshot["fuentes"] = [{"elemento": a, "referencia": b} for a, b in SOURCES]
    snapshot["modulos"] = {key: {"nombre": MODULES[key], **value, "incluido": key in selected}
                           for key, value in status.items()}
    snapshot["imagenes"] = {key: value for key, value in (payload.get("images") or {}).items()
                            if isinstance(value, str) and value.startswith("data:image/png;base64,")}
    return snapshot


def _check(control: str, ok: bool | None, observation: str) -> dict:
    return {"control": control, "resultado": "Sin datos" if ok is None else ("Cumple" if ok else "Revisar"),
            "observacion": observation}


def _validations(inputs, result, flood, rain, catchment, simulation, payload) -> list[dict]:
    r, s = result["rational"], result["scs_cn"]
    area, p, i = inputs["area_km2"], inputs["precipitation_mm"], inputs["intensity_mm_h"]
    d, tc = inputs.get("duration_minutes"), inputs.get("concentration_minutes")
    checks = [
        _check("Área para el método racional", r.get("within_fhwa_recommended_area"),
               f"A = {area:.4g} km²; HEC-22 recomienda el método racional para cuencas pequeñas (≤ 0,8 km²)."),
        _check("Duración ≥ tiempo de concentración", r.get("duration_at_least_tc") if d and tc else None,
               f"D = {d} min; Tc = {tc} min." if d and tc else "Falta D o Tc."),
        _check("Coherencia P = i·D/60", abs(p - i * d / 60) <= max(0.01, 0.005 * p) if d else None,
               f"P = {p:.4g} mm; i·D/60 = {i * d / 60:.4g} mm." if d else "Falta la duración."),
        _check("Balance hídrico (racional)", r["water_balance"]["within_tolerance"],
               f"Residuo {r['water_balance']['residual_m3']:.3g} m³."),
        _check("Balance hídrico (SCS-CN)", s["water_balance"]["within_tolerance"],
               f"Residuo {s['water_balance']['residual_m3']:.3g} m³."),
    ]
    if flood:
        error = flood["flood"]["volume_error_pct"]
        checks.append(_check("Conservación de volumen del hidrograma", abs(error) < 0.5,
                             f"Error de volumen de la convolución: {error:.4f} %."))
    else:
        checks.append(_check("Conservación de volumen del hidrograma", None, "Hidrograma no calculado."))
    if rain:
        for key, label in (("thiessen", "Partición de Thiessen"), ("isohyets", "Partición de isoyetas")):
            part = rain["partition_checks"][key]
            checks.append(_check(label, part["symmetric_difference_km2"] <= part["tolerance_km2"],
                                 f"Suma de áreas {part['area_sum_km2']:.6g} km² frente a unión {part['union_area_km2']:.6g} km²."))
    else:
        checks.append(_check("Particiones de precipitación", None, "Sin estaciones cargadas."))
    if catchment:
        checks.append(_check("Cuenca completa dentro del DEM", not (catchment["touches_dem_edge"] or catchment["touches_nodata"]),
                             f"A = {catchment['area_km2']:.4g} km² con {catchment['cells']} celdas."))
    if simulation:
        checks.append(_check("Balance de la simulación 3D", abs(simulation["error_balance_pct"]) < 0.5,
                             f"Generado {simulation['volumen_generado_m3']:.6g} m³ = salido + en tránsito "
                             f"(error {simulation['error_balance_pct']:.2e} %)."))
    checks.append(_check("Procedencia de la lluvia", not payload.get("synthetic"),
                         "Lluvia sintética de demostración: no son mediciones." if payload.get("synthetic")
                         else (payload.get("rain_source") or "Parámetros de evento ingresados por el usuario.")))
    return checks
