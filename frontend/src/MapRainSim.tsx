/** Simulación de lluvia-escorrentía sobre el mapa 2D (Leaflet).
 *
 * Usa el mismo motor que Ciudad 3D: exceso SCS-CN por cobertura calculado en el servidor
 * (/api/simulacion/lluvia, módulo de Codex sin cambios) y tránsito por depósitos lineales
 * sobre la red D8 de 8 m de la cabecera (rainsim.ts). La precipitación, la duración y la
 * humedad previa vienen del panel «Parámetros». El color muestra el caudal transitado por
 * celda; no es una lámina de inundación.
 */
import { useEffect, useRef, useState } from 'react'
import L from 'leaflet'
import { CloudRain, Pause, Play, RotateCcw } from 'lucide-react'
import { loadSimGrid, RunoffSim, type RainEvent, type SimGrid } from './rainsim'
import type { Moisture } from './types'

type Affine = [number, number, number, number, number, number]

// ImageOverlay con un <canvas> en lugar de <img>: Leaflet lo posiciona y escala igual al hacer zoom.
const CanvasOverlay = L.ImageOverlay.extend({
  _initImage(this: L.ImageOverlay & { _image: HTMLElement; _url: unknown; _zoomAnimated: boolean; _updateOpacity: () => void }) {
    const canvas = this._url as HTMLCanvasElement
    this._image = canvas
    L.DomUtil.addClass(canvas, 'leaflet-image-layer')
    if (this._zoomAnimated) L.DomUtil.addClass(canvas, 'leaflet-zoom-animated')
    canvas.style.pointerEvents = 'none'
    this._updateOpacity()
  },
}) as unknown as new (canvas: HTMLCanvasElement, bounds: L.LatLngBoundsExpression, options?: L.ImageOverlayOptions) => L.ImageOverlay

interface Status { time: number; rain: number; outlet: number; peak: number }

const numbers = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })
const fixed2 = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const decimals = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 1 })
const moistureLabel: Record<Moisture, string> = { dry: 'seca (AMC I)', normal: 'normal (AMC II)', wet: 'húmeda (AMC III)' }

function paint(sim: RunoffSim, pixels: ImageData) {
  const raining = sim.time < sim.event.duration_min * 60
  const { cn } = sim.grid
  const q = sim.discharge
  const data = pixels.data
  for (let i = 0; i < cn.length; i++) {
    const o = i * 4
    if (!cn[i]) { data[o + 3] = 0; continue }
    // Caudal en escala logarítmica: 10⁻⁴ m³/s apenas visible, ≥ 1 m³/s azul intenso.
    const level = q[i] > 0 ? Math.min(1, Math.max(0, (Math.log10(q[i]) + 4) / 4)) : 0
    const alpha = Math.max(raining ? 0.08 : 0, level > 0 ? 0.2 + 0.75 * level : 0)
    data[o] = 150 - 140 * level
    data[o + 1] = 210 - 150 * level
    data[o + 2] = 245 - 60 * level
    data[o + 3] = alpha * 255
  }
}

export function MapRainSim({ map, precipitation, duration, moisture, method, active, onActive }: {
  map: L.Map | null
  precipitation: number
  duration: number
  moisture: Moisture
  method: string
  active: boolean
  onActive: (value: boolean) => void
}) {
  const [busy, setBusy] = useState('')
  const [event, setEvent] = useState<RainEvent | null>(null)
  const [status, setStatus] = useState<Status | null>(null)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(120)
  const grid = useRef<SimGrid | null>(null)
  const geo = useRef<Affine | null>(null)
  const sim = useRef<RunoffSim | null>(null)
  const layer = useRef<{ overlay: L.ImageOverlay; canvas: HTMLCanvasElement; context: CanvasRenderingContext2D; pixels: ImageData } | null>(null)
  const fitted = useRef(false)

  const rainMm = Math.min(500, Math.max(0.1, precipitation || 0))
  const durationMin = Math.min(1440, Math.max(5, duration || 0))
  const clamped = rainMm !== precipitation || durationMin !== duration

  const redraw = () => {
    const current = layer.current
    if (!current || !sim.current) return
    paint(sim.current, current.pixels)
    current.context.putImageData(current.pixels, 0, 0)
  }
  const report = () => {
    const s = sim.current
    if (!s) return
    setStatus({
      time: s.time, rain: s.rainDepth, outlet: s.discharge[s.event.outlet_index],
      peak: s.hydrograph.reduce((max, [, q]) => Math.max(max, q), 0)
    })
    if (s.time >= s.suggestedEnd) setPlaying(false)
  }

  // Calcula el evento con los parámetros actuales; se repite al cambiarlos mientras está activa.
  useEffect(() => {
    if (!active || !map) return
    const controller = new AbortController()
    const timer = window.setTimeout(async () => {
      try {
        setBusy('Cargando la malla D8 de 8 m y las coberturas…')
        if (!geo.current) {
          const manifest = await fetch('/data/ciudad3d/manifest.json', { signal: controller.signal }).then((r) => r.json())
          geo.current = manifest.local_to_geo as Affine
        }
        grid.current ??= await loadSimGrid(controller.signal)
        setBusy('Calculando el exceso de lluvia (SCS-CN)…')
        const parameters = new URLSearchParams({ precipitacion_mm: String(rainMm), duracion_min: String(durationMin), humedad: moisture })
        const response = await fetch(`/api/simulacion/lluvia?${parameters}`, { signal: controller.signal })
        const body = await response.json()
        if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Código ${response.status}`)
        const rain = body as RainEvent
        const g = rain.grid
        if (!layer.current || layer.current.canvas.width !== g.columns || layer.current.canvas.height !== g.rows) {
          layer.current?.overlay.remove()
          const canvas = document.createElement('canvas')
          canvas.width = g.columns
          canvas.height = g.rows
          const context = canvas.getContext('2d')!
          const t = geo.current!
          const corner = (x: number, y: number) => {
            const lon = t[0] * x + t[1] * y + t[2]
            const lat = t[3] * x + t[4] * y + t[5]
            return L.latLng(lat, lon)
          }
          const [ox, oy] = g.origin_local
          const bounds = L.latLngBounds([corner(ox, oy), corner(ox + g.columns * g.cell_m, oy), corner(ox, oy - g.rows * g.cell_m), corner(ox + g.columns * g.cell_m, oy - g.rows * g.cell_m)])
          const overlay = new CanvasOverlay(canvas, bounds, { opacity: 1, interactive: false, zIndex: 450 }).addTo(map)
          layer.current = { overlay, canvas, context, pixels: context.createImageData(g.columns, g.rows) }
        }
        if (!fitted.current) {
          // Tras el encuadre general del mapa, se acerca a la cabecera simulada.
          const bounds = layer.current.overlay.getBounds()
          window.setTimeout(() => map.flyToBounds(bounds, { padding: [8, 8], duration: 0.8 }), 250)
          fitted.current = true
        }
        sim.current = new RunoffSim(grid.current, rain)
        setEvent(rain)
        redraw()
        report()
        setPlaying(true)
        setBusy('')
      } catch (reason) {
        if (!controller.signal.aborted) setBusy(`No se pudo simular: ${(reason as Error).message}`)
      }
    }, event ? 500 : 0)
    return () => { controller.abort(); window.clearTimeout(timer) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, map, rainMm, durationMin, moisture])

  // Reproducción.
  useEffect(() => {
    if (!playing || !active) return
    let frame = 0
    let last = performance.now()
    let reported = 0
    const loop = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000)
      last = now
      const s = sim.current
      if (s) {
        s.step(Math.min(80, Math.max(1, Math.round((speed * dt) / s.dt))))
        redraw()
        if (now - reported > 150) { reported = now; report() }
      }
      frame = requestAnimationFrame(loop)
    }
    frame = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(frame)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, active, speed])

  // Al desactivar se quita la capa.
  useEffect(() => {
    if (active) return
    setPlaying(false)
    layer.current?.overlay.remove()
    layer.current = null
    sim.current = null
    fitted.current = false
    setEvent(null)
    setStatus(null)
    setBusy('')
  }, [active])

  useEffect(() => () => { layer.current?.overlay.remove() }, [])

  function seek(minutes: number) {
    let s = sim.current
    if (!s) return
    if (minutes * 60 < s.time) { s = new RunoffSim(s.grid, s.event); sim.current = s }
    const steps = Math.ceil((minutes * 60 - s.time) / s.dt)
    for (let done = 0; done < steps; done += 40) s.step(Math.min(40, steps - done))
    redraw()
    report()
  }

  if (!active) {
    return <div className="map-rain map-rain-idle">
      <button type="button" className="button button-small button-primary" onClick={() => onActive(true)} disabled={!map}><CloudRain size={15} /> Simular lluvia en el mapa</button>
      <span>Con {decimals.format(rainMm)} mm en {numbers.format(durationMin)} min (panel Parámetros), humedad {moistureLabel[moisture]}.</span>
    </div>
  }
  const t = status?.time ?? 0
  return <div className="map-rain">
    <div className="map-rain-head">
      <strong><CloudRain size={15} /> Lluvia de {decimals.format(rainMm)} mm en {numbers.format(durationMin)} min · humedad {moistureLabel[moisture]}</strong>
      <div className="map-rain-actions">
        {event && <button type="button" className="button button-small" onClick={() => setPlaying(!playing)}>{playing ? <><Pause size={14} /> Pausa</> : <><Play size={14} /> Continuar</>}</button>}
        {event && <button type="button" className="button button-small" onClick={() => seek(0)} title="Reiniciar"><RotateCcw size={14} /></button>}
        <label className="button button-small">Velocidad <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>{[30, 60, 120, 300, 600].map((v) => <option key={v} value={v}>×{v}</option>)}</select></label>
        <button type="button" className="button button-small" onClick={() => onActive(false)}>Quitar</button>
      </div>
    </div>
    {busy && <p className="muted compact">{busy}</p>}
    {clamped && <p className="muted compact">El simulador admite de 0,1 a 500 mm y de 5 a 1440 min: se usan {decimals.format(rainMm)} mm y {numbers.format(durationMin)} min.</p>}
    {event && <>
      <label className="map-rain-time">
        <span>t = <b>{numbers.format(t / 60)} min</b> · lluvia caída {decimals.format(status?.rain ?? 0)} de {decimals.format(rainMm)} mm · {t < event.duration_min * 60 ? 'lloviendo' : 'terminó la lluvia; el agua sigue drenando'}</span>
        <input type="range" min={0} max={Math.round(event.duration_min + 75)} step={1} value={Math.round(t / 60)} onChange={(e) => seek(Number(e.target.value))} aria-label="Instante de la simulación" />
      </label>
      <div className="map-rain-stats">
        <span><small>Escorrentía</small><b>{numbers.format(event.summary.runoff_volume_m3)} m³</b><small>C = {fixed2.format(event.summary.runoff_coefficient)} · CN medio {decimals.format(event.summary.mean_cn)}</small></span>
        <span><small>Caudal en la salida (Pamplonita)</small><b>{fixed2.format(status?.outlet ?? 0)} m³/s</b><small>pico hasta ahora {fixed2.format(status?.peak ?? 0)} m³/s</small></span>
        <span><small>Área simulada</small><b>{decimals.format(event.summary.area_km2)} km²</b><small>impermeable {numbers.format(event.summary.impervious_pct)} %</small></span>
        <span className="map-rain-scale"><small>Caudal por celda</small><i /><small>0,0001 · 0,01 · ≥ 1 m³/s</small></span>
      </div>
      <details className="map-rain-notes"><summary>Qué se está viendo y supuestos</summary>
        <p>El color azul es el caudal que pasa por cada celda de 8 m de la cabecera urbana: la lluvia que no se infiltra (exceso SCS-CN por tipo de cobertura) se mueve celda a celda siguiendo la pendiente (D8) con velocidades TR-55, y se concentra en calles y quebradas hasta el río. No es una mancha de inundación ni una profundidad de agua: no hay modelo hidráulico 2D.</p>
        <p>Cambian la simulación: la precipitación acumulada, la duración y la humedad previa del panel Parámetros.{method === 'rational' ? ' El método racional y su coeficiente C no se usan aquí: el reparto de lluvia en escorrentía sale de la curva número (CN) de cada cobertura.' : ' El CN no es el del panel: cada celda usa el CN de su cobertura.'}</p>
        <ul>{event.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
      </details>
    </>}
  </div>
}
