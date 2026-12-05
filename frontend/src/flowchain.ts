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
  return { ax, ay, bx, by, length, next, median: sorted[Math.floor(n / 2)] || precision }
}

export class FlowWalkers {
  readonly segment: Int32Array
  readonly progress: Float32Array
  private age: Float32Array

  constructor(readonly chain: FlowChain, readonly count: number, readonly segmentsPerSecond = 4, readonly maxAge = 12) {
    this.segment = new Int32Array(count)
    this.progress = new Float32Array(count)
    this.age = new Float32Array(count)
    for (let p = 0; p < count; p++) this.respawn(p, Math.random() * maxAge)
  }

  private respawn(p: number, age = 0) {
    this.segment[p] = Math.floor(Math.random() * this.chain.length.length)
    this.progress[p] = Math.random()
    this.age[p] = age
  }

  /** Avanza `dt` segundos; al llegar al final de la red o envejecer, la partícula renace. */
  step(dt: number) {
    const { length, next, median } = this.chain
    const advance = this.segmentsPerSecond * median * Math.min(dt, 0.1)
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

  position(p: number): [number, number] {
    const s = this.segment[p], t = this.progress[p], c = this.chain
    return [c.ax[s] + (c.bx[s] - c.ax[s]) * t, c.ay[s] + (c.by[s] - c.ay[s]) * t]
  }
}
