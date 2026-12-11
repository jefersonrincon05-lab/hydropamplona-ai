import type { Feature, FeatureCollection, GeoJsonObject, Geometry } from 'geojson'

export type Geography = FeatureCollection<Geometry, Record<string, unknown>>
export type Basin = Geometry | Feature | Geography
export type Method = 'rational' | 'scs_cn'
export type Moisture = 'dry' | 'normal' | 'wet'

export interface RunoffInput {
  precipitation_mm: number
  intensity_mm_h: number
  duration_minutes: number
  area_km2: number
  runoff_coefficient: number
  curve_number: number
  initial_abstraction_ratio: number
  moisture: Moisture
  concentration_minutes: number
  impervious_pct: number
  vegetation_pct: number
}

export interface RunoffResult {
  runoff_mm: number
  volume_m3: number
  peak_m3_s: number | null
  losses_mm: number
  warnings?: string[]
  water_balance?: { residual_m3: number; relative_error: number; within_tolerance: boolean }
  [key: string]: unknown
}

export type Runoff = Record<Method, RunoffResult> & {
  composition?: { effective_coefficient: number; effective_curve_number: number; remainder_pct: number }
}

export interface Station {
  id: string
  longitude: number
  latitude: number
  precipitation_mm: number
}

export interface RainRecord extends Station {
  timestamp?: string | null
}

export interface RainResult {
  area_km2: number
  arithmetic_mm: number
  thiessen_mm: number
  isohyet_mm: number
  thiessen: Geography
  isohyets: Geography
  thiessen_areas: Record<string, unknown>[]
  isohyet_areas: Record<string, unknown>[]
  grid_cell_size_m: number
}

export interface RainData {
  stations: Station[]
  records?: RainRecord[]
  timestamp?: string | null
  provenance?: unknown
  scenario?: Partial<RunoffInput>
  fecha?: string
  hietograma_10min?: [string, number][]
  inicio?: string
  fin?: string
  max_10min_mm?: number
  excluidas?: string[]
}

export type TerrainSource = 'municipio' | 'cabecera'

export interface TerrainConditioning {
  conditioned: boolean
  method: string
  burned_cells?: number
  burn_depth_m?: number
  filled_cells?: number
  max_fill_m?: number
  fill_volume_m3?: number
  references?: string[]
}

/** Malla regular para la vista 3D (ver backend/terrain.py::_scene). */
export interface Scene3D {
  rows: number
  columns: number
  /** Afín de los centros de vértice: x = a·(col+½) + b·(fila+½) + c; y = d·(col+½) + e·(fila+½) + f. */
  transform: [number, number, number, number, number, number]
  elevation_m: (number | null)[]
  /** Ajuste afín de lon/lat WGS84 a x/y del CRS de la malla. */
  geo_to_grid?: [number, number, number, number, number, number]
  spacing_m?: number
  geo_fit_max_error_m?: number
  aggregation?: string
  /** Red D8 a resolución completa: [x1, y1, x2, y2, …] en el CRS de la malla. */
  network?: { segments_m: number[]; area_km2: number[]; threshold_km2: number; note?: string }
}

export interface TerrainDem {
  source: string
  description: string
  streams?: string
  burn_depth_m?: number
  streams_file?: string
  buildings_file?: string | null
}

export interface TerrainResult {
  flow_paths?: Geography
  conditioning?: TerrainConditioning
  scene?: Scene3D
  dem?: TerrainDem
  [key: string]: unknown
}

export interface Relief {
  bounds: [[number, number], [number, number]]
  url?: string
  dem_citation?: string
  land_cover_citation?: string
  slope_degrees_colors?: [number, string][]
  land_cover_classes?: { code: number; name: string; color: string }[]
}

export type { GeoJsonObject }

export interface IdfCurve { k: number; m: number; c: number; n: number; return_period_years: number }

export interface DesignStormSettings {
  mode: 'uniforme' | 'idf' | 'triangular'
  idf: IdfCurve
  peak_position: number
  return_period_years: number
}

export interface FloodResult {
  dt_min: number
  storm: { mode: string; dt_min: number; rain_mm: number[]; total_mm: number; idf?: IdfCurve & { intensity_for_duration_mm_h: number }
    triangular?: { peak_intensity_mm_h: number; time_to_peak_min: number; recession_min: number; advance_coefficient: number; equation: string; reference: string } }
  flood: {
    times_min: number[]; flow_m3_s: number[]; rain_mm: number[]; excess_mm: number[]; losses_mm: number[]
    peak_m3_s: number; time_to_peak_min: number; volume_m3: number; excess_volume_m3: number; volume_error_pct: number
    runoff_mm: number; rain_total_mm: number; recommended_dt_min: number; warnings: string[]
    unit_hydrograph: { tp_h: number; lag_h: number; qp_m3_s_mm: number; volume_scale: number; ordinates_m3_s_mm: number[] }
    curve_number: { input_cn: number; adjusted_cn: number; retention_mm: number; initial_abstraction_mm: number }
  }
  rational: { coefficient: number; frequency_factor: number; adjusted_coefficient: number; intensity_mm_h: number; intensity_source: string; peak_m3_s: number; return_period_years: number }
}

export interface ConcentrationResult {
  length_km: number; relief_m: number; slope_m_m: number
  methods: { id: string; name: string; tc_min: number; formula: string; range: string }[]
  mean_min: number; median_min: number; min_min: number; max_min: number; spread_pct: number
}
