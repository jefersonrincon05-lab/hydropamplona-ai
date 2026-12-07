/** Partículas que recorren tramos D8 encadenados (celda → celda receptora).
 *
 * Cada tramo une el centro de una celda con el de su receptora; el tramo siguiente es el que
 * empieza donde termina el actual. Las partículas avanzan a un ritmo constante en longitudes de
 * tramo por segundo: el movimiento muestra el sentido del drenaje y cómo convergen los tramos,
 * pero su rapidez es ilustrativa (no es velocidad de flujo ni profundidad).
 */

export interface FlowChain {
  ax: Float64Array
  ay: Float64Array
  bx: Float64Array
  by: Float64Array
  length: Float64Array
  next: Int32Array
  median: number
  /** Tramos que drenan a través de cada tramo (incluido él): aproxima el área aportante en celdas. */
  accumulation: Float64Array
  maxAccumulation: number
}

/** `segments` es una lista plana [x1, y1, x2, y2, …]; `precision` redondea para unir extremos. */
export function chainSegments(segments: ArrayLike<number>, precision: number): FlowChain {
  const n = Math.floor(segments.length / 4)
  const ax = new Float64Array(n), ay = new Float64Array(n), bx = new Float64Array(n), by = new Float64Array(n)
  const length = new Float64Array(n)
  const key = (x: number, y: number) => `${Math.round(x / precision)},${Math.round(y / precision)}`
  const starts = new Map<string, number>()
  for (let i = 0; i < n; i++) {
    ax[i] = segments[4 * i]; ay[i] = segments[4 * i + 1]; bx[i] = segments[4 * i + 2]; by[i] = segments[4 * i + 3]
    length[i] = Math.hypot(bx[i] - ax[i], by[i] - ay[i]) || precision
    starts.set(key(ax[i], ay[i]), i)
  }
  const next = new Int32Array(n)
  for (let i = 0; i < n; i++) next[i] = starts.get(key(bx[i], by[i])) ?? -1
  const sorted = Array.from(length).sort((a, b) => a - b)
  // Acumulación aguas abajo en orden topológico (Kahn): cada tramo suma los que le entregan.
  const accumulation = new Float64Array(n).fill(1)
  const indegree = new Int32Array(n)
  for (let i = 0; i < n; i++) if (next[i] >= 0) indegree[next[i]]++
  const queue: number[] = []
  for (let i = 0; i < n; i++) if (indegree[i] === 0) queue.push(i)
  for (let head = 0; head < queue.length; head++) {
    const i = queue[head], j = next[i]
    if (j < 0) continue
    accumulation[j] += accumulation[i]
    if (--indegree[j] === 0) queue.push(j)
  }
  let maxAccumulation = 1
  for (let i = 0; i < n; i++) maxAccumulation = Math.max(maxAccumulation, accumulation[i])
  return { ax, ay, bx, by, length, next, median: sorted[Math.floor(n / 2)] || precision, accumulation, maxAccumulation }
}

export class FlowWalkers {
  readonly segment: Int32Array
  readonly progress: Float32Array
  /** 1 cuando la partícula acaba de renacer (el visor reinicia su estela). */
  readonly born: Uint8Array
  private age: Float32Array

  constructor(readonly chain: FlowChain, readonly count: number, readonly segmentsPerSecond = 4, readonly maxAge = 12) {
    this.segment = new Int32Array(count)
    this.progress = new Float32Array(count)
    this.age = new Float32Array(count)
    this.born = new Uint8Array(count)
    for (let p = 0; p < count; p++) this.respawn(p, Math.random() * maxAge)
  }

  private respawn(p: number, age = 0) {
    this.segment[p] = Math.floor(Math.random() * this.chain.length.length)
    this.progress[p] = Math.random()
    this.age[p] = age
    this.born[p] = 1
  }

  /** Avanza `dt` segundos; al llegar al final de la red o envejecer, la partícula renace. */
  step(dt: number, speed = 1) {
    const { length, next, median } = this.chain
    const advance = this.segmentsPerSecond * speed * median * Math.min(dt, 0.1)
    for (let p = 0; p < this.count; p++) {
      this.age[p] += dt
      let s = this.segment[p]
      let t = this.progress[p] + advance / length[s]
      while (t >= 1) {
        const following = next[s]
        if (following < 0) break
        t = (t - 1) * length[s] / length[following]
        s = following
      }
      if ((t >= 1 && next[s] < 0) || this.age[p] > this.maxAge) { this.respawn(p); continue }
      this.segment[p] = s
      this.progress[p] = t
    }
  }

  /** Acumulación normalizada (0–1, escala logarítmica) del tramo donde está la partícula. */
  strength(p: number) {
    const c = this.chain
    return Math.log(c.accumulation[this.segment[p]]) / Math.log(c.maxAccumulation + 1)
  }

  position(p: number): [number, number] {
    const s = this.segment[p], t = this.progress[p], c = this.chain
    return [c.ax[s] + (c.bx[s] - c.ax[s]) * t, c.ay[s] + (c.by[s] - c.ay[s]) * t]
  }
}
