import { useState } from 'react'
import { ArrowDownToLine, FileArchive } from 'lucide-react'
import { saveLocal } from './api'
import type { SimulationExport } from './CityView'
import type { Catchment } from './SpatialAnalysis'
import { CardHeader, type ScenarioResult } from './panels'
import type { Basin, DesignStormSettings, Geography, Method, RainData, RunoffInput } from './types'

/** Módulos del libro y de la memoria (claves de backend/snapshot.py). */
const MODULES: [string, string][] = [
  ['parametros', 'Datos de entrada'], ['coberturas', 'Coberturas'], ['resultados', 'Racional y SCS-CN'],
  ['hidrograma', 'Hidrograma de crecida'], ['crecida', 'Tormenta, IDF e hidrograma unitario'],
  ['estaciones', 'Estaciones'], ['thiessen', 'Thiessen'], ['isoyetas', 'Isoyetas'], ['escenarios', 'Escenarios'],
  ['cuenca', 'Cuenca y morfometría'], ['simulacion', 'Simulación 3D'], ['intensidad', 'Intensidad espacial'],
  ['validacion', 'Validación'], ['trazabilidad', 'Trazabilidad'],
]
const FILES: [string, string][] = [
  ['xlsx', 'Excel (16 hojas)'], ['pdf', 'Memoria PDF'], ['json', 'JSON'], ['csv', 'CSV'],
  ['geojson', 'GeoJSON'], ['gpkg', 'GeoPackage'], ['tif', 'GeoTIFF'],
]

export interface ExportContext {
  input: RunoffInput
  method: Method
  design: DesignStormSettings
  rainData: RainData | null
  synthetic: boolean
  rainSource: string
  basin: Basin | null
  cell: number
  band: number
  power: number
  scenarios: ScenarioResult[]
  catchment: Catchment | null
  streamThreshold: number | null
  simulation: SimulationExport | null
  geography?: Geography
  rows: Record<string, string | number | boolean | null>[]
}

function catchmentSpec(catchment: Catchment | null, threshold: number | null) {
  if (!catchment) return null
  if (catchment.nombre?.includes('Pamplonita')) return { tipo: 'pamplonita', umbral_km2: threshold }
  if (catchment.dem.source === 'archivo') return null  // un DEM cargado por el usuario no se reenvía al servidor
  return { longitude: catchment.outlet.longitude, latitude: catchment.outlet.latitude, fuente: catchment.dem.source,
    ajuste_m: 0, umbral_km2: threshold }
}

export function buildSnapshotInput(context: ExportContext, options: { modules?: string[]; files?: string[]; title?: string }) {
  const { input, rainData, simulation } = context
  const sim = simulation ?? { precipitation_mm: input.precipitation_mm, duration_min: Math.max(5, input.duration_minutes),
    moisture: input.moisture, scale_mode: 'auto' as const, domain: 'zona' as const, viewer_state: { 'Estado': 'no abierta en el visor; calculada en el servidor' } }
  return {
    title: options.title || 'Memoria de cálculo hidrológico',
    data_status: context.synthetic ? 'Escenario ilustrativo con lluvia sintética' : rainData?.fecha ? `Lluvia observada IDEAM del ${rainData.fecha} (datos.gov.co, s54a-sgyg) · demás parámetros de escenario` : rainData ? 'Escenario con estaciones cargadas por el usuario' : 'Escenario ilustrativo con parámetros editables',
    hydrology: input, method: context.method, design: context.design,
    stations: rainData?.stations ?? [], records: rainData?.records ?? [], rain_source: context.rainSource || null,
    synthetic: context.synthetic, basin: context.basin, cell_size_m: context.cell, band_width_mm: context.band, power: context.power,
    scenarios: context.scenarios.map((item) => ({ name: item.scenario.name, input: item.input })),
    catchment: catchmentSpec(context.catchment, context.streamThreshold),
    simulation: { precipitation_mm: sim.precipitation_mm, duration_min: sim.duration_min, moisture: sim.moisture,
      scale_mode: sim.scale_mode, domain: sim.domain, viewer_state: sim.viewer_state },
    rows: context.rows.slice(0, 5000), geography: context.geography ?? null,
    modules: options.modules ?? null, files: options.files ?? null,
    images: simulation?.capture ? { ciudad3d_simulacion: simulation.capture } : null,
  }
}

export function ExportModule({ context }: { context: ExportContext }) {
  const [custom, setCustom] = useState(false)
  const [modules, setModules] = useState<string[]>(MODULES.map(([key]) => key))
  const [files, setFiles] = useState<string[]>(FILES.map(([key]) => key))
  const [title, setTitle] = useState('Memoria de cálculo hidrológico')
  const [busy, setBusy] = useState('')
  const [message, setMessage] = useState('')

  async function run(format: 'zip' | 'xlsx' | 'pdf' | 'json') {
    setBusy(format)
    setMessage('Recalculando el escenario completo en el servidor (la primera vez incluye la simulación 3D, unos 10 s)…')
    const started = performance.now()
    try {
      const body = buildSnapshotInput(context, custom ? { modules, files: format === 'zip' ? files : undefined, title } : { title })
      const response = await fetch(`/api/exportacion/${format}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      if (!response.ok) {
        const detail = await response.json().catch(() => null)
        throw new Error(typeof detail?.detail === 'string' ? detail.detail : Array.isArray(detail?.detail) ? detail.detail.map((d: { msg: string }) => d.msg).join('. ') : `Código ${response.status}`)
      }
      const scenario = response.headers.get('X-Escenario') ?? 'escenario'
      saveLocal(await response.blob(), `hydrolab-${scenario.toLowerCase()}.${format}`)
      setMessage(`Escenario ${scenario} exportado en ${((performance.now() - started) / 1000).toFixed(1)} s.`)
    } catch (error) { setMessage(`No se pudo exportar: ${(error as Error).message}`) }
    finally { setBusy('') }
  }

  const toggle = (list: string[], key: string) => list.includes(key) ? list.filter((item) => item !== key) : [...list, key]
  return <section className="card">
    <CardHeader title="Exportación integral" subtitle="Un único escenario para Excel, memoria PDF, JSON y ZIP: todos los archivos llevan el mismo identificador" icon={<FileArchive size={19} />} />
    <div className="panel-body module-stack">
      <div className="segmented" role="group" aria-label="Modo de exportación">
        <button type="button" className={!custom ? 'selected' : ''} aria-pressed={!custom} onClick={() => setCustom(false)}>Completa</button>
        <button type="button" className={custom ? 'selected' : ''} aria-pressed={custom} onClick={() => setCustom(true)}>Personalizada</button>
      </div>
      {custom && <>
        <label className="select-field">Título del informe<input value={title} maxLength={250} onChange={(change) => setTitle(change.target.value)} /></label>
        <fieldset className="export-checks"><legend>Módulos</legend>
          {MODULES.map(([key, label]) => <label key={key}><input type="checkbox" checked={modules.includes(key)} onChange={() => setModules(toggle(modules, key))} />{label}</label>)}
        </fieldset>
        <fieldset className="export-checks"><legend>Archivos del ZIP</legend>
          {FILES.map(([key, label]) => <label key={key}><input type="checkbox" checked={files.includes(key)} onChange={() => setFiles(toggle(files, key))} />{label}</label>)}
        </fieldset>
      </>}
      <div className="report-options">
        {([['zip', 'Paquete ZIP', 'Excel, PDF, JSON, CSV, GeoJSON, GPKG y GeoTIFF con metadata.json (SHA-256)'],
          ['xlsx', 'Excel completo', '16 hojas con tablas, ecuaciones y gráficos editables'],
          ['pdf', 'Memoria de cálculo PDF', 'Secciones 1–27, ecuaciones con sustitución, gráficos y anexos'],
          ['json', 'Instantánea JSON', 'Entradas, resultados y metadatos del escenario']] as const).map(([format, name, description]) =>
          <div className="report-option" key={format}><FileArchive size={21} /><div><strong>{name}</strong><span>{description}</span></div>
            <button type="button" className="button button-small" disabled={!!busy || (custom && !modules.length)} onClick={() => void run(format)} aria-label={`Descargar ${name}`}>
              {busy === format ? '…' : <ArrowDownToLine size={16} />}</button></div>)}
      </div>
      <p className="muted-note">{context.simulation ? `Incluye la simulación 3D del visor (P = ${context.simulation.precipitation_mm} mm, D = ${context.simulation.duration_min} min${context.simulation.capture ? ', con captura' : ''}).`
        : 'La simulación 3D se calculará en el servidor con P, D y humedad del escenario (sin captura del visor).'}
        {context.catchment?.dem.source === 'archivo' ? ' La cuenca de un DEM cargado no se reenvía: el módulo de cuenca saldrá como no ejecutado.' : ''}</p>
      {message && <p className="muted-note" role="status">{message}</p>}
    </div>
  </section>
}
