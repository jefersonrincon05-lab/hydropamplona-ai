"""Same-origin FastAPI application for HydroPamplona AI."""
import json
import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import ideam
from .exchange import import_stations, table_file
from .hydro_units import area_weighted_mean
from .science import precipitation, runoff
from .scs_cn import DEFAULT_INITIAL_ABSTRACTION_RATIO, MAX_EVENT_RAIN_MM, scs_cn_event
from .water_balance import water_balance

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DIST = ROOT / "frontend" / "dist"
app = FastAPI(title="HydroPamplona AI", version="0.1.0")
# Las mallas 3D y los GeoJSON se comprimen bien (≈ 4:1).
app.add_middleware(GZipMiddleware, minimum_size=2048)


@app.exception_handler(ValueError)
async def invalid_input(_request, exc):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@lru_cache(maxsize=1)
def municipal_boundary():
    path = DATA / "pamplona.geojson"
    if not path.exists():
        raise HTTPException(503, "La delimitación municipal todavía no está disponible.")
    return json.loads(path.read_text(encoding="utf-8"))


def basin_feature(basin):
    if basin.get("type") == "FeatureCollection":
        features = basin.get("features")
        if not isinstance(features, list) or len(features) != 1 or not isinstance(features[0], dict):
            raise ValueError("La delimitación debe tener un solo polígono o multipolígono.")
        return features[0]
    return basin


DEMO_SCENARIO = {
    "intensity_mm_h": 42,
    "duration_minutes": 60,
    "precipitation_mm": 42,
    "area_km2": 0.6,
    "runoff_coefficient": 0.45,
    "curve_number": 76,
    "moisture": "normal",
    "concentration_minutes": 35,
}


@app.get("/api/health")
def health():
    return {"status": "ok"}


SCIENTIFIC_MODULES = {
    "hydro_units": "Conversión de unidades y promedios ponderados por área",
    "scs_cn": "Escorrentía de evento SCS-CN",
    "water_balance": "Balance hídrico",
    "science": "Precipitación (IDW) y método racional",
    "terrain": "Acondicionamiento del DEM, D8 y cuencas",
    "hydrograph": "Tiempo de concentración, hietograma de diseño e hidrograma unitario NRCS",
}


@lru_cache(maxsize=1)
def build_info() -> dict:
    """Commit y fecha de compilación: build-info.json (Docker) o variables de la plataforma."""
    path = ROOT / "build-info.json"
    info = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    commit = (info.get("commit") or os.environ.get("RAILWAY_GIT_COMMIT_SHA")
              or os.environ.get("RENDER_GIT_COMMIT") or os.environ.get("GIT_COMMIT") or None)
    built = info.get("built_at")
    if not built and (DIST / "index.html").is_file():
        built = datetime.fromtimestamp((DIST / "index.html").stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
    if os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("RAILWAY_PROJECT_ID"):
        platform = "Railway"
    elif os.environ.get("RENDER"):
        platform = "Render"
    else:
        platform = info.get("platform") or "local"
    return {"commit": commit, "built_at": built, "platform": platform}


@app.get("/api/version")
def version():
    package = Path(__file__).resolve().parent
    modules = {name: {"descripcion": text, "disponible": (package / f"{name}.py").is_file()}
               for name, text in SCIENTIFIC_MODULES.items()}
    return {
        "aplicacion": "HydroPamplona AI",
        "version": app.version,
        **build_info(),
        "motor_cientifico": {
            "estado": "hidrología de evento disponible; modelo hidráulico 2D no integrado",
            "modulos": modules,
            "hidraulica_2d": False,
        },
    }


@app.get("/api/demo")
@lru_cache(maxsize=1)
def demo():
    path = DATA / "pamplona-estaciones.geojson"
    if not path.exists():
        raise HTTPException(503, "El catálogo de estaciones del ejemplo no está disponible.")
    catalog = json.loads(path.read_text(encoding="utf-8"))["features"]
    stations = []
    for index, (feature, depth) in enumerate(zip(catalog, (32, 55, 43)), 1):
        longitude, latitude = feature["geometry"]["coordinates"]
        stations.append({"id": f"Punto didáctico {index}", "longitude": longitude,
                         "latitude": latitude, "precipitation_mm": depth})
    return {
        "stations": stations,
        "scenario": DEMO_SCENARIO,
        "provenance": "Lluvia sintética asignada a ubicaciones del catálogo IDEAM. Sin observaciones de campo.",
    }


@app.get("/api/ideam")
def ideam_overview():
    data = ideam.overview()
    if data is None:
        raise HTTPException(503, "El resumen de estaciones IDEAM no está disponible.")
    return data


@app.get("/api/ideam/evento")
def ideam_event(fecha: str | None = Query(default=None, max_length=10)):
    data = ideam.event(fecha)
    if data is None:
        raise HTTPException(404, "No hay un evento IDEAM con esa fecha.")
    return data


class Station(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    id: str = Field(min_length=1, max_length=128)
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)
    precipitation_mm: float = Field(ge=0, le=100_000)


class PrecipitationInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    basin: dict | None = None
    stations: list[Station] = Field(min_length=1, max_length=150)
    cell_size_m: float | None = Field(default=None, gt=0)
    band_width_mm: float | None = Field(default=None, gt=0)
    power: float = Field(default=2, gt=0, le=10)


@app.post("/api/precipitation")
def precipitation_api(request: PrecipitationInput):
    default_boundary = request.basin is None
    result = precipitation(
        basin_feature(municipal_boundary() if default_boundary else request.basin),
        [station.model_dump() for station in request.stations],
        cell_size_m=request.cell_size_m,
        band_width_mm=request.band_width_mm,
        power=request.power,
    )
    return {**result, "area_source": "municipal_reference" if default_boundary else "provided_basin"}


AbstractionRatio = Annotated[float, Field(ge=0, le=1)]
AntecedentMoisture = Literal["dry", "normal", "wet"]


class RunoffParameters(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    precipitation_mm: float = Field(ge=0, le=100_000)
    intensity_mm_h: float = Field(ge=0, le=100_000)
    runoff_coefficient: float = Field(ge=0, le=1)
    curve_number: float = Field(ge=30, le=100)
    moisture: AntecedentMoisture = "normal"
    initial_abstraction_ratio: AbstractionRatio = DEFAULT_INITIAL_ABSTRACTION_RATIO
    concentration_minutes: float | None = Field(default=None, ge=0.001)
    duration_minutes: float | None = Field(default=None, ge=0.001)
    impervious_pct: float = Field(default=0, ge=0, le=100)
    vegetation_pct: float = Field(default=0, ge=0, le=100)
    vegetation_coefficient: float = Field(default=0.2, ge=0, le=1)
    vegetation_curve_number: float = Field(default=61, ge=30, le=100)
    impervious_coefficient: float = Field(default=0.9, ge=0, le=1)
    impervious_curve_number: float = Field(default=98, ge=30, le=100)

    @model_validator(mode="after")
    def cover_limit(self):
        if self.impervious_pct + self.vegetation_pct > 100:
            raise ValueError("Impermeabilización y cobertura vegetal deben sumar como máximo 100 %.")
        return self


class RunoffInput(RunoffParameters):
    area_km2: float = Field(gt=0, le=1_000_000)


def surface_parameters(request: RunoffParameters):
    impervious = request.impervious_pct / 100
    vegetation = request.vegetation_pct / 100
    remainder = max(0, 1 - impervious - vegetation)
    fractions = [remainder, impervious, vegetation]
    coefficient = area_weighted_mean(
        [request.runoff_coefficient, request.impervious_coefficient, request.vegetation_coefficient], fractions,
    )
    curve_number = area_weighted_mean(
        [request.curve_number, request.impervious_curve_number, request.vegetation_curve_number], fractions,
    )
    # Preserve the valid endpoints when the weighted sum rounds by one ulp.
    coefficient = min(1.0, max(0.0, coefficient))
    curve_number = min(100.0, max(30.0, curve_number))
    return coefficient, curve_number, remainder


@app.post("/api/runoff")
def runoff_api(request: RunoffInput):
    coefficient, curve_number, remainder = surface_parameters(request)
    result = runoff(request.precipitation_mm, request.intensity_mm_h, request.area_km2,
                    coefficient, curve_number, moisture=request.moisture,
                    concentration_minutes=request.concentration_minutes,
                    duration_minutes=request.duration_minutes,
                    initial_abstraction_ratio=request.initial_abstraction_ratio)
    return {**result, "composition": {"effective_coefficient": coefficient,
                                      "effective_curve_number": curve_number,
                                      "remainder_pct": remainder * 100}}


class ScsEventInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    rainfall_mm_by_interval: list[Annotated[float, Field(ge=0, le=MAX_EVENT_RAIN_MM)]] = Field(
        min_length=1, max_length=2_000,
    )
    area_km2: float = Field(gt=0, le=1_000_000)
    curve_number: float = Field(ge=30, le=100)
    moisture: AntecedentMoisture = "normal"
    initial_abstraction_ratio: AbstractionRatio = DEFAULT_INITIAL_ABSTRACTION_RATIO


@app.post("/api/hydrology/scs-cn/event")
def scs_event_api(request: ScsEventInput):
    event = scs_cn_event(**request.model_dump())
    return jsonable_encoder(event, custom_encoder={np.ndarray: np.ndarray.tolist})


class IdfCurve(BaseModel):
    """i = K·T^m / (t + c)^n en mm/h con t en minutos (coeficientes de una estación o estudio local)."""
    model_config = ConfigDict(allow_inf_nan=False)
    k: float = Field(gt=0, le=1_000_000)
    m: float = Field(ge=0, le=2)
    c: float = Field(ge=0, le=500)
    n: float = Field(gt=0, le=3)
    return_period_years: float = Field(gt=1, le=10_000)


class HydrographInput(RunoffInput):
    concentration_minutes: float = Field(ge=1, le=10_000)
    duration_minutes: float = Field(ge=1, le=1440)
    dt_minutes: float | None = Field(default=None, ge=0.5, le=120)
    idf: IdfCurve | None = None
    peak_position: float = Field(default=0.5, ge=0, le=1)
    return_period_years: float = Field(default=10, gt=1, le=10_000)
    # Sin IDF: bloque uniforme o hietograma sintético triangular (Yen y Chow, 1980) con la P total.
    storm_shape: Literal["uniforme", "triangular"] = "uniforme"


@app.post("/api/hidrograma")
def hydrograph_api(request: HydrographInput):
    """Hidrograma de crecida: hietograma de diseño, exceso SCS-CN e HU adimensional NRCS."""
    from .hydrograph import design_hyetograph, flood_hydrograph, idf_intensity, rational_frequency_factor
    coefficient, curve_number, remainder = surface_parameters(request)
    tc, duration = request.concentration_minutes, request.duration_minutes
    target = request.dt_minutes or max(0.5, 0.133 * tc)
    steps = max(1, int(np.ceil(duration / target - 1e-9)))
    dt = duration / steps
    idf = request.idf.model_dump() if request.idf else None
    if idf is None and request.storm_shape == "triangular":
        from .hyetograph import triangular_hyetograph
        storm = triangular_hyetograph(duration, dt, total_mm=request.precipitation_mm,
                                      peak_position=request.peak_position)
    else:
        storm = design_hyetograph(duration, dt, total_mm=request.precipitation_mm, idf=idf,
                                  peak_position=request.peak_position)
    flood = flood_hydrograph(rain_mm=storm["rain_mm"], dt_min=dt, area_km2=request.area_km2,
                             curve_number=curve_number, tc_min=tc, moisture=request.moisture,
                             initial_abstraction_ratio=request.initial_abstraction_ratio)
    period = request.idf.return_period_years if request.idf else request.return_period_years
    factor = rational_frequency_factor(period)
    design_intensity = (float(idf_intensity(tc, period, idf["k"], idf["m"], idf["c"], idf["n"])) if idf
                        else request.intensity_mm_h)
    adjusted = min(1.0, coefficient * factor)
    rational = {
        "coefficient": coefficient, "frequency_factor": factor, "adjusted_coefficient": adjusted,
        "intensity_mm_h": design_intensity,
        "intensity_source": "IDF evaluada en t = Tc" if idf else "intensidad ingresada",
        "peak_m3_s": adjusted * design_intensity * request.area_km2 / 3.6,
        "return_period_years": period,
    }
    return jsonable_encoder({
        "storm": storm, "flood": flood, "rational": rational, "dt_min": dt,
        "composition": {"effective_coefficient": coefficient, "effective_curve_number": curve_number,
                        "remainder_pct": remainder * 100},
    }, custom_encoder={np.ndarray: np.ndarray.tolist})


class ConcentrationInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    length_km: float = Field(gt=0, le=500)
    relief_m: float = Field(gt=0, le=6000)
    curve_number: float | None = Field(default=None, ge=30, le=100)


@app.post("/api/tiempo-concentracion")
def concentration_api(request: ConcentrationInput):
    from .hydrograph import concentration_times
    return concentration_times(request.length_km, request.relief_m, curve_number=request.curve_number)


Volume = Annotated[float, Field(ge=0)]


class WaterBalanceInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    precipitation_m3: Volume
    inflow_m3: Volume = 0.0
    infiltration_m3: Volume = 0.0
    evaporation_m3: Volume = 0.0
    outflow_m3: Volume = 0.0
    initial_storage_m3: Volume = 0.0
    final_storage_m3: Volume = 0.0
    other_losses_m3: Volume = 0.0


@app.post("/api/hydrology/balance")
def water_balance_api(request: WaterBalanceInput):
    return water_balance(**request.model_dump())


class ScenarioInput(BaseModel):
    basin: dict
    baseline: RunoffParameters
    alternative: RunoffParameters
    rainfall_zones: dict | None = None


@app.post("/api/scenarios/map")
def scenario_map_api(request: ScenarioInput):
    from .scenario import compare_runoff_map

    def effective(parameters):
        coefficient, curve_number, _ = surface_parameters(parameters)
        return parameters.model_dump() | {"runoff_coefficient": coefficient, "curve_number": curve_number}

    return compare_runoff_map(
        basin_feature(request.basin), effective(request.baseline), effective(request.alternative),
        rainfall_zones=request.rainfall_zones,
    )


def read_upload(file: UploadFile, limit: int) -> bytes:
    try:
        contents = file.file.read(limit + 1)
    finally:
        file.file.close()
    if not contents:
        raise ValueError("El archivo está vacío.")
    if len(contents) > limit:
        raise HTTPException(413, f"El archivo supera el límite de {limit // 1024**2} MiB.")
    return contents


@app.post("/api/stations")
def stations_api(file: UploadFile = File()):
    return import_stations(file.filename or "", read_upload(file, 8 * 1024**2))


def attachment(content, content_type, suffix):
    return Response(content, media_type=content_type,
                    headers={"Content-Disposition": f'attachment; filename="hydropamplona.{suffix}"'})


class ExportInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    title: str = Field(default="Resultados de simulación", max_length=250)
    rows: list[dict[str, str | int | float | bool | None]] = Field(default_factory=list, max_length=5000)
    geography: dict | None = None
    # Datos del escenario activo: el servidor recalcula los resultados para el informe técnico.
    hydrology: RunoffInput | None = None
    method: Literal["rational", "scs_cn"] = "rational"
    dataset: str | None = Field(default=None, max_length=120)
    # Tormenta de diseño del panel (modo, IDF, posición del pico, período de retorno) para el hidrograma.
    design: dict | None = None


@app.post("/api/export/{file_format}")
def export_api(file_format: Literal["csv", "xlsx", "pdf", "geojson", "gpkg"], request: ExportInput):
    if file_format in ("geojson", "gpkg"):
        collection = request.geography
        if not collection or collection.get("type") != "FeatureCollection":
            raise ValueError("El archivo geográfico requiere una colección de entidades GeoJSON.")
        if file_format == "geojson":
            return attachment(json.dumps(collection, ensure_ascii=False).encode("utf-8"),
                              "application/geo+json", "geojson")
        from .terrain import export_geopackage
        return attachment(export_geopackage(collection), "application/geopackage+sqlite3", "gpkg")
    if file_format == "pdf" and len(request.rows) > 500:
        raise ValueError("El informe PDF admite hasta 500 filas. Usa CSV o XLSX para reunir más filas.")
    if request.hydrology is not None and file_format in ("pdf", "xlsx"):
        inputs = request.hydrology.model_dump()
        result = runoff_api(request.hydrology)
        flood = None
        if (inputs.get("concentration_minutes") or 0) >= 1 and (inputs.get("duration_minutes") or 0) >= 1:
            design = request.design or {}
            try:
                flood = hydrograph_api(HydrographInput(
                    **inputs, idf=design.get("idf") if design.get("mode") == "idf" else None,
                    storm_shape="triangular" if design.get("mode") == "triangular" else "uniforme",
                    peak_position=design.get("peak_position", 0.5), return_period_years=design.get("return_period_years", 10),
                ))
            except ValueError:
                flood = None  # tormenta de diseño inválida: el informe sale sin el hidrograma
        if file_format == "pdf":
            from .report import technical_report
            content = technical_report(title=request.title, inputs=inputs, result=result, method=request.method,
                                       rows=request.rows, dataset=request.dataset, build=build_info(), flood=flood)
            return attachment(content, "application/pdf", "pdf")
        content, media_type = table_file("xlsx", request.title, request.rows,
                                         hydrology=(inputs, result, request.method, flood))
        return attachment(content, media_type, "xlsx")
    if not request.rows:
        raise ValueError("Se requiere al menos una fila de resultados.")
    content, media_type = table_file(file_format, request.title, request.rows)
    return attachment(content, media_type, file_format)


@lru_cache(maxsize=1)
def learning_result():
    from .learning import evaluate_synthetic
    return evaluate_synthetic()


@app.get("/api/learning")
def learning_api():
    return learning_result()


# DEM integrados. El de municipio es un DSM de 30 m; el de la cabecera, un DTM de
# 4 m derivado de las curvas IGAC 1:1000 (docs/ciencia/12-evaluacion-datos-locales.md).
# La profundidad de quema se eligió con el análisis de sensibilidad de ese documento.
BUNDLED_DEMS = {
    "municipio": {
        "dem": "pamplona-dem.tif",
        "streams": "pamplona-hidrografia.geojson",
        "burn_depth_m": 5.0,
        "description": "Copernicus GLO-30, DSM de ~30 m, alturas EGM2008",
        "streams_description": "Drenaje sencillo IGAC 1:25 000",
        "buildings": None,
    },
    "cabecera": {
        "dem": "pamplona-dtm-cabecera-4m.tif",
        "streams": "pamplona-drenaje-cabecera.geojson",
        "burn_depth_m": 2.0,
        "description": (
            "DTM de 4 m por TIN de curvas IGAC 1:1000 (cabecera). Datum vertical no declarado "
            "por la fuente [verificar]; no se mezcla con el DSM del municipio."
        ),
        "streams_description": "Drenaje sencillo y doble IGAC 1:1000",
        "buildings": "pamplona-edificaciones-cabecera.geojson",
    },
}
DemSource = Literal["municipio", "cabecera"]


def default_dem(source: str = "municipio"):
    path = DATA / BUNDLED_DEMS[source]["dem"]
    if not path.exists():
        raise HTTPException(404, "El DEM integrado no está disponible. Carga un GeoTIFF.")
    return path


@lru_cache(maxsize=2)
def bundled_streams(source: str) -> bytes | None:
    from shapely import to_wkb
    from shapely.geometry import shape
    from shapely.ops import unary_union

    path = DATA / BUNDLED_DEMS[source]["streams"]
    if not path.exists():
        return None
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    return to_wkb(unary_union([shape(feature["geometry"]) for feature in features]))


def routing_options(source: str | None, condition: bool) -> dict:
    """Opciones de acondicionamiento: quema de cauces solo en los DEM integrados."""
    if source is None or not condition:
        return {"condition": condition}
    return {
        "condition": True,
        "streams_wkb": bundled_streams(source),
        "burn_depth_m": BUNDLED_DEMS[source]["burn_depth_m"],
    }


def dem_metadata(source: str | None) -> dict:
    if source is None:
        return {"source": "archivo", "description": "DEM cargado por el usuario, sin quema de cauces"}
    entry = BUNDLED_DEMS[source]
    return {"source": source, "description": entry["description"],
            "streams": entry["streams_description"], "burn_depth_m": entry["burn_depth_m"],
            "streams_file": f"/data/{entry['streams']}",
            "buildings_file": f"/data/{entry['buildings']}" if entry["buildings"] else None}


@lru_cache(maxsize=4)
def default_analysis(source: str, condition: bool):
    from .terrain import analyze_dem
    result = analyze_dem(default_dem(source).read_bytes(), **routing_options(source, condition))
    return {**result, "dem": dem_metadata(source)}


@app.get("/api/terrain")
def get_terrain(
    fuente: DemSource = Query(default="municipio"),
    acondicionar: bool = Query(default=True),
):
    return default_analysis(fuente, acondicionar)


@app.post("/api/terrain")
def custom_terrain(file: UploadFile = File(), acondicionar: bool = Query(default=True)):
    from .terrain import analyze_dem
    result = analyze_dem(read_upload(file, 32 * 1024**2), condition=acondicionar)
    return {**result, "dem": dem_metadata(None)}


@app.post("/api/terrain/catchment")
def terrain_catchment(
    longitude: float = Query(ge=-180, le=180),
    latitude: float = Query(ge=-90, le=90),
    fuente: DemSource = Query(default="municipio"),
    acondicionar: bool = Query(default=True),
    ajuste_m: float = Query(default=0.0, ge=0, le=500),
    umbral_km2: float | None = Query(default=None, gt=0, le=50),
    file: UploadFile | None = File(default=None),
):
    from .terrain import delineate_catchment

    if file is None:
        return _bundled_catchment(longitude, latitude, fuente, acondicionar, ajuste_m, umbral_km2)
    contents, options = read_upload(file, 32 * 1024**2), routing_options(None, acondicionar)
    result = delineate_catchment(contents, longitude, latitude, snap_radius_m=ajuste_m,
                                 stream_threshold_km2=umbral_km2, **options)
    return {**result, "dem": dem_metadata(None)}


@lru_cache(maxsize=16)
def _bundled_catchment(longitude: float, latitude: float, fuente: str, acondicionar: bool,
                       ajuste_m: float, umbral_km2: float | None) -> dict:
    from .terrain import delineate_catchment
    result = delineate_catchment(default_dem(fuente).read_bytes(), longitude, latitude, snap_radius_m=ajuste_m,
                                 stream_threshold_km2=umbral_km2, **routing_options(fuente, acondicionar))
    return {**result, "dem": dem_metadata(fuente)}


# Río Pamplonita aguas abajo del casco urbano: la cuenca D8 de este punto contiene todo el
# perímetro urbano (pamplona-urbano.geojson) sobre el DSM Copernicus de 30 m.
PAMPLONITA_OUTLET = {"longitude": -72.62627, "latitude": 7.38941}


@app.get("/api/cuenca/pamplonita")
def pamplonita_catchment(umbral_km2: float | None = Query(default=None, gt=0, le=50)):
    """Cuenca del río Pamplonita hasta la salida del casco urbano, con red y morfometría."""
    result = _bundled_catchment(PAMPLONITA_OUTLET["longitude"], PAMPLONITA_OUTLET["latitude"],
                                "municipio", True, 0.0, umbral_km2)
    return {**result, "nombre": "Río Pamplonita hasta la salida del casco urbano",
            "criterio_salida": ("Punto sobre el cauce D8 del río Pamplonita aguas abajo de la cabecera, "
                                "elegido para que la cuenca contenga todo el perímetro urbano.")}


SimDomain = Literal["zona", "cabecera"]


def _simulation_grid(domain: str = "zona"):
    """Malla de la simulación 3D: "zona" = recuadro regional de 18×18 km a 30 m; "cabecera" = casco a 8 m."""
    if domain == "zona":
        from .simulation import regional_simulation_grid
        options = routing_options("municipio", True)
        return regional_simulation_grid(str(default_dem("municipio")), str(DATA / "ciudad3d"),
                                        options["streams_wkb"], options["burn_depth_m"])
    if domain != "cabecera":
        raise ValueError("Dominio de simulación no válido: use 'zona' o 'cabecera'.")
    from .simulation import simulation_grid
    options = routing_options("cabecera", True)
    return simulation_grid(str(default_dem("cabecera")), str(DATA / "ciudad3d"),
                           options["streams_wkb"], options["burn_depth_m"])


@app.get("/api/simulacion/malla", include_in_schema=False)
def simulation_mesh(dominio: SimDomain = Query(default="zona")):
    """Malla binaria de la simulación (ver backend/simulation.py, grid_bytes)."""
    from .simulation import grid_bytes
    grid = _simulation_grid(dominio)
    return Response(grid_bytes(grid), media_type="application/octet-stream", headers={
        "X-Filas": str(grid["rows"]), "X-Columnas": str(grid["columns"]), "Cache-Control": "public, max-age=3600",
    })


@app.get("/api/simulacion/lluvia")
def simulation_rain(
    precipitacion_mm: float = Query(default=42, gt=0, le=500),
    duracion_min: float = Query(default=60, ge=5, le=1440),
    humedad: Literal["dry", "normal", "wet"] = Query(default="normal"),
    dominio: SimDomain = Query(default="zona"),
):
    """Tabla de exceso SCS-CN por CN e intervalo para animar la escorrentía en Ciudad 3D."""
    from .simulation import rain_event
    return rain_event(_simulation_grid(dominio), precipitacion_mm, duracion_min, humedad)


@lru_cache(maxsize=8)
def _simulation_summary(precipitation_mm: float, duration_min: float, moisture: str, scale_mode: str,
                        domain: str = "zona") -> dict:
    from .simulation import rain_event, simulation_summary
    grid = _simulation_grid(domain)
    return simulation_summary(grid, rain_event(grid, precipitation_mm, duration_min, moisture), scale_mode)


def simulation_snapshot(precipitation_mm: float, duration_min: float, moisture: str = "normal",
                        scale_mode: str = "auto", domain: str = "zona") -> dict:
    """Resultado de la simulación 3D integrada (mismo cálculo que el visor), en caché por evento."""
    if not (0 < precipitation_mm <= 500 and 5 <= duration_min <= 1440):
        raise ValueError("La simulación 3D admite P en (0, 500] mm y D entre 5 y 1440 min.")
    if moisture not in ("dry", "normal", "wet") or scale_mode not in ("auto", "fija"):
        raise ValueError("Humedad o modo de escala no válidos.")
    if domain not in ("zona", "cabecera"):
        raise ValueError("Dominio de simulación no válido: use 'zona' o 'cabecera'.")
    return _simulation_summary(round(precipitation_mm, 4), round(duration_min, 4), moisture, scale_mode, domain)


@app.get("/api/simulacion/escala")
def simulation_scale(
    precipitacion_mm: float = Query(default=42, gt=0, le=500),
    duracion_min: float = Query(default=60, ge=5, le=1440),
    humedad: Literal["dry", "normal", "wet"] = Query(default="normal"),
    modo: Literal["auto", "fija"] = Query(default="auto"),
    dominio: SimDomain = Query(default="zona"),
):
    """Escala cromática de la escorrentía del evento (mínimo, máximo y clases) para la leyenda del visor."""
    from .simulation import rain_event, runoff_scale
    grid = _simulation_grid(dominio)
    return runoff_scale(grid, rain_event(grid, precipitacion_mm, duracion_min, humedad), modo)


GLOBAL_WATERSHED_URL = "https://mghydro.com/app/watershed_api"


@lru_cache(maxsize=64)
def _global_watershed(longitude: float, latitude: float) -> dict:
    import urllib.parse
    import urllib.request

    from pyproj import Geod
    from shapely.geometry import shape

    query = urllib.parse.urlencode({"lat": f"{latitude:.6f}", "lng": f"{longitude:.6f}", "precision": "high"})
    request = urllib.request.Request(f"{GLOBAL_WATERSHED_URL}?{query}", headers={"User-Agent": "HydroPamplona-AI"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            document = json.loads(response.read().decode("utf-8"))
    except Exception as error:  # Red, tiempo de espera o respuesta no JSON.
        raise HTTPException(502, f"Global Watershed no respondió: {error}") from error
    features = document.get("features") if isinstance(document, dict) else None
    if not features:
        raise HTTPException(502, "Global Watershed no devolvió una cuenca para ese punto.")
    geometry = shape(features[0]["geometry"])
    area_m2 = abs(Geod(ellps="WGS84").geometry_area_perimeter(geometry)[0])
    return {
        "basin": {"type": "Feature", "geometry": features[0]["geometry"],
                  "properties": {"name": "Cuenca Global Watershed (MERIT-Hydro)"}},
        "area_km2": area_m2 / 1e6,
        "source": "Global Watershed, M. Heberger (mghydro.com), sobre MERIT-Hydro y MERIT-Basins (~90 m)",
        "license": "Datos derivados de MERIT-Hydro: CC BY-NC 4.0 u ODbL 1.0 según mghydro; servicio experimental.",
        "note": ("Referencia regional a ~90 m: sirve para contrastar el orden de magnitud y la divisoria, "
                 "no para cuencas urbanas pequeñas (menos de unos 5 km²)."),
    }


@app.get("/api/terrain/catchment/global")
def global_catchment(longitude: float = Query(ge=-180, le=180), latitude: float = Query(ge=-90, le=90)):
    """Cuenca de referencia de Global Watershed para comparar con la delimitación local."""
    return _global_watershed(round(longitude, 5), round(latitude, 5))


def terrain_file(contents, layer, options):
    from .terrain import export_dem
    return attachment(export_dem(contents, layer, **options), "image/tiff", "tif")


TerrainLayer = Literal["slope", "direction", "accumulation", "elevation", "conditioned"]


@app.get("/api/terrain/{layer}")
def get_terrain_export(
    layer: TerrainLayer,
    fuente: DemSource = Query(default="municipio"),
    acondicionar: bool = Query(default=True),
):
    return terrain_file(default_dem(fuente).read_bytes(), layer, routing_options(fuente, acondicionar))


@app.post("/api/terrain/{layer}")
def post_terrain_export(layer: TerrainLayer, file: UploadFile = File(), acondicionar: bool = Query(default=True)):
    return terrain_file(read_upload(file, 32 * 1024**2), layer, routing_options(None, acondicionar))


PUBLIC_DATA = {
    "pamplona.geojson", "pamplona-urbano.geojson", "pamplona-relieve.png",
    "pamplona-dem.tif", "pamplona-cobertura.tif", "pamplona-cobertura.png",
    "pamplona-metadatos.json", "pamplona-malla.json", "pamplona-curvas.geojson",
    "pamplona-pendientes.png", "pamplona-estaciones.geojson",
    "pamplona-hidrografia.geojson", "pamplona-subzonas.geojson",
    "pamplona-dtm-cabecera-2m.tif", "pamplona-dtm-cabecera-4m.tif", "pamplona-drenaje-cabecera.geojson",
    "pamplona-edificaciones-cabecera.geojson", "pamplona-nasa-power.json",
}


CITY3D = DATA / "ciudad3d"
CITY3D_FILES = {
    "manifest.json", "urbano-dtm-4m.bin", "regional-dsm-30m.bin", "urbano-cobertura.png",
    "regional-cobertura.png", "edificaciones.json", "nombres.json", "arboles.json",
}


@app.get("/data/ciudad3d/{name}", include_in_schema=False)
def get_city3d(name: str):
    path = CITY3D / name
    if name not in CITY3D_FILES or not path.is_file():
        raise HTTPException(404, "Capa no disponible.")
    media = "application/octet-stream" if name.endswith(".bin") else None
    return FileResponse(path, media_type=media, headers={"Cache-Control": "public, max-age=3600"})


@app.get("/data/{name}", include_in_schema=False)
def get_data(name: str):
    path = DATA / name
    if name not in PUBLIC_DATA or not path.is_file():
        raise HTTPException(404, "Capa no disponible.")
    return FileResponse(path)


if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def frontend():
    index = DIST / "index.html"
    if not index.exists():
        raise HTTPException(503, "Compila el frontend con npm run build.")
    return FileResponse(index)


class SnapshotInput(BaseModel):
    """Escenario completo de la interfaz: el servidor recalcula cada módulo y arma una instantánea única."""
    model_config = ConfigDict(allow_inf_nan=False)
    title: str = Field(default="Memoria de cálculo hidrológico", max_length=250)
    project: str | None = Field(default=None, max_length=250)
    data_status: str | None = Field(default=None, max_length=250)
    hydrology: RunoffInput
    method: Literal["rational", "scs_cn"] = "rational"
    design: dict | None = None
    stations: list[dict] = Field(default_factory=list, max_length=500)
    records: list[dict] = Field(default_factory=list, max_length=20000)
    rain_source: str | None = Field(default=None, max_length=2000)
    synthetic: bool = False
    basin: dict | None = None
    cell_size_m: float | None = Field(default=None, gt=0, le=5000)
    band_width_mm: float | None = Field(default=None, gt=0, le=500)
    power: float | None = Field(default=None, gt=0, le=6)
    scenarios: list[dict] = Field(default_factory=list, max_length=20)
    catchment: dict | None = None
    simulation: dict | None = None
    rows: list[dict[str, str | int | float | bool | None]] = Field(default_factory=list, max_length=5000)
    geography: dict | None = None
    modules: list[str] | None = None
    files: list[Literal["xlsx", "pdf", "json", "csv", "geojson", "gpkg", "tif"]] | None = None
    images: dict[str, str] | None = None

    @model_validator(mode="after")
    def check_images(self):
        total = sum(len(v) for v in (self.images or {}).values())
        if total > 12 * 1024**2:
            raise ValueError("Las capturas del visor superan 12 MB en total.")
        return self


def _snapshot(request: SnapshotInput) -> dict:
    from .snapshot import build_snapshot
    return build_snapshot(request.model_dump(), build_info())


@app.post("/api/exportacion/{file_format}")
def full_export_api(file_format: Literal["xlsx", "pdf", "json", "zip"], request: SnapshotInput):
    """Exportación integral: libro de Excel de 16 hojas, memoria PDF, JSON o paquete ZIP con metadatos."""
    snapshot = _snapshot(request)
    stem = f"hydrolab-{snapshot['meta']['id'].lower()}"
    if file_format == "json":
        from .package import snapshot_json
        content, media = snapshot_json(snapshot), "application/json"
    elif file_format == "xlsx":
        from .workbook import build_workbook
        content, media = build_workbook(snapshot), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif file_format == "pdf":
        from .memoria import build_report
        content, media = build_report(snapshot), "application/pdf"
    else:
        from .package import build_package
        content, media = build_package(snapshot, request.model_dump()), "application/zip"
    return Response(content, media_type=media,
                    headers={"Content-Disposition": f'attachment; filename="{stem}.{file_format}"',
                             "X-Escenario": snapshot["meta"]["id"]})
