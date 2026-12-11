/** Tránsito de la escorrentía por depósitos lineales en cascada sobre la red D8 de la malla
 * (zona completa a 30 m o cabecera a 8 m).
 *
 * Cada celda almacena el volumen que recibe (exceso SCS-CN propio + caudal de las celdas que
 * drenan hacia ella) y entrega en cada paso la fracción f = V·Δt/L a su celda receptora, con V la
 * velocidad TR-55 de la celda y L la distancia D8. Es un esquema explícito aguas arriba: el tiempo
 * medio de viaje por celda es L/V; tiene difusión numérica. Δt se elige para que f ≤ 1.
 * El exceso de lluvia por CN y por instante lo calcula el servidor con el módulo SCS-CN.
 * No es un modelo hidráulico: no hay profundidades, remanso ni desbordamiento.
 */

export interface RainEvent {
  precipitation_mm: number
  duration_min: number
  moisture: string
  times_min: number[]
  cumulative_rain_mm: number[]
  cn_values: number[]
  cumulative_runoff_mm: number[][]
  grid: { rows: number; columns: number; cell_m: number; origin_local: [number, number]; drain_min?: number; dominio?: SimDomain }
  outlet_index: number
  summary: { area_km2: number; rain_volume_m3: number; runoff_volume_m3: number; runoff_coefficient: number; mean_cn: number; impervious_pct: number }
  cover_cn: { clase: number; cn: number; impermeable: boolean; descripcion: string }[]
  assumptions: string[]
  method: string
}

export type SimDomain = 'zona' | 'cabecera'

export interface SimGrid {
  rows: number
  columns: number
  downstream: Int32Array
  cn: Uint8Array
  velocity: Float32Array
  impervious: Uint8Array
  /** Celdas aguas arriba de cada celda (incluida), para dibujar la red de drenaje. */
  accumulation: Float32Array | null
}

export async function loadSimGrid(domain: SimDomain = 'zona', signal?: AbortSignal): Promise<SimGrid> {
  const response = await fetch(`/api/simulacion/malla?dominio=${domain}`, { signal })
  if (!response.ok) throw new Error(`No se pudo cargar la malla de simulación (${response.status}).`)
  const rows = Number(response.headers.get('X-Filas'))
  const columns = Number(response.headers.get('X-Columnas'))
  const buffer = await response.arrayBuffer()
  const n = rows * columns
  const view = new DataView(buffer)
  const downstream = new Int32Array(n)
  for (let i = 0; i < n; i++) downstream[i] = view.getInt32(i * 4, true)
  const cn = new Uint8Array(buffer, 4 * n, n).slice()
  const velocity = new Float32Array(n)
  for (let i = 0; i < n; i++) velocity[i] = view.getUint16(5 * n + i * 2, true) / 100
  const impervious = new Uint8Array(buffer, 7 * n, n).slice()
  let accumulation: Float32Array | null = null
  if (buffer.byteLength >= 12 * n) {
    accumulation = new Float32Array(n)
    for (let i = 0; i < n; i++) accumulation[i] = view.getFloat32(8 * n + i * 4, true)
  }
  return { rows, columns, downstream, cn, velocity, impervious, accumulation }
}

export class RunoffSim {
  readonly dt: number
  time = 0 // s
  storage: Float32Array
  discharge: Float32Array
  peak: Float32Array
  hydrograph: [number, number][] = []
  exported = 0 // m³ que salieron por los bordes o la salida
  generated = 0 // m³ de exceso generado
  private inflow: Float32Array
  private next: Float32Array
  private fraction: Float32Array
  private cnIndex: Int16Array
  private cells: Int32Array
  readonly cellArea: number

  constructor(readonly grid: SimGrid, readonly event: RainEvent) {
    const n = grid.rows * grid.columns
    const cell = event.grid.cell_m
    this.cellArea = cell * cell
    this.storage = new Float32Array(n)
    this.discharge = new Float32Array(n)
    this.peak = new Float32Array(n)
    this.inflow = new Float32Array(n)
    this.next = new Float32Array(n)
    this.fraction = new Float32Array(n)
    this.cnIndex = new Int16Array(n).fill(-1)
    const lookup = new Map(event.cn_values.map((value, index) => [value, index]))
    const active: number[] = []
    let minResidence = Infinity
    for (let i = 0; i < n; i++) {
      if (!grid.cn[i]) continue
      active.push(i)
      this.cnIndex[i] = lookup.get(grid.cn[i]) ?? -1
      const target = grid.downstream[i]
      const diagonal = target >= 0 && (Math.floor(i / grid.columns) !== Math.floor(target / grid.columns)) && (i % grid.columns !== target % grid.columns)
      const length = diagonal ? cell * Math.SQRT2 : cell
      const residence = length / Math.max(0.05, grid.velocity[i])
      minResidence = Math.min(minResidence, residence)
      this.fraction[i] = 1 / residence // se multiplica por Δt abajo
    }
    this.cells = Int32Array.from(active)
    // Paso máximo 5 s en celdas de 8 m, proporcional al tamaño de celda; nunca mayor que el menor L/V (f ≤ 1).
    this.dt = Math.max(0.5, Math.min(5 * cell / 8, minResidence))
    for (const i of this.cells) this.fraction[i] = Math.min(1, this.fraction[i] * this.dt)
  }

  /** Exceso acumulado (mm) de cada CN en el instante t (s), por interpolación lineal de la tabla. */
  private excessAt(t: number): Float64Array {
    const { times_min: times, cumulative_runoff_mm: table, cn_values: values } = this.event
    const minutes = t / 60
    const out = new Float64Array(values.length)
    if (minutes >= times[times.length - 1]) { out.set(table[table.length - 1]); return out }
    let k = 0
    while (k < times.length - 2 && times[k + 1] < minutes) k++
    const w = (minutes - times[k]) / (times[k + 1] - times[k])
    for (let c = 0; c < values.length; c++) out[c] = table[k][c] * (1 - w) + table[k + 1][c] * w
    return out
  }

  get rainDepth() {
    return this.event.precipitation_mm * Math.min(1, this.time / 60 / this.event.duration_min)
  }

  step(count = 1) {
    const { downstream } = this.grid
    for (let s = 0; s < count; s++) {
      const before = this.excessAt(this.time)
      const after = this.excessAt(this.time + this.dt)
      const increment = new Float64Array(before.length)
      for (let c = 0; c < before.length; c++) increment[c] = ((after[c] - before[c]) / 1000) * this.cellArea
      this.next.fill(0)
      for (const i of this.cells) {
        const k = this.cnIndex[i]
        const local = k >= 0 ? increment[k] : 0
        this.generated += local
        const volume = this.storage[i] + this.inflow[i] + local
        const out = volume * this.fraction[i]
        this.storage[i] = volume - out
        const q = out / this.dt
        this.discharge[i] = q
        if (q > this.peak[i]) this.peak[i] = q
        const target = downstream[i]
        if (target >= 0 && this.grid.cn[target]) this.next[target] += out
        else this.exported += out
      }
      const swap = this.inflow
      this.inflow = this.next
      this.next = swap
      this.time += this.dt
    }
    this.hydrograph.push([this.time / 60, this.discharge[this.event.outlet_index]])
  }

  /** Volumen aún en tránsito (m³), para el balance. */
  get inTransit() {
    let total = 0
    for (const i of this.cells) total += this.storage[i] + this.inflow[i]
    return total
  }

  /** Tiempo de simulación sugerido: duración de la lluvia más el vaciado de la red. */
  get suggestedEnd() {
    return (this.event.duration_min + (this.event.grid.drain_min ?? 75)) * 60
  }
}
