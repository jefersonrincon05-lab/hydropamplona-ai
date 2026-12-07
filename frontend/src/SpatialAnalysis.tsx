import { useEffect, useState } from 'react'
import { ArrowDownToLine, GitCompareArrows, MapPin } from 'lucide-react'
import { api, download, format, saveLocal } from './api'
import { CardHeader, Notice, scenarioInput, scenarios, Table } from './panels'
import { NumericField } from './fields'
import type { Basin, Geography, Method, RunoffInput } from './types'

export type Coordinate = { longitude: number; latitude: number }

export interface Catchment {
  basin: Basin
  outlet: Coordinate & { snap_distance_m: number }
  area_km2: number
  cells: number
  touches_dem_edge: boolean
  touches_nodata: boolean
  dem: { source: 'municipio' | 'cabecera' | 'archivo'; description: string; streams?: string }
  nombre?: string
  criterio_salida?: string
  morfometria?: Morphometry | null
  morphometry?: {
    perimetro_km: number
    coeficiente_compacidad_gravelius: number | null
    factor_forma_horton: number | null
    longitud_maxima_flujo_km: number
    cota_maxima_m: number
    cota_minima_m: number
    cota_media_m: number
    pendiente_media_cuenca_pct: number
    pendiente_media_cauce_pct: number | null
    nota: string
  }
}

type Num = number | null
export interface Morphometry {
  forma: { area_km2: number; perimetro_km: number; perimetro_escalonado_km: number; longitud_axial_km: number; ancho_medio_km: Num
    coeficiente_compacidad: Num; clase_compacidad: string | null; factor_forma: Num; relacion_circularidad: Num; relacion_elongacion: Num
    rectangulo_lado_mayor_km: Num; rectangulo_lado_menor_km: Num }
  relieve: { cota_maxima_m: number; cota_minima_m: number; cota_media_m: number; relieve_m: number; relacion_relieve: Num; numero_rugosidad: Num }
  drenaje: { densidad_drenaje_km_km2: Num; frecuencia_cauces_km2: Num; constante_mantenimiento_km2_km: Num; longitud_flujo_superficial_km: Num
    umbral_km2: number; orden_maximo: number; numero_cauces: number; longitud_total_km: number
    por_orden: { orden: number; numero: number; longitud_total_km: number; longitud_media_km: Num; relacion_bifurcacion: Num; relacion_longitudes: Num }[]
    relacion_bifurcacion_media: Num; relacion_bifurcacion_ponderada: Num; segmentos_dibujados: number; segmentos_omitidos: number
    referencia_cartografica: { longitud_km: number; densidad_drenaje_km_km2: Num } | null }
  cauce_principal: { longitud_km: number; cota_cabecera_m: number; cota_salida_m: number; desnivel_m: number; pendiente_media_pct: Num
    pendiente_taylor_schwarz_pct: Num; pendiente_10_85_pct: Num; sinuosidad: Num
    perfil: { distancia_km: number[]; cota_m: number[]; cota_dem_m: number[] }
    geometria: Basin | null }
  hipsometria: { altura_relativa: number[]; area_relativa_sobre: number[]; cotas_m: number[]; integral_hipsometrica: Num; etapa: string | null
    cota_mediana_m: number; bandas_m: number[]; frecuencia_pct: number[] }
  tiempo_concentracion: { methods: { id: string; name: string; tc_min: number; formula: string; range: string }[]; mean_min: number; spread_pct: number } | null
  red: Geography
  notas: string[]
}

interface Metrics {
  precipitation_mm: number
  rational: { runoff_mm: number; losses_mm: number; volume_m3: number }
  scs_cn: { runoff_mm: number; losses_mm: number; volume_m3: number }
}

export interface ScenarioMap {
  map: Geography
  spatial_model: 'thiessen' | 'uniform'
  area_km2: number
  baseline: Metrics
  alternative: Metrics
  difference: Metrics
}

export function OutletPanel({ candidate, picking, togglePicking, result, error, busy, onRun, onApply }: {
  candidate: Coordinate | null
  picking: boolean
  togglePicking: () => void
  result: Catchment | null
  error: string
  busy: boolean
  onRun: (coordinate: Coordinate) => void
  onApply: () => void
}) {
  // Centro de la cabecera municipal como valor inicial.
  const [longitude, setLongitude] = useState(-72.6477)
  const [latitude, setLatitude] = useState(7.3728)
  useEffect(() => {
    if (candidate) {
      setLongitude(Number(candidate.longitude.toFixed(7)))
      setLatitude(Number(candidate.latitude.toFixed(7)))
    }
  }, [candidate])
  // Extensión del DEM municipal; un DEM cargado por el usuario puede estar en otra zona.
  const outside = longitude < -72.85 || longitude > -72.5 || latitude < 7.23 || latitude > 7.5

  return <section className="card">
    <CardHeader title="Delimitar cuenca desde un punto de salida" subtitle="Área contribuyente derivada del DEM mediante D8" icon={<MapPin size={19} />} />
    <div className="panel-body module-stack">
      <form className="param-grid" onSubmit={(event) => {
        event.preventDefault()
        onRun({ longitude, latitude })
      }}>
        <NumericField id="outlet_longitude" label="Longitud" unit="°" value={longitude} min={-180} max={180} step={0.0001} allowNegative disabled={busy}
          onChange={setLongitude} hint="Al oeste de Greenwich la longitud es negativa (Pamplona ≈ −72,65°)." />
        <NumericField id="outlet_latitude" label="Latitud" unit="°" value={latitude} min={-90} max={90} step={0.0001} allowNegative disabled={busy}
          onChange={setLatitude} warning={outside ? 'El punto está fuera del DEM municipal de Pamplona (−72,85° a −72,50°; 7,23° a 7,50°). Solo sirve con un DEM propio que lo cubra.' : undefined}
          hint="Grados decimales (WGS84)." />
        <div className="param-actions">
          <button type="button" className="button" aria-pressed={picking} disabled={busy} onClick={togglePicking}>{picking ? 'Cancelar selección' : 'Elegir salida en el mapa'}</button>
          <button type="submit" className="button button-primary" disabled={busy}>{busy ? 'Procesando…' : 'Delimitar cuenca'}</button>
        </div>
      </form>
      {picking && <p className="muted" role="status">Selecciona el punto de salida en el mapa 2D. También puedes escribir las coordenadas.</p>}
      {error && <Notice warning>{error}</Notice>}
      {result && <>
        <div className="action-row">
          <strong>{format(result.area_km2, 4)} km²</strong>
          <span>{format(result.cells, 0)} celdas contribuyentes</span>
          <span>Ajuste al centro de celda: {format(result.outlet.snap_distance_m, 1)} m</span>
        </div>
        {(result.touches_dem_edge || result.touches_nodata) && <Notice warning>El área contribuyente toca el borde del DEM o celdas sin datos. Puede estar incompleta.</Notice>}
        <div className="action-row">
          <button type="button" className="button button-primary" onClick={onApply}>Usar área en el simulador</button>
          <button type="button" className="button" onClick={() => {
            const collection = { type: 'FeatureCollection', features: [result.basin] }
            saveLocal(new Blob([JSON.stringify(collection)], { type: 'application/geo+json' }), 'cuenca-d8.geojson')
          }}><ArrowDownToLine size={16} /> Cuenca GeoJSON</button>
        </div>
      </>}
      <p className="muted">D8 emplea el descenso local de mayor pendiente sobre el terreno seleccionado en «Relieve y flujo superficial», acondicionado con relleno de depresiones (priority-flood + ε) y quema de cauces IGAC. La salida no se desplaza al cauce: haz clic sobre la trayectoria D8.</p>
    </div>
  </section>
}

export function ScenarioMapPanel({ basin, baseline, method, rainfallZones, synthetic, onResult }: {
  basin: Basin | null
  baseline: RunoffInput
  method: Method
  rainfallZones?: Geography
  synthetic: boolean
  onResult: (result: ScenarioMap | null) => void
}) {
  const [selection, setSelection] = useState('')
  const [result, setResult] = useState<ScenarioMap | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [exportError, setExportError] = useState('')
  useEffect(() => {
    onResult(null)
    setResult(null)
    setError('')
    setExportError('')
    const option = scenarios.find(({ id }) => id === selection)
    if (!basin || !option) {
      setBusy(false)
      return
    }
    const controller = new AbortController()
    setBusy(true)
    api<ScenarioMap>('/api/scenarios/map', {
      basin, baseline, alternative: scenarioInput(baseline, option), rainfall_zones: rainfallZones,
    }, controller.signal).then((output) => {
      setResult(output)
      onResult(output)
    }).catch((failure: Error) => {
      if (!controller.signal.aborted) setError(failure.message)
    }).finally(() => {
      if (!controller.signal.aborted) setBusy(false)
    })
    return () => controller.abort()
  }, [basin, baseline, selection, rainfallZones, onResult])

  const rows = result ? [
    ['Lluvia media (mm)', result.baseline.precipitation_mm, result.alternative.precipitation_mm, result.difference.precipitation_mm],
    ['Escorrentía media (mm)', result.baseline[method].runoff_mm, result.alternative[method].runoff_mm, result.difference[method].runoff_mm],
    ['Volumen (m³)', result.baseline[method].volume_m3, result.alternative[method].volume_m3, result.difference[method].volume_m3],
  ].map(([metric, base, alternative, change]) => ({ metric, base, alternative, change })) : []

  return <section className="card">
    <CardHeader title="Comparación espacial de escorrentía" subtitle="Cambio de lámina entre los parámetros activos y un escenario alternativo" icon={<GitCompareArrows size={19} />} />
    <div className="panel-body module-stack">
      {!basin && <Notice>Importa una cuenca en Precipitación o delimítala en Territorio para calcular la comparación espacial.</Notice>}
      <div className="action-row">
        <label>Escenario alternativo <select value={selection} onChange={(event) => setSelection(event.target.value)} disabled={!basin}>
          <option value="">Seleccionar escenario</option>
          {scenarios.filter(({ id }) => id !== 'reference').map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
        </select></label>
        {busy && <span role="status">Calculando diferencia espacial…</span>}
      </div>
      {error && <Notice warning>{error}</Notice>}
      {result && <>
        <p className="muted">{format(result.area_km2, 3)} km² · {result.spatial_model === 'thiessen' ? 'Distribución relativa por Thiessen' : 'Lluvia uniforme en la cuenca'}. {result.spatial_model === 'thiessen' && synthetic ? 'Distribución basada en lluvia sintética.' : ''}</p>
        <Table rows={rows} columns={[[ 'metric', 'Indicador' ], ['base', 'Base'], ['alternative', 'Alternativa'], ['change', 'Alternativa − base']]} />
        <div className="action-row">{(['geojson', 'gpkg'] as const).map((format) => <button type="button" key={format} className="button" onClick={() => {
          setExportError('')
          void download(`/api/export/${format}`, `comparacion-escorrentia.${format}`, { geography: result.map })
            .catch((failure: Error) => setExportError(failure.message))
        }}><ArrowDownToLine size={16} /> {format === 'geojson' ? 'GeoJSON' : 'GeoPackage'}</button>)}</div>
        {exportError && <Notice warning>{exportError}</Notice>}
      </>}
      <p className="muted">El mapa muestra diferencias de lámina de escorrentía en mm. Los parámetros de suelo y cobertura se aplican por igual a cada zona del escenario.</p>
    </div>
  </section>
}
