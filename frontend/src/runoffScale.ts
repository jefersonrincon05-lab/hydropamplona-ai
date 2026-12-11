/** Escala cromática de la escorrentía del visor 3D, idéntica a la del backend (simulation.runoff_scale).
 *
 * Variable: caudal de tránsito por celda (m³/s) del modelo conceptual de depósitos lineales sobre D8.
 * Normalización logarítmica entre un mínimo fijo (10⁻⁴ m³/s) y un máximo por evento (caudal de equilibrio
 * de la celda con mayor área contribuyente) o fijo (10 m³/s). El máximo se fija al iniciar el evento y no
 * cambia mientras corre, para que los colores sean comparables en el tiempo.
 */

export const RUNOFF_RAMP = ['#D5F3FF', '#9ADCF5', '#4DB7E5', '#238CC7', '#125A96', '#062C54'] as const

export interface RunoffClass { clase: string; desde: number; hasta: number; color: string }

export interface RunoffScale {
  variable: string
  unidad: string
  normalizacion: string
  modo: 'auto' | 'fija'
  minimo: number
  maximo: number
  colores: string[]
  clases: RunoffClass[]
  criterio_maximo: string
}

const RGB = RUNOFF_RAMP.map((hex) => [1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16) / 255) as [number, number, number])

/** Posición normalizada 0–1 en escala logarítmica; negativa si el valor está por debajo del mínimo. */
export function scalePosition(value: number, scale: Pick<RunoffScale, 'minimo' | 'maximo'>): number {
  if (!(value >= scale.minimo)) return -1
  const low = Math.log10(scale.minimo)
  return Math.min(1, (Math.log10(value) - low) / (Math.log10(scale.maximo) - low))
}

/** Color continuo (interpolación lineal entre los seis colores de la rampa), en RGB 0–1. */
export function rampColor(t: number, out: [number, number, number] = [0, 0, 0]): [number, number, number] {
  const x = Math.min(1, Math.max(0, t)) * (RGB.length - 1)
  const k = Math.min(RGB.length - 2, Math.floor(x))
  const w = x - k
  for (let c = 0; c < 3; c++) out[c] = RGB[k][c] * (1 - w) + RGB[k + 1][c] * w
  return out
}

export function classOf(value: number, scale: RunoffScale): RunoffClass | null {
  if (!(value >= scale.minimo)) return null
  return scale.clases.find((item) => value < item.hasta) ?? scale.clases[scale.clases.length - 1]
}

export function cssGradient(direction = '90deg') {
  return `linear-gradient(${direction}, ${RUNOFF_RAMP.join(', ')})`
}

export async function fetchRunoffScale(precipitation: number, duration: number, moisture: string, mode: 'auto' | 'fija',
  domain: 'zona' | 'cabecera' = 'zona', signal?: AbortSignal): Promise<RunoffScale> {
  const parameters = new URLSearchParams({ precipitacion_mm: String(precipitation), duracion_min: String(duration), humedad: moisture, modo: mode, dominio: domain })
  const response = await fetch(`/api/simulacion/escala?${parameters}`, { signal })
  const body = await response.json()
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Código ${response.status}`)
  return body as RunoffScale
}

export function formatDischarge(q: number) {
  if (!Number.isFinite(q)) return '—'
  if (q === 0) return '0'
  if (q < 0.001) return q.toExponential(1).replace('.', ',')
  return q.toLocaleString('es-CO', { maximumFractionDigits: q < 1 ? 4 : q < 100 ? 2 : 0 })
}
