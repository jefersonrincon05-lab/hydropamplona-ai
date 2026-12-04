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

export type Runoff = Record<Method, RunoffResult>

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

export interface TerrainResult {
  flow_paths?: Geography
  conditioning?: TerrainConditioning
  dem?: { source: string; description: string; streams?: string; burn_depth_m?: number }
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
