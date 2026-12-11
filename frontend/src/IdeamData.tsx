/** Lluvia observada del IDEAM (datos.gov.co, s54a-sgyg, CC BY-SA 4.0): eventos, cobertura e IDF indicativa. */
import { useEffect, useState } from 'react'
import type { RainData } from './types'

const n1 = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const n0 = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })
const MONTHS = ['E', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D']

export interface IdeamIdf {
  metodo: string
  anios: number
  intensidades_mm_h: Record<string, Record<string, number>>
  ajuste: { k: number; m: number; c: number; n: number; r2: number; rmse_log: number }
  advertencia: string
}

export interface IdeamStation {
  codigo: string; nombre: string; municipio: string; lat: number; lon: number
  anios_con_registro: Record<string, number>
  anios_completos: number[]
  registros_descartados: { picos_y_rafagas_aisladas: number; dias_sensor_atascado: number; ejemplos_dias_atascados: string[] }
  total_anual_mm: Record<string, number>
  precipitacion_media_anual_mm: number | null
  climatologia_mensual_mm: (number | null)[]
  max_diario_mm: [number, string] | null
  idf?: IdeamIdf
}

export interface IdeamEvent {
  fecha: string; universidad_mm: number; otras_estaciones_mm: Record<string, number>
  inicio: string; fin: string; max_10min_mm: number
}

export interface IdeamSummary {
  fuente: string; descargado: string
  control_de_calidad: Record<string, string>
  estaciones: IdeamStation[]
  eventos_universidad: IdeamEvent[]
}

let cache: Promise<IdeamSummary | null> | null = null

export function useIdeam() {
  const [data, setData] = useState<IdeamSummary | null>(null)
  useEffect(() => {
    cache ??= fetch('/api/ideam').then((response) => response.ok ? response.json() : null).catch(() => null)
    let alive = true
    void cache.then((value) => { if (alive) setData(value) })
    return () => { alive = false }
  }, [])
  return data
}

export const IDEAM_CITATION = 'IDEAM. Precipitación (registros de 10 min), conjunto s54a-sgyg, datos.gov.co. Licencia CC BY-SA 4.0. Consultado en diciembre de 2026.'

/** Hietograma observado de 10 min del día del evento. */
export function ObservedHyetograph({ data }: { data: RainData }) {
  const series = data.hietograma_10min ?? []
  if (!series.length) return null
  const toMin = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5))
  const start = toMin(series[0][0])
  const end = toMin(series.at(-1)![0]) + 10
  const span = Math.max(60, end - start)
  const top = Math.max(1, ...series.map(([, v]) => v))
  const total = series.reduce((sum, [, v]) => sum + v, 0)
  const width = 640, height = 170, left = 36, bottom = 24
  const x = (minutes: number) => left + (minutes - start) / span * (width - left - 8)
  const y = (mm: number) => (height - bottom) - mm / top * (height - bottom - 10)
  const ticks = Array.from({ length: 7 }, (_, k) => start + span * k / 6)
  return <figure className="observed-hyeto">
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Hietograma observado del ${data.fecha}: ${n1.format(total)} mm entre ${data.inicio} y ${data.fin}`}>
      <line x1={left} x2={width - 8} y1={height - bottom} y2={height - bottom} className="axis" />
      {[0, 0.5, 1].map((f) => <g key={f}><line x1={left} x2={width - 8} y1={y(top * f)} y2={y(top * f)} className="grid" />
        <text x={left - 4} y={y(top * f) + 3} textAnchor="end">{n1.format(top * f)}</text></g>)}
      {series.map(([hhmm, v]) => <rect key={hhmm} x={x(toMin(hhmm))} y={y(v)} width={Math.max(1.5, x(toMin(hhmm) + 10) - x(toMin(hhmm)) - 0.6)} height={(height - bottom) - y(v)} className="bar"><title>{`${hhmm} · ${n1.format(v)} mm`}</title></rect>)}
      {ticks.map((t) => <text key={t} x={x(t)} y={height - 8} textAnchor="middle">{`${String(Math.floor(t / 60)).padStart(2, '0')}:${String(Math.round(t % 60)).padStart(2, '0')}`}</text>)}
    </svg>
    <figcaption>Universidad de Pamplona [0016015120] · {data.fecha} · <b>{n1.format(total)} mm</b> entre {data.inicio} y {data.fin} · máximo {n1.format(data.max_10min_mm ?? top)} mm en 10 min ({n1.format((data.max_10min_mm ?? top) * 6)} mm/h). Eje vertical en mm por intervalo de 10 min.</figcaption>
  </figure>
}

/** Selector de los días más lluviosos registrados en la estación Universidad de Pamplona. */
export function IdeamEventPicker({ busy, current, onLoad }: { busy: boolean; current?: string; onLoad: (fecha: string) => void }) {
  const data = useIdeam()
  const [choice, setChoice] = useState('')
  if (!data?.eventos_universidad.length) return null
  const value = choice || current || [...data.eventos_universidad].sort((a, b) => Object.keys(b.otras_estaciones_mm).length - Object.keys(a.otras_estaciones_mm).length || b.universidad_mm - a.universidad_mm)[0].fecha
  return <div className="ideam-picker">
    <label className="select-field">Evento observado IDEAM (días de mayor lluvia, Universidad de Pamplona)
      <select disabled={busy} value={value} onChange={(event) => setChoice(event.target.value)}>
        {data.eventos_universidad.map((event) => <option key={event.fecha} value={event.fecha}>
          {event.fecha} · {n1.format(event.universidad_mm)} mm · {Object.keys(event.otras_estaciones_mm).length + 1} estaciones</option>)}
      </select>
    </label>
    <button type="button" className="button button-primary" disabled={busy} onClick={() => onLoad(value)}>Cargar evento real</button>
  </div>
}

/** Cobertura y estadística de las estaciones IDEAM descargadas. */
export function IdeamStations({ compact }: { compact?: boolean }) {
  const data = useIdeam()
  if (!data) return null
  const main = data.estaciones.find((s) => s.codigo === '0016015120')
  const clim = main?.climatologia_mensual_mm ?? []
  const top = Math.max(1, ...clim.map((v) => v ?? 0))
  const years = [...new Set(data.estaciones.flatMap((s) => Object.keys(s.anios_con_registro)))].sort()
  return <section className="card ideam-card">
    <div className="climate-head"><h2>Lluvia observada · estaciones automáticas IDEAM</h2><span className="climate-tag">Registros de 5 y 10 min · CC BY-SA 4.0</span></div>
    <div className="ideam-body">
      {main && clim.some((v) => v != null) && <figure>
        <svg viewBox="0 0 240 110" role="img" aria-label={`Precipitación media mensual en Universidad de Pamplona: ${main.precipitacion_media_anual_mm} mm al año`}>
          {clim.map((value, index) => {
            const h = ((value ?? 0) / top) * 86
            return <g key={index}><rect x={4 + index * 19.5} y={92 - h} width={14} height={h} rx={2} className="climate-bar ideam-bar"><title>{`${value ?? '—'} mm`}</title></rect>
              <text x={11 + index * 19.5} y={106} textAnchor="middle">{MONTHS[index]}</text></g>
          })}
        </svg>
        <figcaption>Universidad de Pamplona · media de {main.anios_completos.length} años completos ({main.anios_completos.join(', ')}) · <b>{main.precipitacion_media_anual_mm != null ? `${n0.format(main.precipitacion_media_anual_mm)} mm/año` : '—'}</b></figcaption>
      </figure>}
      <div className="table-wrap"><table className="ideam-table">
        <thead><tr><th>Estación</th><th>Municipio</th><th>Años completos</th><th>Media anual</th><th>Máx. diario</th>{!compact && <th>Días descartados</th>}</tr></thead>
        <tbody>{data.estaciones.map((s) => <tr key={s.codigo}>
          <td>{s.nombre} <small>[{s.codigo}]</small></td><td>{s.municipio}</td>
          <td>{s.anios_completos.length ? `${s.anios_completos.length} (${s.anios_completos.length > 1 ? `${s.anios_completos[0]}–${s.anios_completos.at(-1)}` : s.anios_completos[0]})` : 'ninguno'}</td>
          <td>{s.precipitacion_media_anual_mm != null ? `${n0.format(s.precipitacion_media_anual_mm)} mm` : '—'}</td>
          <td>{s.max_diario_mm ? `${n1.format(s.max_diario_mm[0])} mm · ${s.max_diario_mm[1]}` : '—'}</td>
          {!compact && <td>{s.registros_descartados.dias_sensor_atascado}</td>}
        </tr>)}</tbody>
      </table></div>
      {!compact && <details className="calculation-detail"><summary>Cobertura anual de registros (% de los 52 560 intervalos de 10 min)</summary>
        <div className="table-wrap"><table className="ideam-table coverage">
          <thead><tr><th>Estación</th>{years.map((y) => <th key={y}>{y.slice(2)}</th>)}</tr></thead>
          <tbody>{data.estaciones.map((s) => <tr key={s.codigo}><td>{s.nombre}</td>{years.map((y) => {
            const pct = s.anios_con_registro[y]
            const done = s.anios_completos.includes(Number(y))
            return <td key={y} className={done ? 'full' : pct ? 'partial' : 'empty'} title={pct != null ? `${n1.format(pct)} %` : 'sin datos'}>{pct != null ? n0.format(pct) : '·'}</td>
          })}</tr>)}</tbody>
        </table></div>
      </details>}
    </div>
    <p className="climate-note">Control de calidad: {Object.values(data.control_de_calidad).join(' ')} Fuente: {IDEAM_CITATION}</p>
  </section>
}

/** IDF ajustada a la serie de la Universidad de Pamplona (indicativa). */
export function useIdeamIdf() {
  const data = useIdeam()
  return data?.estaciones.find((s) => s.codigo === '0016015120')?.idf ?? null
}
