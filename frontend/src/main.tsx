import { lazy, StrictMode, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowDownToLine, BarChart3, BookOpen, BrainCircuit, Building2, ChevronDown, CloudRain, Droplets, FlaskConical,
  LayoutDashboard, Map as MapIcon, Menu, Moon, MountainSnow, SlidersHorizontal, Sun, X,
} from 'lucide-react'
import MapPanel from './MapPanel'
import { OutletPanel, ScenarioMapPanel, type Catchment, type Coordinate, type ScenarioMap } from './SpatialAnalysis'
import { api } from './api'
import {
  Comparison, Learning, Methodology, normalizeBasin, Notice, Precipitation, Reports, scenarioInput, scenarioRows, scenarios, Terrain,
} from './panels'
import type { ScenarioResult } from './panels'
import type { Basin, DesignStormSettings, FloodResult, Geography, Method, RainData, RainResult, Relief, Runoff, RunoffInput, TerrainResult, TerrainSource } from './types'
import { useVersion, VersionBadge } from './version'
import ClimateContext from './ClimateContext'
import { Simulation } from './InputPanel'
import ContextPage from './ContextPage'
import { HydroResponse, KpiStrip } from './HydroResults'
import { BasinPanel } from './BasinPanel'
import '@fontsource-variable/fraunces/index.css'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import '@fontsource/ibm-plex-mono/latin-500.css'
import './styles.css'

const CityView = lazy(() => import('./CityView'))
import type { SimulationExport } from './CityView'
import { ExportModule } from './ExportModule'

const defaultInput: RunoffInput = {
  intensity_mm_h: 45, duration_minutes: 60, precipitation_mm: 45, area_km2: 0.6,
  runoff_coefficient: 0.45, curve_number: 75, moisture: 'normal', concentration_minutes: 30, impervious_pct: 20, vegetation_pct: 30,
  initial_abstraction_ratio: 0.2,
}

// Coeficientes IDF de ejemplo (no corresponden a una estación): el usuario debe reemplazarlos.
const defaultDesign: DesignStormSettings = {
  mode: 'uniforme', peak_position: 0.5, return_period_years: 10,
  idf: { k: 1200, m: 0.18, c: 12, n: 0.78, return_period_years: 10 },
}

export function idfIntensity(design: DesignStormSettings, minutes: number) {
  const { k, m, c, n, return_period_years: t } = design.idf
  return k * t ** m / (minutes + c) ** n
}

const nav = [
  { id: 'contexto', name: 'Contexto de Pamplona', icon: MountainSnow },
  { id: 'panel', name: 'Panel de simulación', icon: LayoutDashboard },
  { id: 'ciudad', name: 'Ciudad 3D', icon: Building2 },
  { id: 'territorio', name: 'Territorio', icon: MapIcon },
  { id: 'precipitacion', name: 'Precipitación', icon: CloudRain },
  { id: 'escorrentia', name: 'Escorrentía', icon: Droplets },
  { id: 'escenarios', name: 'Escenarios', icon: BarChart3 },
  { id: 'modelos', name: 'Modelos de IA', icon: BrainCircuit },
  { id: 'resultados', name: 'Resultados y exportación', icon: ArrowDownToLine },
  { id: 'metodologia', name: 'Metodología', icon: BookOpen },
] as const
type Page = typeof nav[number]['id']

const descriptions: Record<Page, string> = {
  contexto: 'Por qué se modela Pamplona: hidrología, geología y particularidades de una ciudad en la cabecera de una cuenca andina.',
  panel: 'Explora la precipitación y la respuesta hidrológica del territorio.',
  ciudad: 'Modelo tridimensional de la cabecera con terreno, edificaciones, cauces y vegetación.',
  territorio: 'Consulta las capas geográficas y analiza las rutas de flujo del terreno.',
  precipitacion: 'Estima la lluvia media con Thiessen, isoyetas y promedio aritmético.',
  escorrentia: 'Calcula la lámina, el volumen y el caudal pico de un evento.',
  escenarios: 'Compara la respuesta ante cambios de intensidad y de cobertura.',
  modelos: 'Compara modelos entrenados con escenarios sintéticos reproducibles.',
  resultados: 'Descarga las tablas, informes y capas del análisis.',
  metodologia: 'Consulta las ecuaciones, referencias y supuestos de los cálculos.',
}

function pageFromHash(): Page {
  const id = location.hash.slice(1)
  return nav.find((item) => item.id === id)?.id ?? 'contexto'
}

function asCollection(geometry: Basin | null): Geography | undefined {
  if (!geometry) return undefined
  if (geometry.type === 'FeatureCollection') return geometry as Geography
  if (geometry.type === 'Feature') return { type: 'FeatureCollection', features: [{ ...geometry, properties: geometry.properties ?? {} }] }
  return { type: 'FeatureCollection', features: [{ type: 'Feature', properties: {}, geometry }] }
}

function App() {
  const [page, setPage] = useState<Page>(pageFromHash)
  const [dark, setDark] = useState(() => localStorage.getItem('hydropamplona-tema-v2') !== 'claro')
  const [drawer, setDrawer] = useState(false)
  const [method, setMethod] = useState<Method>('rational')
  const [input, setInput] = useState(defaultInput)
  const [scenario, setScenario] = useState('reference')
  const [hasMeasuredRain, setHasMeasuredRain] = useState(false)
  const [result, setResult] = useState<Runoff | null>(null)
  const [runoffError, setRunoffError] = useState('')
  const [runoffBusy, setRunoffBusy] = useState(false)
  const [design, setDesign] = useState<DesignStormSettings>(defaultDesign)
  const [flood, setFlood] = useState<FloodResult | null>(null)
  const [scenarioResults, setScenarioResults] = useState<ScenarioResult[]>([])
  const [boundary, setBoundary] = useState<Geography | null>(null)
  const [urban, setUrban] = useState<Geography | null>(null)
  const [hydrography, setHydrography] = useState<Geography | null>(null)
  const [subzones, setSubzones] = useState<Geography | null>(null)
  const [catalog, setCatalog] = useState<Geography | null>(null)
  const [officialContours, setOfficialContours] = useState<Geography | null>(null)
  const [relief, setRelief] = useState<Relief | null>(null)
  const [basin, setBasin] = useState<Basin | null>(null)
  const [rainData, setRainData] = useState<RainData | null>(null)
  const [synthetic, setSynthetic] = useState(false)
  const [rainSource, setRainSource] = useState('')
  const [rain, setRain] = useState<RainResult | null>(null)
  const [rainError, setRainError] = useState('')
  const [rainBusy, setRainBusy] = useState(false)
  const [band, setBand] = useState(10)
  const [cell, setCell] = useState(400)
  const [power, setPower] = useState(2)
  const [overlay, setOverlay] = useState<'thiessen' | 'isohyets' | undefined>()
  const [terrain, setTerrain] = useState<TerrainResult | null>(null)
  const [terrainFile, setTerrainFile] = useState<File | null>(null)
  const [terrainSource, setTerrainSource] = useState<TerrainSource>('municipio')
  const terrainRequested = useRef(false)
  const [terrainBusy, setTerrainBusy] = useState(false)
  const [terrainError, setTerrainError] = useState('')
  const [contours, setContours] = useState(false)
  const [catchment, setCatchment] = useState<Catchment | null>(null)
  const [catchmentBusy, setCatchmentBusy] = useState(false)
  const [catchmentError, setCatchmentError] = useState('')
  const [outletCandidate, setOutletCandidate] = useState<Coordinate | null>(null)
  const [pickingOutlet, setPickingOutlet] = useState(false)
  const [streamThreshold, setStreamThreshold] = useState<number | null>(null)
  // Estado de la simulación 3D (evento, escala, vista y captura) para la exportación integral.
  const [citySimulation, setCitySimulation] = useState<SimulationExport | null>(null)
  const defaultBasinRequested = useRef(false)
  const defaultRainRequested = useRef(false)
  const [runoffMap, setRunoffMap] = useState<ScenarioMap | null>(null)
  const version = useVersion()

  const pickOutlet = useCallback((coordinate: Coordinate) => {
    setOutletCandidate(coordinate)
    setPickingOutlet(false)
  }, [])

  function go(next: Page) {
    if (page !== next) {
      location.hash = next
      setPage(next)
      window.scrollTo({ top: 0 })
    }
    setDrawer(false)
  }

  useEffect(() => {
    const change = () => setPage(pageFromHash())
    window.addEventListener('hashchange', change)
    return () => window.removeEventListener('hashchange', change)
  }, [])

  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('hydropamplona-tema-v2', dark ? 'oscuro' : 'claro')
  }, [dark])

  useEffect(() => {
    const controller = new AbortController()
    const asset = <T,>(name: string, set: (value: T) => void) =>
      api<T>(`/data/${name}`, undefined, controller.signal).then(set).catch(() => {})
    void asset('pamplona.geojson', setBoundary)
    void asset('pamplona-urbano.geojson', setUrban)
    void asset('pamplona-estaciones.geojson', setCatalog)
    void asset('pamplona-curvas.geojson', setOfficialContours)
    void asset('pamplona-subzonas.geojson', setSubzones)
    void asset('pamplona-hidrografia.geojson', setHydrography)
    void asset('pamplona-metadatos.json', setRelief)
    return () => controller.abort()
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      setRunoffError('')
      setRunoffBusy(true)
      api<Runoff>('/api/runoff', input, controller.signal).then(setResult).catch((error) => {
        if (!controller.signal.aborted) {
          setRunoffError(error.message)
          setResult(null)
        }
      }).finally(() => { if (!controller.signal.aborted) setRunoffBusy(false) })
    }, 160)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [input])

  // Con IDF, la lámina de la tormenta sale de i(D)·D y el racional usa la intensidad para t = Tc.
  useEffect(() => {
    if (design.mode !== 'idf') return
    const depth = Number((idfIntensity(design, input.duration_minutes) * input.duration_minutes / 60).toFixed(2))
    const intensity = Number(idfIntensity(design, input.concentration_minutes).toFixed(2))
    if (depth !== input.precipitation_mm || intensity !== input.intensity_mm_h) {
      setInput((current) => ({ ...current, precipitation_mm: depth, intensity_mm_h: intensity }))
    }
  }, [design, input.duration_minutes, input.concentration_minutes, input.precipitation_mm, input.intensity_mm_h])

  useEffect(() => {
    if (input.concentration_minutes < 1 || input.duration_minutes < 1) { setFlood(null); return }
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      api<FloodResult>('/api/hidrograma', {
        ...input, peak_position: design.peak_position, return_period_years: design.return_period_years,
        idf: design.mode === 'idf' ? design.idf : null, storm_shape: design.mode === 'triangular' ? 'triangular' : 'uniforme',
      }, controller.signal).then(setFlood).catch(() => { if (!controller.signal.aborted) setFlood(null) })
    }, 220)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [input, design])

  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      const computed = await Promise.allSettled(scenarios.map(async (preset) => {
        const modelInput = scenarioInput(input, preset)
        const result = await api<Runoff>('/api/runoff', modelInput, controller.signal)
        return { scenario: preset, input: modelInput, result }
      }))
      if (!controller.signal.aborted) setScenarioResults(computed.flatMap((response) => response.status === 'fulfilled' ? [response.value] : []))
    }, 360)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [input])

  async function calculateRain(data = rainData, targetBasin = basin) {
    if (!data?.stations.length) return
    setRainBusy(true)
    setRainError('')
    setRain(null)
    try {
      const output = await api<RainResult>('/api/precipitation', {
        basin: targetBasin ?? undefined, stations: data.stations, cell_size_m: cell, band_width_mm: band, power,
      })
      setRain(output)
      setOverlay('thiessen')
    } catch (error) {
      setRainError((error as Error).message)
      setRain(null)
    } finally { setRainBusy(false) }
  }

  async function loadRain(file?: File) {
    setRainBusy(true)
    setRainError('')
    const body = file ? new FormData() : undefined
    if (body && file) body.set('file', file)
    try {
      const next = await api<RainData>(file ? '/api/stations' : '/api/demo', body)
      setRainData(next)
      setSynthetic(!file)
      setRainSource(file ? `Datos importados: ${file.name}.` : 'Lluvias sintéticas asignadas a ubicaciones del catálogo IDEAM. Estos valores ilustrativos no representan observaciones de las estaciones.')
      await calculateRain(next)
    } catch (error) { setRainError((error as Error).message) }
    finally { setRainBusy(false) }
  }

  async function loadIdeamEvent(fecha?: string) {
    setRainBusy(true)
    setRainError('')
    try {
      const next = await api<RainData>(`/api/ideam/evento${fecha ? `?fecha=${encodeURIComponent(fecha)}` : ''}`)
      setRainData(next)
      setSynthetic(false)
      setRainSource(String(next.provenance ?? ''))
      await calculateRain(next)
    } catch {
      setRainBusy(false)
      await loadRain()
    } finally { setRainBusy(false) }
  }

  async function selectRainInterval(timestamp: string) {
    if (!rainData?.records || rainData.timestamp === timestamp) return
    const stations = rainData.records
      .filter((record) => record.timestamp === timestamp)
      .map(({ id, longitude, latitude, precipitation_mm }) => ({ id, longitude, latitude, precipitation_mm }))
    if (!stations.length) return
    const next = { ...rainData, timestamp, stations }
    setRainData(next)
    setRain(null)
    await calculateRain(next)
  }

  async function loadBasin(file: File) {
    try {
      const next = normalizeBasin(JSON.parse(await file.text()))
      setBasin(next)
      setCatchment(null)
      setOutletCandidate(null)
      setRain(null)
      setRainError('')
      if (rainData) await calculateRain(rainData, next)
    } catch (error) { setRainError((error as Error).message) }
  }

  async function loadTerrain(file?: File, source: TerrainSource = terrainSource) {
    setTerrainBusy(true)
    setTerrainError('')
    const body = file ? new FormData() : undefined
    if (body && file) body.set('file', file)
    try {
      setTerrain(await api<TerrainResult>(file ? '/api/terrain' : `/api/terrain?fuente=${source}`, body))
      setTerrainFile(file ?? null)
      setTerrainSource(source)
    } catch (error) { setTerrainError((error as Error).message) }
    finally { setTerrainBusy(false) }
  }

  // El 3D pide el terreno del municipio una sola vez si aún no se ha procesado ninguno.
  const requestTerrain = useCallback(() => {
    if (!terrainRequested.current) {
      terrainRequested.current = true
      void loadTerrain()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  async function runCatchment(path: string, body?: FormData) {
    setPickingOutlet(false)
    setCatchmentBusy(true)
    setCatchmentError('')
    try {
      const output = await api<Catchment>(path, body)
      setCatchment(output)
      setOutletCandidate(null)
      setBasin(output.basin)
      setRain(null)
      if (rainData) await calculateRain(rainData, output.basin)
    } catch (error) {
      setCatchmentError((error as Error).message)
    } finally {
      setCatchmentBusy(false)
    }
  }

  function delineateOutlet(coordinate: Coordinate, umbral = streamThreshold) {
    const parameters = new URLSearchParams({
      longitude: String(coordinate.longitude), latitude: String(coordinate.latitude), fuente: terrainSource,
    })
    if (umbral) parameters.set('umbral_km2', String(umbral))
    const body = new FormData()
    if (terrainFile) body.set('file', terrainFile)
    return runCatchment(`/api/terrain/catchment?${parameters}`, body)
  }

  function loadPamplonita(umbral = streamThreshold) {
    return runCatchment(`/api/cuenca/pamplonita${umbral ? `?umbral_km2=${umbral}` : ''}`)
  }

  // La cuenca del río Pamplonita se delimita al abrir Territorio si no hay otra cuenca activa.
  useEffect(() => {
    if (page === 'territorio' && !catchment && !basin && !defaultBasinRequested.current) {
      defaultBasinRequested.current = true
      void loadPamplonita()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, catchment, basin])

  // Al abrir Precipitación sin datos se carga el ejemplo didáctico (marcado como sintético) para que los
  // polígonos de Thiessen y las isoyetas se vean de inmediato; el usuario puede importar sus registros.
  useEffect(() => {
    if (page === 'precipitacion' && !rainData && !rainBusy && !defaultRainRequested.current) {
      defaultRainRequested.current = true
      void loadIdeamEvent()
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, rainData, rainBusy])

  function changeThreshold(value: number | null) {
    setStreamThreshold(value)
    if (!catchment) return
    if (catchment.nombre) void loadPamplonita(value)
    else void delineateOutlet(catchment.outlet, value)
  }

  function reset() {
    setInput(defaultInput)
    setHasMeasuredRain(false)
    setScenario('reference')
  }

  const current = nav.find((item) => item.id === page)!
  const value = result?.[method]
  const settings = <Simulation input={input} onInput={(next) => {
    if (next.precipitation_mm !== input.precipitation_mm) setHasMeasuredRain(false)
    setInput(next)
  }} method={method} setMethod={setMethod} onReset={() => { reset(); setDesign(defaultDesign) }} result={result} design={design} setDesign={setDesign} />
  const map = <MapPanel
    boundary={boundary} urban={urban} basin={basin} thiessen={rain?.thiessen} isohyets={rain?.isohyets}
    flow={terrain?.flow_paths} stations={rainData?.stations ?? []} relief={relief} synthetic={synthetic} dark={dark}
    overlay={overlay} dense={page === 'panel'} catalog={catalog} hydrography={hydrography} subzones={subzones} contours={(terrain?.contours as Geography | undefined) ?? officialContours} showContours={contours} terrainScene={terrain?.scene} terrainDem={terrain?.dem} onNeedTerrain={requestTerrain}
    onOutletPick={page === 'territorio' && pickingOutlet ? pickOutlet : undefined}
    outlet={(page === 'territorio' ? outletCandidate : null) ?? catchment?.outlet}
    streams={page === 'territorio' ? catchment?.morfometria?.red : undefined}
    mainChannel={page === 'territorio' ? catchment?.morfometria?.cauce_principal.geometria ?? undefined : undefined}
    basinLabel={catchment?.nombre ? `Cuenca del río Pamplonita · D8` : catchment ? `Cuenca delimitada · D8 · ${catchment.dem.source === 'archivo' ? 'DEM cargado' : catchment.dem.source === 'cabecera' ? 'DTM cabecera 4 m' : 'DSM municipio 30 m'}` : undefined}
    runoffDifference={page === 'escenarios' ? runoffMap?.map : undefined} runoffMethod={method}
    rainEvent={input}
  />
  const kpiGrid = <KpiStrip input={input} result={result} method={method} busy={runoffBusy} />
  const response = <HydroResponse input={input} result={result} method={method} flood={flood} />
  const selectedGeography: Geography | undefined = overlay === 'isohyets' && rain ? rain.isohyets : rain?.thiessen ?? asCollection(basin) ?? boundary ?? undefined

  const groups = [nav.slice(0, 7), nav.slice(7)]
  return <div className={`shell${page === 'ciudad' ? ' shell-city' : ''}`}>
    <header className="masthead">
      <div className="masthead-row">
        <a href="#contexto" className="wordmark" onClick={() => go('contexto')} aria-label="HydroPamplona, inicio">
          <svg viewBox="0 0 40 40" aria-hidden="true" className="wordmark-glyph">
            <path d="M4 30c6-2 9-9 16-9s10 7 16 9" /><path d="M8 24c4-2 7-8 12-8s8 6 12 8" /><path d="M12 18c3-2 5-6 8-6s5 4 8 6" />
            <path className="wordmark-river" d="M4 35c7-2 11 1 16-1s9-3 16-1" />
          </svg>
          <span><b>HydroPamplona</b><small>Laboratorio de hidrología urbana · Río Pamplonita</small></span>
        </a>
        <div className="masthead-meta">
          <span className="coords" title="Salida de referencia de la cuenca urbana usada por la plataforma">7,373° N · 72,648° O · Pamplonita</span>
          <VersionBadge version={version} />
          <button className="icon-button theme-toggle" type="button" title={dark ? 'Modo claro' : 'Modo oscuro'} aria-label={dark ? 'Activar modo claro' : 'Activar modo oscuro'} onClick={() => setDark(!dark)}>{dark ? <Sun size={17} /> : <Moon size={16} />}</button>
          <button className="icon-button mobile-menu" type="button" aria-label={drawer ? 'Cerrar menú' : 'Abrir menú'} aria-expanded={drawer} onClick={() => setDrawer(!drawer)}>{drawer ? <X size={19} /> : <Menu size={19} />}</button>
        </div>
      </div>
      <nav className={`tabs${drawer ? ' tabs-open' : ''}`} aria-label="Módulos de la plataforma">
        {groups.map((group, g) => <div className={`tab-group${g ? ' tab-group-secondary' : ''}`} key={g}>
          {group.map((item) => {
            const index = nav.findIndex((entry) => entry.id === item.id) + 1
            return <a href={`#${item.id}`} onClick={() => { go(item.id); setDrawer(false) }} key={item.id}
              className={page === item.id ? 'tab-active' : ''} aria-current={page === item.id ? 'page' : undefined}>
              <span className="tab-n">{String(index).padStart(2, '0')}</span>{item.name}
            </a>
          })}
        </div>)}
      </nav>
    </header>
    <div className="workspace">
      {page === 'ciudad' && <main className="city-main" id="contenido">
        <Suspense fallback={<div className="city-loading" role="status"><span className="city-spinner" /><b>Cargando el visor 3D</b></div>}>
          <CityView version={version} basin={basin}
            event={{ precipitation_mm: input.precipitation_mm, duration_minutes: input.duration_minutes, moisture: input.moisture,
              concentration_minutes: input.concentration_minutes, runoff_coefficient: input.runoff_coefficient, curve_number: input.curve_number }}
            onEventChange={(change) => setInput((current) => ({ ...current, ...change }))}
            onSimulation={(state) => setCitySimulation((previous) => state && !state.capture && previous?.capture
              && previous.precipitation_mm === state.precipitation_mm && previous.duration_min === state.duration_min
              ? { ...state, capture: previous.capture } : state)}
            onCatchment={(output) => {
            setCatchment(output)
            setOutletCandidate(null)
            setBasin(output.basin)
            setRain(null)
          }} onUseCatchment={() => {
            if (!catchment) return
            setInput((current) => ({ ...current, area_km2: catchment.area_km2 }))
            go('escorrentia')
          }} />
        </Suspense>
      </main>}
      {page !== 'ciudad' && <main className="main-content" id="contenido">
        <div className="page-heading">
          <div><span className="page-kicker">§ {String(nav.findIndex((item) => item.id === page) + 1).padStart(2, '0')} · {page === 'contexto' || page === 'metodologia' || page === 'modelos' || page === 'resultados' ? 'Documento' : 'Módulo de cálculo'}</span><h1>{current.name}</h1><p>{descriptions[page]}</p></div>
          {(page === 'panel' || page === 'escorrentia' || page === 'escenarios') && <div className="scenario-picker">
            <FlaskConical size={16} /><select aria-label="Escenario de simulación" value={scenario} onChange={(event) => {
              const next = scenarios.find((item) => item.id === event.target.value)
              if (!next) return
              setScenario(next.id)
              setInput(scenarioInput(defaultInput, next))
              setHasMeasuredRain(false)
            }}>{scenarios.map((option) => <option key={option.id} value={option.id}>{option.id === 'reference' ? 'Escenario de referencia' : option.name}</option>)}</select><ChevronDown size={14} />
          </div>}
        </div>
        {['panel', 'escorrentia', 'escenarios'].includes(page) && <>
          <div className="provenance"><span /><div>{hasMeasuredRain ? (rainData?.fecha ? `Lluvia observada IDEAM del ${rainData.fecha} · demás parámetros de escenario` : 'Lluvia estimada con datos importados · demás parámetros de escenario') : 'Escenario ilustrativo · parámetros editables'}</div></div>
          {runoffError && <Notice warning>{runoffError}</Notice>}
          {page === 'escenarios' && value?.warnings?.map((warning) => <Notice key={warning} warning>{warning}</Notice>)}
        </>}
        {page === 'panel' && <>
          {kpiGrid}
          <div className="dashboard-grid"><div className="module-stack">{response}{map}<Comparison rows={scenarioResults} method={method} onOpen={() => go('escenarios')} /></div>{settings}</div>
        </>}
        {page === 'territorio' && <div className="module-stack">
          <OutletPanel candidate={outletCandidate} picking={pickingOutlet} togglePicking={() => setPickingOutlet(!pickingOutlet)}
            result={catchment} error={catchmentError} busy={catchmentBusy || terrainBusy} onRun={(coordinate) => void delineateOutlet(coordinate)}
            onApply={() => {
              if (!catchment) return
              setInput((current) => ({ ...current, area_km2: catchment.area_km2 }))
              go('escorrentia')
            }} />
          {map}
          <BasinPanel catchment={catchment} busy={catchmentBusy} error={catchmentError} threshold={streamThreshold} setThreshold={changeThreshold}
            title={catchment?.nombre ? 'Cuenca del río Pamplonita' : 'Cuenca delimitada'}
            onApply={() => {
              if (!catchment) return
              const tc = catchment.morfometria?.tiempo_concentracion?.methods.find((method) => method.id === 'temez')?.tc_min
              setInput((current) => ({ ...current, area_km2: Number(catchment.area_km2.toFixed(4)), ...(tc ? { concentration_minutes: Math.round(tc) } : {}) }))
              go('escorrentia')
            }} />
          {!catchment?.nombre && catchment && <div className="action-row"><button type="button" className="button" disabled={catchmentBusy} onClick={() => void loadPamplonita()}>Volver a la cuenca del río Pamplonita</button></div>}
          <Terrain terrain={terrain} file={terrainFile} busy={terrainBusy || catchmentBusy} error={terrainError} onFile={(file) => void loadTerrain(file)} onLoad={(source) => void loadTerrain(undefined, source)} source={terrainSource} contours={contours} setContours={setContours} />
        </div>}
        {page === 'precipitacion' && <div className="module-stack">
          <Precipitation rain={rain} data={rainData} source={rainSource} busy={rainBusy} error={rainError}
            band={band} setBand={setBand} cell={cell} setCell={setCell} power={power} setPower={setPower}
            onFile={(file) => void loadRain(file)} onDemo={() => void loadRain()} onIdeam={(fecha) => void loadIdeamEvent(fecha)} onBasin={(file) => void loadBasin(file)}
            onCalculate={() => void calculateRain()} onInterval={(timestamp) => void selectRainInterval(timestamp)} setOverlay={(layer) => {
              setOverlay(layer)
              document.getElementById('mapa-precipitacion')?.scrollIntoView({ block: 'center' })
            }} onApply={(amount) => {
              setInput({ ...input, precipitation_mm: Number(amount.toFixed(2)), area_km2: (basin && rain?.area_km2) || input.area_km2 })
              setHasMeasuredRain(!synthetic)
              go('escorrentia')
            }} />
          <div id="mapa-precipitacion">{map}</div>
          <ClimateContext />
        </div>}
        {page === 'escorrentia' && <>{kpiGrid}<div className="dashboard-grid runoff-grid"><div className="module-stack">{response}<Methodology result={result} /></div>{settings}</div></>}
        {page === 'escenarios' && <div className="module-stack"><div className="action-row">
          <SlidersHorizontal size={18} /><select aria-label="Método comparado" value={method} onChange={(event) => setMethod(event.target.value as Method)}><option value="rational">Método racional</option><option value="scs_cn">Método SCS-CN</option></select>
        </div><Comparison rows={scenarioResults} method={method} detailed onOpen={() => {}} />
          <ScenarioMapPanel basin={basin} baseline={input} method={method} rainfallZones={rain?.thiessen} synthetic={synthetic} onResult={setRunoffMap} />
          {map}
        </div>}
        {page === 'contexto' && <ContextPage onStart={go} />}
        {page === 'modelos' && <Learning />}
        {page === 'resultados' && <ExportModule context={{
          input, method, design, rainData, synthetic, rainSource, basin, cell, band, power, scenarios: scenarioResults,
          catchment, streamThreshold, simulation: citySimulation, geography: selectedGeography, rows: scenarioRows(scenarioResults, method),
        }} />}
        {page === 'resultados' && <Reports rows={scenarioResults} geography={selectedGeography} method={method} runoff={result} rain={rain} input={input} design={design} />}
        {page === 'metodologia' && <Methodology result={result} />}
        <footer className="workspace-foot">HydroPamplona AI <span>·</span> Análisis hidrológico de evento <span>·</span> Datos: IDEAM, IGAC, Copernicus, ESA, NASA POWER <span>·</span> Desarrollado con asistencia de IA: OpenAI Codex, Google Antigravity y Claude (Anthropic)</footer>
      </main>}
    </div>
  </div>
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
