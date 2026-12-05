import { lazy, StrictMode, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowDownToLine, BarChart3, BookOpen, BrainCircuit, Building2, ChevronDown, ChevronRight, CloudRain, Droplets, FlaskConical, Gauge,
  LayoutDashboard, Map as MapIcon, MapPin, Menu, Moon, SlidersHorizontal, Sun, Waves, X,
} from 'lucide-react'
import MapPanel from './MapPanel'
import { OutletPanel, ScenarioMapPanel, type Catchment, type Coordinate, type ScenarioMap } from './SpatialAnalysis'
import { api, format } from './api'
import {
  Comparison, Learning, Methodology, normalizeBasin, Notice, Precipitation, Reports, scenarioInput, scenarios, Simulation, Terrain,
} from './panels'
import type { ScenarioResult } from './panels'
import type { Basin, Geography, Method, RainData, RainResult, Relief, Runoff, RunoffInput, TerrainResult, TerrainSource } from './types'
import { useVersion, VersionBadge } from './version'
import ClimateContext from './ClimateContext'
import './styles.css'

const CityView = lazy(() => import('./CityView'))

const defaultInput: RunoffInput = {
  intensity_mm_h: 45, duration_minutes: 60, precipitation_mm: 45, area_km2: 0.6,
  runoff_coefficient: 0.45, curve_number: 75, moisture: 'normal', concentration_minutes: 30, impervious_pct: 20, vegetation_pct: 30,
  initial_abstraction_ratio: 0.2,
}

const nav = [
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
  return nav.find((item) => item.id === id)?.id ?? 'panel'
}

function asCollection(geometry: Basin | null): Geography | undefined {
  if (!geometry) return undefined
  if (geometry.type === 'FeatureCollection') return geometry as Geography
  if (geometry.type === 'Feature') return { type: 'FeatureCollection', features: [{ ...geometry, properties: geometry.properties ?? {} }] }
  return { type: 'FeatureCollection', features: [{ type: 'Feature', properties: {}, geometry }] }
}

function App() {
  const [page, setPage] = useState<Page>(pageFromHash)
  const [dark, setDark] = useState(() => localStorage.getItem('hydropamplona-tema') === 'oscuro')
  const [drawer, setDrawer] = useState(false)
  const [method, setMethod] = useState<Method>('rational')
  const [input, setInput] = useState(defaultInput)
  const [scenario, setScenario] = useState('reference')
  const [hasMeasuredRain, setHasMeasuredRain] = useState(false)
  const [result, setResult] = useState<Runoff | null>(null)
  const [runoffError, setRunoffError] = useState('')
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
    localStorage.setItem('hydropamplona-tema', dark ? 'oscuro' : 'claro')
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
      api<Runoff>('/api/runoff', input, controller.signal).then(setResult).catch((error) => {
        if (!controller.signal.aborted) {
          setRunoffError(error.message)
          setResult(null)
        }
      })
    }, 160)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [input])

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

  async function delineateOutlet(coordinate: Coordinate) {
    setPickingOutlet(false)
    setCatchmentBusy(true)
    setCatchmentError('')
    const parameters = new URLSearchParams({
      longitude: String(coordinate.longitude), latitude: String(coordinate.latitude), fuente: terrainSource,
    })
    const body = new FormData()
    if (terrainFile) body.set('file', terrainFile)
    try {
      const output = await api<Catchment>(`/api/terrain/catchment?${parameters}`, body)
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
  }} method={method} setMethod={setMethod} onReset={reset} composition={result?.composition} />
  const map = <MapPanel
    boundary={boundary} urban={urban} basin={basin} thiessen={rain?.thiessen} isohyets={rain?.isohyets}
    flow={terrain?.flow_paths} stations={rainData?.stations ?? []} relief={relief} synthetic={synthetic} dark={dark}
    overlay={overlay} dense={page === 'panel'} catalog={catalog} hydrography={hydrography} subzones={subzones} contours={(terrain?.contours as Geography | undefined) ?? officialContours} showContours={contours} terrainScene={terrain?.scene} terrainDem={terrain?.dem} onNeedTerrain={requestTerrain}
    onOutletPick={page === 'territorio' && pickingOutlet ? pickOutlet : undefined}
    outlet={(page === 'territorio' ? outletCandidate : null) ?? catchment?.outlet}
    basinLabel={catchment ? `Cuenca delimitada · D8 · ${catchment.dem.source === 'archivo' ? 'DEM cargado' : catchment.dem.source === 'cabecera' ? 'DTM cabecera 4 m' : 'DSM municipio 30 m'}` : undefined}
    runoffDifference={page === 'escenarios' ? runoffMap?.map : undefined} runoffMethod={method}
    rainEvent={input}
  />
  const kpis = [
    { icon: CloudRain, label: 'Precipitación', value: format(input.precipitation_mm), unit: 'mm', tag: `${format(input.intensity_mm_h)} mm/h · ${format(input.duration_minutes)} min`, color: 'sky' },
    { icon: Droplets, label: 'Escorrentía', value: format(value?.runoff_mm, 2), unit: 'mm', tag: 'Lámina directa', color: 'teal' },
    { icon: Gauge, label: 'Caudal pico', value: format(value?.peak_m3_s, 2), unit: 'm³/s', tag: 'Estimación de evento', color: 'blue' },
    { icon: Waves, label: 'Volumen de escorrentía', value: format(value?.volume_m3, 0), unit: 'm³', tag: `Área del escenario · ${format(input.area_km2, 3)} km²`, color: 'indigo' },
  ]
  const kpiGrid = <div className="kpi-grid">{kpis.map((item) => <article className="card kpi" key={item.label}>
    <div className="kpi-top"><span className={`kpi-icon kpi-${item.color}`}><item.icon size={19} strokeWidth={1.9} /></span><h2>{item.label}</h2></div>
    <div className="kpi-value">{item.value}<span>{item.unit}</span></div>
    <p>{item.tag}</p>
  </article>)}</div>
  const selectedGeography: Geography | undefined = overlay === 'isohyets' && rain ? rain.isohyets : rain?.thiessen ?? asCollection(basin) ?? boundary ?? undefined

  return <div className="shell">
    {drawer && <button type="button" className="drawer-scrim" onClick={() => setDrawer(false)} aria-label="Cerrar navegación" />}
    <aside className={`sidebar ${drawer ? 'sidebar-open' : ''}`}>
      <a href="#panel" className="brand" onClick={() => go('panel')} aria-label="HydroPamplona AI, panel de simulación">
        <span className="brand-mark"><Waves size={26} strokeWidth={2.25} /></span>
        <span><b>HydroPamplona <em>AI</em></b><small>Laboratorio de hidrología</small></span>
      </a>
      <button className="mobile-close icon-button" type="button" onClick={() => setDrawer(false)} aria-label="Cerrar menú"><X size={19} /></button>
      <nav aria-label="Módulos de la plataforma">
        <div className="nav-label">ANÁLISIS</div>
        {nav.slice(0, 6).map((item) => <a href={`#${item.id}`} onClick={() => go(item.id)} key={item.id} className={page === item.id ? 'nav-active' : ''} aria-current={page === item.id ? 'page' : undefined}><item.icon size={19} />{item.name}</a>)}
        <div className="nav-label nav-label-secondary">RECURSOS</div>
        {nav.slice(6).map((item) => <a href={`#${item.id}`} onClick={() => go(item.id)} key={item.id} className={page === item.id ? 'nav-active' : ''} aria-current={page === item.id ? 'page' : undefined}><item.icon size={19} />{item.name}</a>)}
      </nav>
      <div className="sidebar-foot"><span className="sidebar-pin"><MapPin size={16} /></span><div><b>Pamplona, Colombia</b><small>Norte de Santander</small></div></div>
    </aside>
    <div className="workspace">
      <header className="topbar">
        <div className="topbar-path"><button className="icon-button mobile-menu" type="button" aria-label="Abrir menú" onClick={() => setDrawer(true)}><Menu size={22} /></button>
          <span>Laboratorio</span><ChevronRight size={14} /><strong>{current.name}</strong>
        </div>
        <div className="header-actions"><VersionBadge version={version} /><span className="municipality"><MapPin size={15} /> Pamplona, Colombia</span>
          <button className="icon-button theme-toggle" type="button" title={dark ? 'Modo claro' : 'Modo oscuro'} aria-label={dark ? 'Activar modo claro' : 'Activar modo oscuro'} onClick={() => setDark(!dark)}>{dark ? <Sun size={19} /> : <Moon size={18} />}</button>
        </div>
      </header>
      {page === 'ciudad' && <main className="city-main" id="contenido">
        <Suspense fallback={<div className="city-loading" role="status"><span className="city-spinner" /><b>Cargando el visor 3D</b></div>}>
          <CityView version={version} basin={basin} onCatchment={(output) => {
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
          <div><h1>{current.name}</h1><p>{descriptions[page]}</p></div>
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
          <div className="provenance"><span /><div>{hasMeasuredRain ? 'Lluvia estimada con datos importados · demás parámetros de escenario' : 'Escenario ilustrativo · parámetros editables'}</div></div>
          {runoffError && <Notice warning>{runoffError}</Notice>}
          {value?.warnings?.map((warning) => <Notice key={warning} warning>{warning}</Notice>)}
        </>}
        {page === 'panel' && <>
          {kpiGrid}
          <div className="dashboard-grid"><div className="module-stack">{map}<Comparison rows={scenarioResults} method={method} onOpen={() => go('escenarios')} /></div>{settings}</div>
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
          <Terrain terrain={terrain} file={terrainFile} busy={terrainBusy || catchmentBusy} error={terrainError} onFile={(file) => void loadTerrain(file)} onLoad={(source) => void loadTerrain(undefined, source)} source={terrainSource} contours={contours} setContours={setContours} />
        </div>}
        {page === 'precipitacion' && <div className="module-stack">
          <Precipitation rain={rain} data={rainData} source={rainSource} busy={rainBusy} error={rainError}
            band={band} setBand={setBand} cell={cell} setCell={setCell} power={power} setPower={setPower}
            onFile={(file) => void loadRain(file)} onDemo={() => void loadRain()} onBasin={(file) => void loadBasin(file)}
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
        {page === 'escorrentia' && <>{kpiGrid}<div className="dashboard-grid runoff-grid"><Methodology result={result} />{settings}</div></>}
        {page === 'escenarios' && <div className="module-stack"><div className="action-row">
          <SlidersHorizontal size={18} /><select aria-label="Método comparado" value={method} onChange={(event) => setMethod(event.target.value as Method)}><option value="rational">Método racional</option><option value="scs_cn">Método SCS-CN</option></select>
        </div><Comparison rows={scenarioResults} method={method} detailed onOpen={() => {}} />
          <ScenarioMapPanel basin={basin} baseline={input} method={method} rainfallZones={rain?.thiessen} synthetic={synthetic} onResult={setRunoffMap} />
          {map}
        </div>}
        {page === 'modelos' && <Learning />}
        {page === 'resultados' && <Reports rows={scenarioResults} geography={selectedGeography} method={method} runoff={result} rain={rain} />}
        {page === 'metodologia' && <Methodology result={result} />}
        <footer className="workspace-foot">HydroPamplona AI <span>·</span> Análisis hidrológico de evento</footer>
      </main>}
    </div>
  </div>
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
