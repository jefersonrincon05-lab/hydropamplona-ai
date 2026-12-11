import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import { chainSegments, FlowWalkers } from './flowchain'
import { MapRainSim } from './MapRainSim'
import { Compass, Layers3, Maximize, Minus, Plus, LocateFixed, Map, Play, Pause } from 'lucide-react'
import type { GeoJsonObject, Geography, Method, Moisture, Relief, Scene3D, Station, TerrainDem } from './types'
import type { Coordinate } from './SpatialAnalysis'
import { api, format, saveLocal } from './api'
import { orderColor, orderWeight } from './streamStyle'
// three.js solo se descarga al abrir la vista 3D.
const TerrainView = lazy(() => import('./TerrainView'))
import 'leaflet/dist/leaflet.css'

interface Props {
  boundary: GeoJsonObject | null
  urban: GeoJsonObject | null
  basin: GeoJsonObject | null
  thiessen?: Geography
  isohyets?: Geography
  flow?: Geography
  stations: Station[]
  relief: Relief | null
  synthetic: boolean
  dense?: boolean
  dark: boolean
  catalog: Geography | null
  contours: Geography | null
  hydrography: Geography | null
  subzones: Geography | null
  showContours: boolean
  terrainScene?: Scene3D
  /** Se llama al abrir el 3D sin terreno procesado, para pedir el terreno con red D8. */
  onNeedTerrain?: () => void
  terrainDem?: TerrainDem
  overlay?: 'thiessen' | 'isohyets'
  runoffDifference?: Geography
  runoffMethod?: Method
  onOutletPick?: (coordinate: Coordinate) => void
  outlet?: Coordinate | null
  basinLabel?: string
  /** Red de cauces derivada del DEM con la propiedad «orden» (Strahler). */
  streams?: Geography
  mainChannel?: GeoJsonObject
  rainEvent?: { precipitation_mm: number; duration_minutes: number; moisture: Moisture }
}

interface Layers {
  boundary: boolean
  urban: boolean
  relief: boolean
  thiessen: boolean
  isohyets: boolean
  flow: boolean
  stations: boolean
  catalog: boolean
  contours: boolean
  slope: boolean
  cover: boolean
  hydrography: boolean
  subzones: boolean
  streams: boolean
}

const palette = ['#35b9aa', '#6ca7c8', '#7771c5', '#e1ac60', '#ad7cbd', '#52ab75']
const rainPalette = ['#b3e6ed', '#6dc5d6', '#37a5bd', '#317fa4', '#4465a4', '#50478d']
const differenceColors = { decrease: '#2476a3', neutral: '#eaedf0', increase: '#bd4a28' }
// Teselas estándar de OpenStreetMap: no requieren clave (los mosaicos de CARTO ahora exigen una
// y, sin ella, superponen la marca «API key required»). Política de uso: tile.openstreetmap.org.
const baseAttribution = '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">colaboradores de OpenStreetMap</a>'

export default function MapPanel(props: Props) {
  const {
    boundary, urban, basin, thiessen, isohyets, flow, stations, relief, synthetic, dense,
    dark, overlay, catalog, contours, hydrography, subzones, showContours, terrainScene, terrainDem, onNeedTerrain,
    runoffDifference, runoffMethod, onOutletPick, outlet, basinLabel = 'Cuenca importada', rainEvent, streams, mainChannel,
  } = props
  const [leaflet, setLeaflet] = useState<L.Map | null>(null)
  const [rainActive, setRainActive] = useState(false)
  const container = useRef<HTMLDivElement>(null)
  const mapCard = useRef<HTMLElement>(null)
  const mapWindow = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const extent = useRef<L.LatLngBounds | null>(null)
  const [options, setOptions] = useState<Layers>({
    boundary: true, urban: true, relief: true, thiessen: false, isohyets: false, flow: true, stations: true, catalog: true, contours: showContours, slope: false, cover: false, hydrography: false, subzones: false, streams: true,
  })
  const [showLayers, setShowLayers] = useState(false)
  const [animate, setAnimate] = useState(false)
  const [mode, setMode] = useState<'2d' | '3d'>('2d')
  const [exportError, setExportError] = useState('')
  const [localSurface, setLocalSurface] = useState<Scene3D | null>(null)
  const [scene3d, setScene3d] = useState<{ streams: Geography | null; buildings: Geography | null }>({ streams: null, buildings: null })
  const [meshError, setMeshError] = useState(false)
  const [baseError, setBaseError] = useState(false)
  const differenceField = runoffMethod === 'scs_cn' ? 'delta_scs_cn_mm' : 'delta_rational_mm'
  const differenceMagnitude = Math.max(0, ...(runoffDifference?.features ?? []).map(
    (feature) => Math.abs(Number(feature.properties?.[differenceField]) || 0),
  ))

  useEffect(() => {
    if (!container.current) return
    const instance = L.map(container.current, {
      zoomControl: false, scrollWheelZoom: false, preferCanvas: true, attributionControl: true,
    }).setView([7.37283590413, -72.6477010861], 11)
    instance.attributionControl.setPrefix(false)
    L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(instance)
    map.current = instance
    setLeaflet(instance)
    const resize = new ResizeObserver(() => instance.invalidateSize({ pan: false }))
    resize.observe(container.current)
    return () => { resize.disconnect(); instance.remove(); map.current = null; setLeaflet(null) }
  }, [])

  useEffect(() => {
    if (!map.current) return
    const layer = L.tileLayer(
      'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      { attribution: baseAttribution, crossOrigin: true, maxZoom: 19, className: dark ? 'osm-dark' : 'osm-light' },
    ).addTo(map.current)
    layer.on('tileerror', () => setBaseError(true))
    layer.on('tileload', () => setBaseError(false))
    return () => { layer.remove() }
  }, [dark])

  useEffect(() => {
    if (!map.current || (!basin && !boundary)) return
    const bounds = L.geoJSON(basin ?? boundary!).getBounds()
    if (bounds.isValid()) {
      extent.current = bounds
      map.current.fitBounds(bounds, { padding: [36, 40], maxZoom: 14 })
    }
  }, [boundary, basin])

  useEffect(() => {
    const current = map.current
    if (!current || !onOutletPick) return
    setMode('2d')
    const pick = ({ latlng }: L.LeafletMouseEvent) =>
      onOutletPick({ latitude: latlng.lat, longitude: L.Util.wrapNum(latlng.lng, [-180, 180], true) })
    current.on('click', pick)
    return () => { current.off('click', pick) }
  }, [onOutletPick])

  useEffect(() => {
    setOptions((current) => ({ ...current, contours: showContours }))
  }, [showContours])

  useEffect(() => {
    if (!overlay) return
    setOptions((current) => ({ ...current, thiessen: overlay === 'thiessen', isohyets: overlay === 'isohyets' }))
  }, [overlay, thiessen, isohyets])

  useEffect(() => {
    if (!map.current) return
    const layers = L.layerGroup().addTo(map.current)
    if (relief && options.relief && !options.slope && !options.cover) L.imageOverlay('/data/pamplona-relieve.png', relief.bounds, {
      opacity: dark ? 0.48 : 0.69, attribution: relief.dem_citation ?? 'Copernicus DEM GLO-30', crossOrigin: true,
    }).addTo(layers)
    if (relief && options.slope) L.imageOverlay('/data/pamplona-pendientes.png', relief.bounds, {
      opacity: 0.9, attribution: relief.dem_citation ?? 'Copernicus DEM GLO-30', crossOrigin: true,
    }).addTo(layers)
    if (relief && options.cover) L.imageOverlay('/data/pamplona-cobertura.png', relief.bounds, {
      opacity: 0.88, attribution: relief.land_cover_citation ?? 'ESA WorldCover', crossOrigin: true,
    }).addTo(layers)
    if (contours && options.contours) L.geoJSON(contours, {
      style: { color: '#875b40', weight: 0.7, opacity: 0.7 },
      onEachFeature: (feature, layer) => {
        const elevation = feature.properties?.elevacion_m ?? feature.properties?.elevation_m
        if (typeof elevation === 'number') layer.bindTooltip(`${format(elevation, 0)} m`)
      },
      attribution: relief?.dem_citation,
    }).addTo(layers)
    if (hydrography && options.hydrography) L.geoJSON(hydrography, {
      style: { color: '#3a9cd1', weight: 1.3, opacity: .86, interactive: false }, attribution: 'Red hídrica · IGAC',
    }).addTo(layers)
    if (subzones && options.subzones) L.geoJSON(subzones, {
      style: { color: '#9668b8', weight: 1.4, opacity: .85, fillColor: '#a776b8', fillOpacity: .13 },
      onEachFeature: (feature, layer) => {
        const label = document.createElement('span')
        label.textContent = String(feature.properties?.nombre ?? 'Subzona hidrográfica')
        layer.bindTooltip(label)
      },
      attribution: 'Subzonas hidrográficas · IDEAM',
    }).addTo(layers)
    if (!runoffDifference && thiessen && options.thiessen) L.geoJSON(thiessen, {
      style: (feature) => {
        const id = thiessen.features.findIndex((item) => item === feature)
        return { color: '#246366', fillColor: palette[Math.max(0, id) % palette.length], weight: 1.4, fillOpacity: 0.46 }
      },
      onEachFeature: (feature, layer) => {
        const props = feature.properties ?? {}
        const content = document.createElement('span')
        content.textContent = `Thiessen · ${String(props.station_id ?? props.id ?? 'área de influencia')}`
        layer.bindTooltip(content)
      },
    }).addTo(layers)
    if (!runoffDifference && isohyets && options.isohyets) L.geoJSON(isohyets, {
      style: (feature) => {
        const index = isohyets.features.findIndex((item) => item === feature)
        return { color: '#347f9f', fillColor: rainPalette[Math.max(0, index) % rainPalette.length], weight: 1.1, fillOpacity: 0.59 }
      },
      onEachFeature: (feature, layer) => {
        const props = feature.properties ?? {}
        const lower = props.lower_mm ?? props.min_mm ?? props.band_min_mm
        const upper = props.upper_mm ?? props.max_mm ?? props.band_max_mm
        const content = document.createElement('span')
        content.textContent = typeof lower === 'number' && typeof upper === 'number'
          ? `Isoyetas · ${format(lower)}–${format(upper)} mm` : 'Franja entre isoyetas'
        layer.bindTooltip(content)
      },
    }).addTo(layers)
    if (runoffDifference) L.geoJSON(runoffDifference, {
      style: (feature) => {
        const delta = Number(feature?.properties?.[differenceField]) || 0
        const color = Math.abs(delta) < 1e-7 ? differenceColors.neutral
          : delta < 0 ? differenceColors.decrease : differenceColors.increase
        return {
          color: '#56626c', weight: 1, fillColor: color,
          fillOpacity: differenceMagnitude ? 0.34 + 0.49 * Math.abs(delta) / differenceMagnitude : 0.75,
        }
      },
      onEachFeature: (feature, layer) => {
        const label = document.createElement('span')
        label.textContent = `Cambio de lámina: ${format(Number(feature.properties?.[differenceField]), 2)} mm`
        layer.bindTooltip(label)
      },
    }).addTo(layers)
    if (boundary && options.boundary) L.geoJSON(boundary, {
      style: { color: dark ? '#64d8d1' : '#098b88', weight: 2.1, fillColor: '#57c2b4', fillOpacity: options.slope || options.cover ? 0 : 0.09, dashArray: '6 4', interactive: false },
      attribution: 'Límite municipal · IGAC',
    }).addTo(layers)
    if (urban && options.urban) L.geoJSON(urban, {
      // Sobre la pendiente o la cobertura solo el contorno: el relleno blanqueaba el casco urbano.
      style: { color: dark ? '#7fe3ea' : '#066a72', weight: 1.6, fillColor: '#088e99', fillOpacity: options.slope || options.cover ? 0 : 0.14, interactive: false },
      attribution: 'Cabecera municipal · DANE',
    }).addTo(layers)
    if (basin) L.geoJSON(basin, {
      style: streams
        ? { color: dark ? '#e3f6fb' : '#0b3954', weight: 2.4, fillColor: dark ? '#4cb3dc' : '#2b8cbe', fillOpacity: dark ? 0.10 : 0.07, interactive: false }
        : { color: '#855bcc', weight: 2, fillOpacity: 0.04, interactive: false },
    }).addTo(layers)
    if (streams && options.streams) {
      L.geoJSON(streams, {
        style: (feature) => {
          const order = Number(feature?.properties?.orden) || 1
          return { color: dark ? '#06121a' : '#ffffff', weight: orderWeight(order) + 2, opacity: 0.55, lineCap: 'round', lineJoin: 'round', interactive: false }
        },
      }).addTo(layers)
      L.geoJSON(streams, {
        style: (feature) => {
          const order = Number(feature?.properties?.orden) || 1
          return { color: orderColor(order, dark), weight: orderWeight(order), opacity: 0.95, lineCap: 'round', lineJoin: 'round' }
        },
        onEachFeature: (feature, layer) => {
          const label = document.createElement('span')
          const p = feature.properties ?? {}
          label.textContent = `Cauce de orden ${p.orden} · ${format(p.longitud_km, 2)} km · drena ${format(p.area_drenada_km2, 2)} km²`
          layer.bindTooltip(label, { sticky: true })
        },
      }).addTo(layers)
      if (mainChannel) L.geoJSON(mainChannel, {
        style: { color: dark ? '#ef8a62' : '#c2583a', weight: 2, dashArray: '6 5', opacity: 0.95, interactive: false },
      }).addTo(layers)
    }
    if (outlet) L.circleMarker([outlet.latitude, outlet.longitude], {
      radius: 7, color: '#fff', weight: 2, fillColor: '#694db1', fillOpacity: 1,
      interactive: !onOutletPick,
    }).bindTooltip('Punto de salida').addTo(layers)
    if (flow && options.flow) L.geoJSON(flow, {
      style: { color: '#2675bf', weight: 1.3, opacity: 0.72, interactive: false },
    }).addTo(layers)
    if (catalog && options.catalog) L.geoJSON(catalog, {
      pointToLayer: (_feature, latlng) => L.circleMarker(latlng, {
        radius: 5.5, fillColor: '#d68c51', color: '#fff', fillOpacity: 1, weight: 1.6,
      }),
      onEachFeature: (feature, layer) => {
        const label = document.createElement('span')
        label.textContent = `${feature.properties?.nombre ?? 'Estación'} · ${feature.properties?.estado ?? 'Catálogo IDEAM'}`
        layer.bindTooltip(label)
      },
      attribution: 'Catálogo de estaciones · IDEAM (CC BY-SA 4.0)',
    }).addTo(layers)
    if (options.stations) {
      for (const station of stations) {
        const label = document.createElement('span')
        label.textContent = `${station.id} · ${format(station.precipitation_mm)} mm${synthetic ? ' · sintético' : ''}`
        L.circleMarker([station.latitude, station.longitude], {
          radius: 5, fillColor: '#0c6777', color: '#fff', fillOpacity: 1, weight: 2,
        }).bindTooltip(label).addTo(layers)
      }
    }
    return () => { layers.remove() }
  }, [boundary, urban, basin, thiessen, isohyets, flow, stations, relief, synthetic, dark, options, catalog, contours, hydrography, subzones, runoffDifference, differenceField, differenceMagnitude, outlet, onOutletPick, streams, mainChannel])

  useEffect(() => {
    if (!map.current || !flow || !options.flow || !animate || mode !== '2d') return
    // Los tramos D8 son de una celda: se encadenan para que cada punto recorra el cauce completo.
    const flat: number[] = []
    for (const feature of flow.features) {
      if (feature.geometry.type !== 'LineString') continue
      const coordinates = feature.geometry.coordinates
      for (let k = 1; k < coordinates.length; k++) flat.push(...coordinates[k - 1].slice(0, 2), ...coordinates[k].slice(0, 2))
    }
    if (!flat.length) return
    const chain = chainSegments(flat, 1e-7)
    const count = Math.min(300, Math.max(60, Math.round(chain.length.length * 0.5)))
    const walkers = new FlowWalkers(chain, count, 3, 15)
    const marks = L.layerGroup().addTo(map.current)
    const markers = Array.from({ length: count }, (_, p) => {
      const [lon, lat] = walkers.position(p)
      return L.circleMarker([lat, lon], {
        radius: 3, color: '#0385c5', fillColor: '#60d5ff', fillOpacity: 1, weight: 1, interactive: false,
      }).addTo(marks)
    })
    let frame: number
    let last = performance.now()
    function draw(time: number) {
      walkers.step((time - last) / 1000)
      last = time
      markers.forEach((marker, p) => {
        const [lon, lat] = walkers.position(p)
        marker.setLatLng([lat, lon])
      })
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    return () => { cancelAnimationFrame(frame); marks.remove() }
  }, [flow, animate, options.flow, mode])

  useEffect(() => {
    if (mode === '3d' && !terrainScene) onNeedTerrain?.()
  }, [mode, terrainScene, onNeedTerrain])

  useEffect(() => {
    if (mode !== '3d' || terrainScene || localSurface) return
    const controller = new AbortController()
    api<{ elevations_m: (number | null)[][]; bounds: [[number, number], [number, number]] }>(
      '/data/pamplona-malla.json', undefined, controller.signal,
    ).then(({ elevations_m, bounds }) => {
      // Malla de respaldo en grados, con una escala métrica local (equirectangular).
      const [[south, west], [north, east]] = bounds
      const rows = elevations_m.length
      const columns = elevations_m[0]?.length ?? 0
      const kx = 111_320 * Math.cos((south + north) / 2 * Math.PI / 180)
      const ky = 110_574
      const width = (east - west) * kx
      const height = (north - south) * ky
      setLocalSurface({
        rows, columns, elevation_m: elevations_m.flat(),
        transform: [width / columns, 0, 0, 0, -height / rows, height],
        geo_to_grid: [kx, 0, -west * kx, 0, ky, -south * ky],
        spacing_m: width / columns,
        aggregation: 'Malla de vista previa del DSM Copernicus',
      })
      setMeshError(false)
    }).catch(() => { if (!controller.signal.aborted) setMeshError(true) })
    return () => controller.abort()
  }, [mode, terrainScene, localSurface])

  useEffect(() => {
    if (mode !== '3d') return
    const controller = new AbortController()
    const load = (path?: string | null) => path
      ? api<Geography>(path, undefined, controller.signal).catch(() => null)
      : Promise.resolve(null)
    void Promise.all([load(terrainDem?.streams_file ?? (terrainScene ? null : '/data/pamplona-hidrografia.geojson')), load(terrainDem?.buildings_file)])
      .then(([streams, buildings]) => { if (!controller.signal.aborted) setScene3d({ streams, buildings }) })
    return () => controller.abort()
  }, [mode, terrainDem?.streams_file, terrainDem?.buildings_file, terrainScene])

  const toggles: [keyof Layers, string, boolean][] = [
    ['boundary', 'Límite municipal', !!boundary],
    ['urban', 'Cabecera municipal', !!urban],
    ['relief', 'Relieve sombreado', !!relief],
    ['slope', 'Pendiente en grados', !!relief],
    ['cover', 'Cobertura ESA 2021', !!relief],
    ['contours', 'Curvas de nivel', !!contours],
    ['hydrography', 'Red hidrográfica · IGAC', !!hydrography],
    ['subzones', 'Subzonas · IDEAM', !!subzones],
    ['catalog', 'Estaciones · IDEAM', !!catalog],
    ['stations', synthetic ? 'Puntos sintéticos' : 'Estaciones importadas', stations.length > 0],
    ['thiessen', 'Polígonos de Thiessen', !!thiessen && !runoffDifference],
    ['isohyets', 'Franjas de isoyetas', !!isohyets && !runoffDifference],
    ['flow', 'Trayectorias D8', !!flow],
    ['streams', 'Red de cauces · orden de Strahler', !!streams],
  ]
  const legend = toggles.filter(([key, , available]) => options[key] && available && key !== 'relief' && key !== 'streams')
  const maxOrder = Math.max(0, ...(streams?.features ?? []).map((feature) => Number(feature.properties?.orden) || 0))
  function recenter() {
    if (extent.current) map.current?.fitBounds(extent.current, { padding: [36, 40], maxZoom: 14 })
  }
  function fullscreen() {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => {})
    else void mapCard.current?.requestFullscreen().catch(() => {})
  }

  async function exportMap() {
    if (!mapWindow.current) return
    try {
      setExportError('')
      const html2canvas = (await import('html2canvas')).default
      const canvas = await html2canvas(mapWindow.current, {
        useCORS: true, backgroundColor: '#e2e8dd', logging: false,
        ignoreElements: (element) => element.classList.contains('map-controls') || element.classList.contains('layer-options'),
      })
      canvas.toBlob((blob) => {
        if (blob) saveLocal(blob, 'hydropamplona-mapa.png')
        else setExportError('No se pudo guardar el mapa en formato PNG.')
      })
    } catch {
      setExportError('No se pudo guardar el mapa en formato PNG.')
    }
  }

  return (
    <section className={`card map-card ${dense ? 'map-dense' : ''}`} ref={mapCard} aria-label="Mapa hidrológico">
      <div className="card-heading">
        <div className="card-title"><span className="inline-icon"><Map size={19} /></span><div><h2>Mapa hidrológico</h2><p>Pamplona, Norte de Santander</p></div></div>
        <div className="action-row">
          <button type="button" className="button button-small" onClick={() => setMode(mode === '2d' ? '3d' : '2d')}>{mode === '2d' ? 'Ver 3D' : 'Ver 2D'}</button>
          {mode === '2d' && <><button type="button" className="button button-small" onClick={() => void exportMap()}>PNG</button><button type="button" className="button button-small" onClick={() => setShowLayers(!showLayers)} aria-expanded={showLayers}><Layers3 size={15} /> Capas</button></>}
        </div>
      </div>
      {mode === '3d' && <div className="terrain-3d">
        {terrainScene || localSurface
          ? <Suspense fallback={<p className="muted">Cargando el visor 3D…</p>}>
            <TerrainView key={dark ? "oscuro" : "claro"}
              scene={(terrainScene ?? localSurface)!}
              overlays={{ flow, streams: scene3d.streams, basin, buildings: scene3d.buildings, outlet }}
              rainIntensity={rainEvent ? rainEvent.precipitation_mm / Math.max(rainEvent.duration_minutes, 1) * 60 : undefined}
              caption={terrainDem?.description ?? (terrainScene ? 'DEM cargado por el usuario.' : 'Vista previa: cargando el terreno procesado con la red D8…')}
            />
          </Suspense>
          : <p className="muted">{meshError ? 'No se pudo cargar la malla de elevación.' : 'Cargando la malla de elevación…'}</p>}
        {relief?.dem_citation && terrainDem?.source !== 'cabecera' && <p className="terrain-citation">{relief.dem_citation}</p>}
      </div>}
      {exportError && <div className="notice notice-warning">{exportError}</div>}
      <div className="map-window" ref={mapWindow} hidden={mode !== '2d'}>
        <div className={`leaflet-view${onOutletPick ? ' outlet-picking' : ''}`} ref={container} />
        <div className="map-control map-north" aria-label="Norte hacia arriba"><Compass size={18} /><b>N</b></div>
        <div className="map-controls" aria-label="Controles del mapa">
          <button type="button" title="Acercar" aria-label="Acercar" onClick={() => map.current?.zoomIn()}><Plus size={17} /></button>
          <button type="button" title="Alejar" aria-label="Alejar" onClick={() => map.current?.zoomOut()}><Minus size={17} /></button>
          <button type="button" title="Centrar en el área de estudio" aria-label="Centrar en el área de estudio" onClick={recenter}><LocateFixed size={16} /></button>
          <button type="button" title="Pantalla completa" aria-label="Pantalla completa" onClick={fullscreen}><Maximize size={15} /></button>
        </div>
        {showLayers && <div className="layer-options">
          <strong>Capas disponibles</strong>
          {toggles.map(([key, label, available]) => <label key={key}>
            <input type="checkbox" checked={options[key] && available} disabled={!available} onChange={(event) => {
              const checked = event.target.checked
              setOptions((current) => ({ ...current, [key]: checked,
                ...(checked && key === 'cover' ? { slope: false } : {}),
                ...(checked && key === 'slope' ? { cover: false } : {}),
              }))
            }} /> {label}
          </label>)}
        </div>}
        {(legend.length > 0 || runoffDifference || basin) && <div className="map-legend"><strong>Leyenda</strong>{legend.map(([key, label]) => <span key={key}><i className={`legend-${key}`} />{label}</span>)}{basin && <span><i className="legend-basin" style={streams ? { background: dark ? '#e3f6fb' : '#0b3954' } : undefined} />{basinLabel}</span>}
          {outlet && <span><i style={{ background: '#694db1' }} />Punto de salida</span>}
          {streams && options.streams && maxOrder > 0 && <>
            <strong>Cauces · orden de Strahler</strong>
            {Array.from({ length: maxOrder }, (_, i) => i + 1).map((order) => <span key={order}><i className="legend-line" style={{ background: orderColor(order, dark), height: Math.min(7, orderWeight(order)) }} />Orden {order}</span>)}
            {mainChannel && <span><i className="legend-line legend-dash" />Cauce principal</span>}
          </>}
          {runoffDifference && <>
            <strong>Cambio de lámina (mm)</strong>
            <span><i style={{ background: differenceColors.decrease }} />Reducción</span>
            <span><i style={{ background: differenceColors.neutral }} />Sin cambio</span>
            <span><i style={{ background: differenceColors.increase }} />Aumento</span>
          </>}
          {options.slope && relief?.slope_degrees_colors?.map(([value, color]) => <span key={value}><i style={{ background: color }} />{value}°</span>)}
          {options.cover && relief?.land_cover_classes?.map(({ code, name, color }) => <span key={code}><i style={{ background: color }} />{name}</span>)}
        </div>}
        {baseError && <div className="map-unavailable">Capas locales · mapa base no disponible</div>}
      </div>
      {rainEvent && mode === '2d' && <MapRainSim map={leaflet} precipitation={rainEvent.precipitation_mm} duration={rainEvent.duration_minutes} moisture={rainEvent.moisture} method={runoffMethod ?? 'rational'} active={rainActive} onActive={setRainActive} />}
      {flow && mode === '2d' && <div className="map-foot"><button className="button button-small" type="button" disabled={!options.flow} onClick={() => setAnimate(!animate)}>{animate ? <Pause size={14} /> : <Play size={14} />}{animate ? 'Pausar' : 'Animar flujo'}</button><span>{options.flow
        ? <>Los puntos recorren los tramos D8 de mayor área contribuyente, en el sentido en que drena el terreno. Su rapidez es ilustrativa: no es caudal, velocidad ni profundidad. La simulación de lluvia-escorrentía está en <a href="#ciudad">Ciudad 3D</a>.</>
        : 'Activa la capa «Trayectorias D8» para animar el flujo.'}</span></div>}
    </section>
  )
}
