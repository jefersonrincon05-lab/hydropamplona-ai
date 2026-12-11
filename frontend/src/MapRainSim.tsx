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

interface Status { time: number; rain: number; outlet: number; peak: number; hydrograph: [number, number][] }

const numbers = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })
const fixed2 = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const decimals = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 1 })
const moistureLabel: Record<Moisture, string> = { dry: 'seca (AMC I)', normal: 'normal (AMC II)', wet: 'húmeda (AMC III)' }

// Rampa de agua: celeste claro (caudal mínimo visible) → azul profundo (≥ 1 m³/s).
const RAMP = [[178, 226, 240], [110, 192, 222], [43, 152, 189], [16, 104, 150], [6, 55, 92]]
function ramp(level: number): [number, number, number] {
  const t = Math.min(0.9999, Math.max(0, level)) * (RAMP.length - 1)
  const k = Math.floor(t), w = t - k
  return [0, 1, 2].map((c) => RAMP[k][c] + (RAMP[k + 1][c] - RAMP[k][c]) * w) as [number, number, number]
}

/** Nivel logarítmico del caudal: 10⁻⁴ m³/s → 0, 1 m³/s → 1. */
const levelOf = (q: number) => q > 0 ? Math.min(1, Math.max(0, (Math.log10(q) + 4) / 4)) : 0

/** Pinta el nivel suavizado en el tiempo (media exponencial) para evitar parpadeos entre pasos. */
function paint(sim: RunoffSim, pixels: ImageData, shown: Float32Array, blend: number) {
  const raining = sim.time < sim.event.duration_min * 60
  const { cn } = sim.grid
  const q = sim.discharge
  const data = pixels.data
  for (let i = 0; i < cn.length; i++) {
    const o = i * 4
    if (!cn[i]) { data[o + 3] = 0; continue }
    shown[i] += (levelOf(q[i]) - shown[i]) * blend
    const level = shown[i]
    const alpha = Math.max(raining ? 0.06 : 0, level > 0.01 ? 0.18 + 0.8 * level : 0)
    const [r, g, b] = ramp(level)
    data[o] = r
    data[o + 1] = g
    data[o + 2] = b
    data[o + 3] = alpha * 255
  }
}

/** Hidrograma en vivo en la salida, con la duración de la lluvia sombreada. */
function LiveHydrograph({ points, duration, end, now }: { points: [number, number][]; duration: number; end: number; now: number }) {
  const width = 300, height = 74, pad = 4
  const qMax = Math.max(0.01, ...points.map(([, q]) => q)) * 1.15
  const x = (t: number) => pad + (t / end) * (width - 2 * pad)
  const y = (q: number) => height - pad - (q / qMax) * (height - 2 * pad)
  const step = Math.max(1, Math.floor(points.length / 300))
  const sampled = points.filter((_, i) => i % step === 0 || i === points.length - 1)
  const line = sampled.map(([t, q], i) => `${i ? 'L' : 'M'}${x(t).toFixed(1)},${y(q).toFixed(1)}`).join(' ')
  return <svg className="live-hg" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="img" aria-label="Hidrograma en vivo en la salida">
    <rect className="live-hg-rain" x={x(0)} y={0} width={x(duration) - x(0)} height={height} />
    {line && <path className="live-hg-area" d={`${line} L${x(sampled[sampled.length - 1][0])},${y(0)} L${x(sampled[0][0])},${y(0)} Z`} />}
    {line && <path className="live-hg-line" d={line} />}
    <line className="live-hg-now" x1={x(now)} x2={x(now)} y1={0} y2={height} />
  </svg>
}

/** Capa de pantalla con partículas que viajan por la red D8 a la velocidad TR-55 de cada celda
 * y gotas de lluvia mientras dura el evento. Es una visualización: la cantidad de partículas en
 * una celda sigue su caudal, pero no representa profundidad ni volumen. */
class FlowParticles {
  canvas: HTMLCanvasElement
  context: CanvasRenderingContext2D
  cell: Int32Array
  progress: Float32Array
  drops: Float32Array
  affine = [1, 0, 0, 0, 1, 0]
  constructor(readonly map: L.Map, readonly grid: SimGrid, readonly geo: Affine, readonly event: RainEvent, readonly count = 3600) {
    this.canvas = document.createElement('canvas')
    this.canvas.className = 'map-rain-particles'
    map.getContainer().appendChild(this.canvas)
    this.context = this.canvas.getContext('2d')!
    this.cell = new Int32Array(count).fill(-1)
    this.progress = new Float32Array(count)
    this.drops = new Float32Array(900 * 2).map(() => Math.random())
    this.fit()
    map.on('move zoom resize', this.fit)
  }
  /** Afinidad local (m) → píxel de pantalla, válida a escala urbana (Mercator casi lineal). */
  fit = () => {
    const size = this.map.getSize()
    const ratio = window.devicePixelRatio || 1
    this.canvas.width = size.x * ratio
    this.canvas.height = size.y * ratio
    this.canvas.style.width = `${size.x}px`
    this.canvas.style.height = `${size.y}px`
    const g = this.event.grid, t = this.geo
    const toPoint = (x: number, y: number) => this.map.latLngToContainerPoint(L.latLng(t[3] * x + t[4] * y + t[5], t[0] * x + t[1] * y + t[2]))
    const [ox, oy] = g.origin_local
    const p0 = toPoint(ox, oy), px = toPoint(ox + 1000, oy), py = toPoint(ox, oy + 1000)
    this.affine = [(px.x - p0.x) / 1000 * ratio, (py.x - p0.x) / 1000 * ratio, p0.x * ratio - ox * (px.x - p0.x) / 1000 * ratio - oy * (py.x - p0.x) / 1000 * ratio,
      (px.y - p0.y) / 1000 * ratio, (py.y - p0.y) / 1000 * ratio, p0.y * ratio - ox * (px.y - p0.y) / 1000 * ratio - oy * (py.y - p0.y) / 1000 * ratio]
    this.context.clearRect(0, 0, this.canvas.width, this.canvas.height)
  }
  private center(i: number): [number, number] {
    const g = this.event.grid
    const col = i % g.columns, row = Math.floor(i / g.columns)
    return [g.origin_local[0] + (col + 0.5) * g.cell_m, g.origin_local[1] - (row + 0.5) * g.cell_m]
  }
  private spawn(p: number, sim: RunoffSim) {
    const n = this.grid.cn.length
    let best = -1, bestQ = 0
    for (let k = 0; k < 10; k++) {
      const i = Math.floor(Math.random() * n)
      if (!this.grid.cn[i]) continue
      const q = sim.discharge[i]
      if (q > bestQ) { best = i; bestQ = q }
    }
    this.cell[p] = bestQ > 2e-4 ? best : -1
    this.progress[p] = Math.random()
  }
  draw(sim: RunoffSim, dtReal: number, speed: number, playing: boolean) {
    const ctx = this.context, [a, b, c, d, e, f] = this.affine, g = this.event.grid
    ctx.globalCompositeOperation = 'destination-out'
    ctx.fillStyle = 'rgba(0,0,0,0.14)'
    ctx.fillRect(0, 0, this.canvas.width, this.canvas.height)
    ctx.globalCompositeOperation = 'source-over'
    const ratio = window.devicePixelRatio || 1
    const simSeconds = playing ? speed * dtReal : 0
    // Tamaño según el zoom: nunca mayor que la celda en pantalla, para no tapar el mapa al alejarse.
    const cellPx = Math.hypot(a, d) * g.cell_m
    const radiusMax = Math.max(1.4 * ratio, Math.min(3.6 * ratio, cellPx * 0.45))
    const low: number[] = [], high: number[] = []
    for (let p = 0; p < this.count; p++) {
      let i = this.cell[p]
      if (i < 0 || sim.discharge[i] < 1e-4) { this.spawn(p, sim); i = this.cell[p]; if (i < 0) continue }
      const length = g.cell_m
      this.progress[p] += Math.max(0.05, this.grid.velocity[i]) * simSeconds / length
      while (this.progress[p] >= 1) {
        const next = this.grid.downstream[i]
        if (next < 0 || !this.grid.cn[next]) { this.spawn(p, sim); i = this.cell[p]; break }
        this.progress[p] -= 1
        i = next
      }
      this.cell[p] = i
      if (i < 0) continue
      const next = this.grid.downstream[i]
      const [x0, y0] = this.center(i)
      const [x1, y1] = next >= 0 ? this.center(next) : [x0, y0]
      const t = this.progress[p]
      const x = x0 + (x1 - x0) * t, y = y0 + (y1 - y0) * t
      const level = levelOf(sim.discharge[i])
      const radius = radiusMax * (0.6 + 0.4 * level);
      (level > 0.6 ? high : low).push(a * x + b * y + c, d * x + e * y + f, radius)
    }
    // Gotas redondas: halo azul oscuro y núcleo celeste, visibles sobre relieve claro u oscuro.
    const disks = (list: number[], grow: number, color: string) => {
      ctx.fillStyle = color
      ctx.beginPath()
      for (let k = 0; k < list.length; k += 3) {
        ctx.moveTo(list[k] + list[k + 2] + grow, list[k + 1])
        ctx.arc(list[k], list[k + 1], list[k + 2] + grow, 0, Math.PI * 2)
      }
      ctx.fill()
    }
    ctx.globalAlpha = 0.85
    disks(low, ratio, 'rgba(8, 40, 95, 0.8)')
    disks(high, ratio, 'rgba(8, 40, 95, 0.8)')
    ctx.globalAlpha = 1
    disks(low, 0, 'rgb(150, 228, 255)')
    disks(high, 0, 'rgb(70, 175, 255)')
    ctx.globalAlpha = 1
    // Gotas de lluvia en pantalla mientras llueve (ilustrativas; densidad según la intensidad media).
    if (sim.time < sim.event.duration_min * 60) {
      const intensity = sim.event.precipitation_mm / sim.event.duration_min * 60
      const shown = Math.min(this.drops.length / 2, Math.round(80 + intensity * 6))
      ctx.strokeStyle = 'rgba(70, 110, 130, 0.35)'
      ctx.lineWidth = ratio
      ctx.beginPath()
      for (let k = 0; k < shown; k++) {
        this.drops[2 * k + 1] += dtReal * 1.6
        if (this.drops[2 * k + 1] > 1) { this.drops[2 * k + 1] -= 1; this.drops[2 * k] = Math.random() }
        const x = this.drops[2 * k] * this.canvas.width, y = this.drops[2 * k + 1] * this.canvas.height
        ctx.moveTo(x, y)
        ctx.lineTo(x - 2 * ratio, y + 12 * ratio)
      }
      ctx.stroke()
    }
  }
  remove() {
    this.map.off('move zoom resize', this.fit)
    this.canvas.remove()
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
  const layer = useRef<{ overlay: L.ImageOverlay; canvas: HTMLCanvasElement; context: CanvasRenderingContext2D; pixels: ImageData; shown: Float32Array } | null>(null)
  const particles = useRef<FlowParticles | null>(null)
  const fitted = useRef(false)

  const rainMm = Math.min(500, Math.max(0.1, precipitation || 0))
  const durationMin = Math.min(1440, Math.max(5, duration || 0))
  const clamped = rainMm !== precipitation || durationMin !== duration

  const redraw = (blend = 1) => {
    const current = layer.current
    if (!current || !sim.current) return
    paint(sim.current, current.pixels, current.shown, blend)
    current.context.putImageData(current.pixels, 0, 0)
  }
  const report = () => {
    const s = sim.current
    if (!s) return
    setStatus({
      time: s.time, rain: s.rainDepth, outlet: s.discharge[s.event.outlet_index],
      peak: s.hydrograph.reduce((max, [, q]) => Math.max(max, q), 0),
      hydrograph: s.hydrograph.slice(),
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
        grid.current ??= await loadSimGrid('cabecera', controller.signal)
        setBusy('Calculando el exceso de lluvia (SCS-CN)…')
        const parameters = new URLSearchParams({ precipitacion_mm: String(rainMm), duracion_min: String(durationMin), humedad: moisture, dominio: 'cabecera' })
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
          layer.current = { overlay, canvas, context, pixels: context.createImageData(g.columns, g.rows), shown: new Float32Array(g.columns * g.rows) }
        }
        if (!fitted.current) {
          // Tras el encuadre general del mapa, se acerca a la cabecera simulada.
          const bounds = layer.current.overlay.getBounds()
          window.setTimeout(() => map.flyToBounds(bounds, { padding: [8, 8], duration: 0.8 }), 250)
          fitted.current = true
        }
        sim.current = new RunoffSim(grid.current, rain)
        layer.current.shown.fill(0)
        particles.current?.remove()
        particles.current = new FlowParticles(map, grid.current, geo.current!, rain)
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
        redraw(Math.min(1, dt * 6))
        particles.current?.draw(s, dt, speed, true)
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
    particles.current?.remove()
    particles.current = null
    sim.current = null
    fitted.current = false
    setEvent(null)
    setStatus(null)
    setBusy('')
  }, [active])

  useEffect(() => () => { layer.current?.overlay.remove(); particles.current?.remove() }, [])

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
      {status && <div className="live-hg-wrap">
        <small>Hidrograma en la salida · t = {numbers.format(t / 60)} min · pico {fixed2.format(status.peak)} m³/s</small>
        <LiveHydrograph points={status.hydrograph} duration={event.duration_min} end={event.duration_min + 75} now={t / 60} />
      </div>}
      <details className="map-rain-notes"><summary>Qué se está viendo y supuestos</summary>
        <p>Las partículas celestes de borde oscuro viajan celda a celda por la red D8 a la velocidad TR-55 de cada celda (acelerada por el factor de velocidad elegido) y aparecen donde hay caudal; las gotas marcan que está lloviendo. Ambas son ilustrativas.</p>
        <p>El color azul es el caudal que pasa por cada celda de 8 m de la cabecera urbana: la lluvia que no se infiltra (exceso SCS-CN por tipo de cobertura) se mueve celda a celda siguiendo la pendiente (D8) con velocidades TR-55, y se concentra en calles y quebradas hasta el río. No es una mancha de inundación ni una profundidad de agua: no hay modelo hidráulico 2D.</p>
        <p>Cambian la simulación: la precipitación acumulada, la duración y la humedad previa del panel Parámetros.{method === 'rational' ? ' El método racional y su coeficiente C no se usan aquí: el reparto de lluvia en escorrentía sale de la curva número (CN) de cada cobertura.' : ' El CN no es el del panel: cada celda usa el CN de su cobertura.'}</p>
        <ul>{event.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
      </details>
    </>}
  </div>
}
