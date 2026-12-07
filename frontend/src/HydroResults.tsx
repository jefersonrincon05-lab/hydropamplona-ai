/** Salidas hidrológicas: indicadores, reparto de la lluvia, hidrograma y comparación de métodos.
 *
 * Todo se dibuja con los valores que devuelve /api/runoff (motor científico de Codex). El
 * hidrograma triangular usa Qp y tp del método SCS-CN; la base tb = 2,67·tp es la forma que
 * implica el factor de pico 484 (0,208 en SI) que emplea el motor, de modo que el área del
 * triángulo reproduce el volumen calculado. Cuando el servidor entrega el hidrograma de crecida
 * (/api/hidrograma: hietograma + exceso SCS-CN + HU adimensional NRCS), se muestra ese en su lugar.
 */
import { AlertTriangle, CloudRain, Droplets, Gauge, Waves } from 'lucide-react'
import { AnimatedNumber } from './fields'
import { FloodHydrograph, FloodStats } from './FloodPanel'
import type { FloodResult, Method, Runoff, RunoffInput } from './types'

const n0 = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })
const n1 = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 1 })
const n2 = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const methodName: Record<Method, string> = { rational: 'Racional', scs_cn: 'SCS-CN' }
const OLYMPIC_POOL_M3 = 2500

function Ring({ fraction }: { fraction: number }) {
  const r = 15
  const c = 2 * Math.PI * r
  const f = Math.max(0, Math.min(1, fraction))
  return <svg className="ring" viewBox="0 0 40 40" aria-hidden="true">
    <circle cx="20" cy="20" r={r} className="ring-track" />
    <circle cx="20" cy="20" r={r} className="ring-value" strokeDasharray={`${c * f} ${c}`} transform="rotate(-90 20 20)" />
  </svg>
}

export function KpiStrip({ input, result, method, busy }: { input: RunoffInput; result: Runoff | null; method: Method; busy?: boolean }) {
  const value = result?.[method]
  const ratio = value && input.precipitation_mm > 0 ? value.runoff_mm / input.precipitation_mm : 0
  const peak = value?.peak_m3_s ?? null
  const areaHa = input.area_km2 * 100
  const pools = value ? value.volume_m3 / OLYMPIC_POOL_M3 : 0
  return <div className={`kpi-grid${busy ? ' is-busy' : ''}`} aria-live="polite">
    <article className="card kpi kpi-rain">
      <div className="kpi-top"><span className="kpi-icon"><CloudRain size={18} /></span><h2>Precipitación</h2></div>
      <div className="kpi-value"><AnimatedNumber value={input.precipitation_mm} digits={1} /><span>mm</span></div>
      <p>{n1.format(input.intensity_mm_h)} mm/h durante {n0.format(input.duration_minutes)} min</p>
    </article>
    <article className="card kpi kpi-runoff">
      <div className="kpi-top"><span className="kpi-icon"><Droplets size={18} /></span><h2>Escorrentía directa</h2></div>
      <div className="kpi-row">
        <div className="kpi-value"><AnimatedNumber value={value?.runoff_mm} digits={2} /><span>mm</span></div>
        <Ring fraction={ratio} />
      </div>
      <p><b>{n0.format(ratio * 100)} %</b> de la lluvia escurre · {methodName[method]}</p>
    </article>
    <article className="card kpi kpi-peak">
      <div className="kpi-top"><span className="kpi-icon"><Gauge size={18} /></span><h2>Caudal pico</h2></div>
      <div className="kpi-value"><AnimatedNumber value={peak} digits={2} /><span>m³/s</span></div>
      <p>{peak == null ? 'Requiere duración y Tc' : <>{n0.format(peak * 1000)} L/s · {n1.format(areaHa > 0 ? peak * 1000 / areaHa : 0)} L/s·ha</>}</p>
    </article>
    <article className="card kpi kpi-volume">
      <div className="kpi-top"><span className="kpi-icon"><Waves size={18} /></span><h2>Volumen escurrido</h2></div>
      <div className="kpi-value"><AnimatedNumber value={value?.volume_m3} digits={0} /><span>m³</span></div>
      <p>≈ {n1.format(pools)} piscinas olímpicas · {n2.format(input.area_km2)} km²</p>
    </article>
  </div>
}

function Partition({ label, rain, runoff, active }: { label: string; rain: number; runoff: number; active: boolean }) {
  const share = rain > 0 ? Math.max(0, Math.min(1, runoff / rain)) : 0
  return <div className={`partition${active ? ' active' : ''}`}>
    <div className="partition-head"><b>{label}</b><span>{n1.format(runoff)} mm escurren · {n1.format(Math.max(0, rain - runoff))} mm se pierden</span></div>
    <div className="partition-bar" role="img" aria-label={`${label}: ${n0.format(share * 100)} % escurre`}>
      <i className="p-runoff" style={{ width: `${share * 100}%` }}>{share > 0.12 && `${n0.format(share * 100)} %`}</i>
      <i className="p-loss" style={{ width: `${(1 - share) * 100}%` }}>{1 - share > 0.12 && `${n0.format((1 - share) * 100)} %`}</i>
    </div>
  </div>
}

function Hydrograph({ input, result, method }: { input: RunoffInput; result: Runoff; method: Method }) {
  const scs = result.scs_cn
  const tpH = typeof scs.unit_hydrograph_peak_time_h === 'number' ? scs.unit_hydrograph_peak_time_h : null
  const qScs = scs.peak_m3_s ?? 0
  const qRat = result.rational.peak_m3_s ?? 0
  if (tpH == null || tpH <= 0) return <p className="muted">El hidrograma requiere la duración y el tiempo de concentración.</p>
  const tp = tpH * 60
  const tb = 2.67 * tp
  const tc = input.concentration_minutes
  const width = 640
  const height = 220
  const pad = { l: 46, r: 14, t: 28, b: 32 }
  const tMax = Math.max(tb, tc, input.duration_minutes) * 1.1
  const qMax = Math.max(qScs, qRat, 0.001) * 1.18
  const x = (t: number) => pad.l + (t / tMax) * (width - pad.l - pad.r)
  const y = (q: number) => height - pad.b - (q / qMax) * (height - pad.t - pad.b)
  const ticksT = Array.from({ length: 5 }, (_, k) => (tMax * k) / 4)
  const ticksQ = Array.from({ length: 4 }, (_, k) => (qMax * k) / 3)
  const triangle = `M${x(0)},${y(0)} L${x(tp)},${y(qScs)} L${x(tb)},${y(0)} Z`
  return <figure className="hydrograph">
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Hidrograma triangular SCS-CN: pico ${n2.format(qScs)} m³/s a los ${n0.format(tp)} min; pico racional ${n2.format(qRat)} m³/s`}>
      <defs>
        <linearGradient id="hg-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="var(--water-500)" stopOpacity=".55" />
          <stop offset="1" stopColor="var(--water-300)" stopOpacity=".08" />
        </linearGradient>
      </defs>
      {ticksQ.map((q) => <g key={q}><line className="grid" x1={pad.l} x2={width - pad.r} y1={y(q)} y2={y(q)} /><text className="tick" x={pad.l - 6} y={y(q) + 3} textAnchor="end">{n2.format(q)}</text></g>)}
      {ticksT.map((t) => <text key={t} className="tick" x={x(t)} y={height - pad.b + 14} textAnchor="middle">{n0.format(t)}</text>)}
      <rect className="hg-rain" x={x(0)} y={pad.t - 10} width={x(input.duration_minutes) - x(0)} height={6} rx="2" />
      <path d={triangle} fill="url(#hg-fill)" className={`hg-scs${method === 'scs_cn' ? ' active' : ''}`} />
      <line className={`hg-rational${method === 'rational' ? ' active' : ''}`} x1={x(0)} x2={x(tMax)} y1={y(qRat)} y2={y(qRat)} />
      <circle className="hg-rational-dot" cx={x(tc)} cy={y(qRat)} r="4" />
      <circle className="hg-scs-dot" cx={x(tp)} cy={y(qScs)} r="4" />
      <text className="hg-label" x={x(tp) + 6} y={y(qScs) - 6}>SCS-CN {n2.format(qScs)} m³/s · tp {n0.format(tp)} min</text>
      <text className="hg-label hg-label-r" x={Math.min(x(tc) + 6, width - 190)} y={y(qRat) - 6}>Racional {n2.format(qRat)} m³/s (t = Tc)</text>
      <line className="axis" x1={pad.l} x2={width - pad.r} y1={y(0)} y2={y(0)} />
      <line className="axis" x1={pad.l} x2={pad.l} y1={pad.t - 4} y2={y(0)} />
      <text className="axis-title" x={width - pad.r} y={height - 4} textAnchor="end">tiempo (min)</text>
      <text className="axis-title" x={pad.l - 4} y={11} textAnchor="end">Q (m³/s)</text>
    </svg>
    <figcaption>
      <span><i className="lg-rain" />Lluvia ({n0.format(input.duration_minutes)} min)</span>
      <span><i className="lg-scs" />Hidrograma triangular NRCS (tb = 2,67·tp)</span>
      <span><i className="lg-rat" />Pico racional: un solo valor, no un hidrograma</span>
    </figcaption>
  </figure>
}

export function HydroResponse({ input, result, method, flood }: { input: RunoffInput; result: Runoff | null; method: Method; flood?: FloodResult | null }) {
  if (!result) return <section className="card"><div className="panel-body"><div className="skeleton" style={{ height: 220 }} /></div></section>
  const rain = input.precipitation_mm
  const rows = (['rational', 'scs_cn'] as Method[]).map((key) => {
    const value = result[key]
    return {
      key, runoff: value.runoff_mm, losses: value.losses_mm, c: rain > 0 ? value.runoff_mm / rain : 0,
      peak: value.peak_m3_s, volume: value.volume_m3,
    }
  })
  const warnings = [...new Set([...(result.rational.warnings ?? []).map((w) => `Racional: ${w}`), ...(result.scs_cn.warnings ?? []).map((w) => `SCS-CN: ${w}`)])]
  return <section className="card hydro-response">
    <div className="card-heading">
      <div className="card-title"><span className="inline-icon"><Waves size={18} /></span><div><h2>Respuesta hidrológica</h2><p>Qué pasa con la lluvia y cómo llega a la salida</p></div></div>
      <span className="pill">Método activo · {methodName[method]}</span>
    </div>
    <div className="panel-body hydro-body">
      <div className="hydro-col">
        <h3 className="subhead">{flood ? 'Hietograma e hidrograma de crecida en la salida' : 'Hidrograma en la salida'}</h3>
        {flood ? <><FloodHydrograph data={flood} method={method} /><FloodStats data={flood} /></> : <Hydrograph input={input} result={result} method={method} />}
      </div>
      <div className="hydro-grid">
        <div className="hydro-col">
          <h3 className="subhead">Reparto de la lluvia ({n1.format(rain)} mm)</h3>
          <Partition label="Racional" rain={rain} runoff={result.rational.runoff_mm} active={method === 'rational'} />
          <Partition label="SCS-CN" rain={rain} runoff={result.scs_cn.runoff_mm} active={method === 'scs_cn'} />
          <div className="partition-legend"><span><i className="p-runoff" />Escorrentía directa</span><span><i className="p-loss" />Pérdidas (infiltración, retención)</span></div>
        </div>
        <div className="hydro-col">
          <h3 className="subhead">Comparación de métodos</h3>
          <table className="method-table">
            <thead><tr><th scope="col">Resultado</th><th scope="col">Racional</th><th scope="col">SCS-CN</th></tr></thead>
            <tbody>
              <tr><th scope="row">Lámina escurrida</th>{rows.map((r) => <td key={r.key}>{n2.format(r.runoff)} mm</td>)}</tr>
              <tr><th scope="row">Coef. equivalente Q/P</th>{rows.map((r) => <td key={r.key}>{n2.format(r.c)}</td>)}</tr>
              <tr><th scope="row">Caudal pico (fórmula)</th>{rows.map((r) => <td key={r.key}>{r.peak == null ? '—' : `${n2.format(r.peak)} m³/s`}</td>)}</tr>
              {flood && <tr><th scope="row">Caudal pico (hidrograma)</th><td>{n2.format(flood.rational.peak_m3_s)} m³/s</td><td>{n2.format(flood.flood.peak_m3_s)} m³/s</td></tr>}
              <tr><th scope="row">Volumen</th>{rows.map((r) => <td key={r.key}>{n0.format(r.volume)} m³</td>)}</tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
    {flood && <p className="hydro-note">El pico SCS-CN «fórmula» supone un único bloque de exceso de duración D (tp = D/2 + 0,6·Tc). El hidrograma convoluciona el exceso de cada intervalo Δt con el hidrograma unitario adimensional NRCS (NEH 630, cap. 16), por eso responde a cuándo cae la lluvia y suele dar un pico mayor. Ambos conservan el mismo volumen.</p>}
    {[...warnings, ...(flood?.flood.warnings ?? [])].length > 0 && <ul className="warnings">{(flood?.flood.warnings ?? []).map((w) => <li key={w}><AlertTriangle size={14} />{w}</li>)}{warnings.map((w) => <li key={w}><AlertTriangle size={14} />{w}</li>)}</ul>}
  </section>
}
