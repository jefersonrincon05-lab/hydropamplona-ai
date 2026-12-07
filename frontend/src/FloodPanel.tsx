/** Hidrología de crecidas: hietograma + hidrograma por convolución, estimador de Tc y tormenta IDF. */
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'
import { NumericField } from './fields'
import type { ConcentrationResult, DesignStormSettings, FloodResult } from './types'

const n0 = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })
const n1 = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 1 })
const n2 = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const n3 = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 3, maximumFractionDigits: 3 })

function niceMax(value: number) {
  if (value <= 0) return 1
  const power = 10 ** Math.floor(Math.log10(value))
  const scaled = value / power
  const step = scaled <= 1 ? 1 : scaled <= 2 ? 2 : scaled <= 2.5 ? 2.5 : scaled <= 5 ? 5 : 10
  return step * power
}

/** Curva suave (Catmull-Rom → Bézier) que no sobrepasa los valores extremos de forma notable. */
function smoothPath(points: [number, number][]) {
  if (points.length < 2) return ''
  let d = `M${points[0][0]},${points[0][1]}`
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[Math.max(0, i - 1)], p1 = points[i], p2 = points[i + 1], p3 = points[Math.min(points.length - 1, i + 2)]
    const c1x = p1[0] + (p2[0] - p0[0]) / 6, c1y = p1[1] + (p2[1] - p0[1]) / 6
    const c2x = p2[0] - (p3[0] - p1[0]) / 6, c2y = p2[1] - (p3[1] - p1[1]) / 6
    d += ` C${c1x},${Math.min(c1y, Math.max(p1[1], p2[1]))} ${c2x},${Math.min(c2y, Math.max(p1[1], p2[1]))} ${p2[0]},${p2[1]}`
  }
  return d
}

export function FloodHydrograph({ data, method }: { data: FloodResult; method: 'rational' | 'scs_cn' }) {
  const { flood, rational, dt_min: dt } = data
  const [hover, setHover] = useState<number | null>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const width = 720, height = 330
  const pad = { l: 54, r: 56, t: 12, b: 34 }
  const rainBand = 92
  const gap = 18
  const times = flood.times_min
  const tEnd = Math.max(times[times.length - 1] ?? 1, 1)
  const qMax = niceMax(Math.max(...flood.flow_m3_s, rational.peak_m3_s, 1e-6) * 1.08)
  const rMax = niceMax(Math.max(...flood.rain_mm, 1e-6))
  const x = (t: number) => pad.l + (t / tEnd) * (width - pad.l - pad.r)
  const qTop = pad.t + rainBand + gap
  const y = (q: number) => height - pad.b - (q / qMax) * (height - pad.b - qTop)
  const yr = (r: number) => pad.t + (r / rMax) * rainBand
  const points = useMemo(() => times.map((t, i) => [x(t), y(flood.flow_m3_s[i])] as [number, number]), [data])
  const line = smoothPath(points)
  const area = `${line} L${x(tEnd)},${y(0)} L${x(0)},${y(0)} Z`
  const peakIndex = flood.flow_m3_s.indexOf(flood.peak_m3_s)
  const ticksT = Array.from({ length: 7 }, (_, k) => (tEnd * k) / 6)
  const ticksQ = Array.from({ length: 5 }, (_, k) => (qMax * k) / 4)
  const key = `${flood.peak_m3_s.toFixed(4)}-${times.length}`

  function move(event: React.PointerEvent<SVGSVGElement>) {
    const box = svgRef.current?.getBoundingClientRect()
    if (!box) return
    const t = ((event.clientX - box.left) / box.width * width - pad.l) / (width - pad.l - pad.r) * tEnd
    if (t < 0 || t > tEnd) { setHover(null); return }
    setHover(Math.max(0, Math.min(times.length - 1, Math.round(t / dt))))
  }
  const h = hover
  const rainIndex = h != null && h > 0 ? h - 1 : null

  return <figure className="flood">
    <svg ref={svgRef} viewBox={`0 0 ${width} ${height}`} role="img" onPointerMove={move} onPointerLeave={() => setHover(null)}
      aria-label={`Hidrograma de crecida: pico ${n2.format(flood.peak_m3_s)} m³/s a los ${n0.format(flood.time_to_peak_min)} min; volumen ${n0.format(flood.volume_m3)} m³`}>
      <defs>
        <linearGradient id="flood-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="#2b98bd" stopOpacity=".42" />
          <stop offset="1" stopColor="#2b98bd" stopOpacity=".03" />
        </linearGradient>
      </defs>
      {/* Hietograma invertido */}
      <line className="fl-axis" x1={pad.l} x2={width - pad.r} y1={pad.t} y2={pad.t} />
      {flood.rain_mm.map((r, i) => {
        const x0 = x(i * dt) + 0.5, w = Math.max(0.5, x((i + 1) * dt) - x(i * dt) - 1)
        return <g key={i} className={rainIndex === i ? 'fl-bar-on' : undefined}>
          <rect className="fl-rain" x={x0} y={pad.t} width={w} height={yr(r) - pad.t} />
          <rect className="fl-excess" x={x0} y={pad.t} width={w} height={yr(flood.excess_mm[i]) - pad.t} />
        </g>
      })}
      {[0, rMax / 2, rMax].map((r) => <text key={r} className="fl-tick" x={width - pad.r + 6} y={yr(r) + 3}>{n1.format(r)}</text>)}
      <text className="fl-title" x={pad.l - 7} y={pad.t + 9} textAnchor="end">P (mm)</text>

      {/* Hidrograma */}
      {ticksQ.map((q) => <g key={q}><line className="fl-grid" x1={pad.l} x2={width - pad.r} y1={y(q)} y2={y(q)} />
        <text className="fl-tick" x={pad.l - 7} y={y(q) + 3} textAnchor="end">{n2.format(q)}</text></g>)}
      {ticksT.map((t) => <text key={t} className="fl-tick" x={x(t)} y={height - pad.b + 15} textAnchor="middle">{n0.format(t)}</text>)}
      <line className={`fl-rational${method === 'rational' ? ' on' : ''}`} x1={pad.l} x2={width - pad.r} y1={y(rational.peak_m3_s)} y2={y(rational.peak_m3_s)} />
      <text className="fl-rational-label" x={width - pad.r - 4} y={y(rational.peak_m3_s) - 5} textAnchor="end">Racional {n2.format(rational.peak_m3_s)} m³/s</text>
      <g key={key}>
        <path className="fl-area" d={area} fill="url(#flood-fill)" />
        <path className={`fl-line${method === 'scs_cn' ? ' on' : ''}`} d={line} pathLength={1} />
      </g>
      {peakIndex >= 0 && <g className="fl-peak">
        <line x1={x(times[peakIndex])} x2={x(times[peakIndex])} y1={y(flood.peak_m3_s)} y2={y(0)} />
        <circle cx={x(times[peakIndex])} cy={y(flood.peak_m3_s)} r="4.5" />
        <text x={x(times[peakIndex]) + 8} y={y(flood.peak_m3_s) - 6}>Qp {n2.format(flood.peak_m3_s)} m³/s · {n0.format(flood.time_to_peak_min)} min</text>
      </g>}
      <line className="fl-axis" x1={pad.l} x2={width - pad.r} y1={y(0)} y2={y(0)} />
      <text className="fl-title" x={4} y={qTop - 6}>Q (m³/s)</text>
      <text className="fl-title" x={width - pad.r} y={height - 6} textAnchor="end">tiempo (min)</text>

      {h != null && <g className="fl-hover">
        <line x1={x(times[h])} x2={x(times[h])} y1={pad.t} y2={y(0)} />
        <circle cx={x(times[h])} cy={y(flood.flow_m3_s[h])} r="4" />
        <g transform={`translate(${Math.min(x(times[h]) + 10, width - pad.r - 150)},${qTop + 4})`}>
          <rect width="148" height={rainIndex != null ? 54 : 38} rx="2" />
          <text x="8" y="15">t = {n1.format(times[h])} min</text>
          <text x="8" y="30">Q = {n3.format(flood.flow_m3_s[h])} m³/s</text>
          {rainIndex != null && <text x="8" y="45">P {n2.format(flood.rain_mm[rainIndex])} · Pe {n2.format(flood.excess_mm[rainIndex])} mm</text>}
        </g>
      </g>}
    </svg>
    <figcaption>
      <span><i className="lg-fl-rain" />Lluvia por intervalo</span>
      <span><i className="lg-fl-excess" />Exceso SCS-CN (escurre)</span>
      <span><i className="lg-fl-line" />Hidrograma por convolución (HU NRCS)</span>
      <span><i className="lg-fl-rat" />Pico racional{rational.frequency_factor !== 1 ? ` · Cf ${n2.format(rational.frequency_factor)}` : ''}</span>
    </figcaption>
  </figure>
}

export function FloodStats({ data }: { data: FloodResult }) {
  const { flood, rational } = data
  const uh = flood.unit_hydrograph
  return <dl className="flood-stats">
    <div><dt>Caudal pico (convolución)</dt><dd>{n2.format(flood.peak_m3_s)}<small>m³/s</small></dd></div>
    <div><dt>Tiempo al pico</dt><dd>{n0.format(flood.time_to_peak_min)}<small>min</small></dd></div>
    <div><dt>Lámina efectiva Pe</dt><dd>{n2.format(flood.runoff_mm)}<small>mm</small></dd></div>
    <div><dt>Volumen</dt><dd>{n0.format(flood.volume_m3)}<small>m³</small></dd></div>
    <div><dt>tp del HU · Δt</dt><dd>{n1.format(uh.tp_h * 60)}<small>min · {n1.format(data.dt_min)}</small></dd></div>
    <div><dt>Racional ({rational.intensity_source})</dt><dd>{n2.format(rational.peak_m3_s)}<small>m³/s · C·Cf {n2.format(rational.adjusted_coefficient)}</small></dd></div>
  </dl>
}

/** Estimación de Tc por varias fórmulas para contrastar antes de elegir. */
export function TcEstimator({ curveNumber, current, onUse }: { curveNumber: number; current: number; onUse: (minutes: number) => void }) {
  const [open, setOpen] = useState(false)
  const [length, setLength] = useState(1.5)
  const [relief, setRelief] = useState(150)
  const [result, setResult] = useState<ConcentrationResult | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      api<ConcentrationResult>('/api/tiempo-concentracion', { length_km: length, relief_m: relief, curve_number: curveNumber }, controller.signal)
        .then((value) => { setResult(value); setError('') })
        .catch((reason) => { if (!controller.signal.aborted) setError((reason as Error).message) })
    }, 250)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [open, length, relief, curveNumber])
  const max = result ? Math.max(...result.methods.map((m) => m.tc_min), current) : 1
  return <div className="tc-estimator">
    <button type="button" className="text-button" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Cerrar estimador de Tc' : 'Estimar Tc desde el cauce principal'}</button>
    {open && <div className="tc-body">
      <div className="tc-inputs">
        <NumericField id="tc_length" label="Longitud del cauce L" unit="km" compact value={length} min={0} positive max={500} step={0.1} onChange={setLength} />
        <NumericField id="tc_relief" label="Desnivel H" unit="m" compact value={relief} min={0} positive max={6000} step={5} onChange={setRelief} />
      </div>
      {error && <p className="nf-error">{error}</p>}
      {result && <>
        <p className="fine">Pendiente media S = H/L = {n2.format(result.slope_m_m * 100)} %. Valores iniciales de ejemplo: mide L y H sobre el DEM o la cartografía.</p>
        <ul className="tc-list">
          {result.methods.map((method) => <li key={method.id} title={`${method.formula}. ${method.range}`}>
            <span className="tc-name">{method.name}</span>
            <span className="tc-bar"><i style={{ width: `${(method.tc_min / max) * 100}%` }} /></span>
            <b>{n1.format(method.tc_min)} min</b>
            <button type="button" className="chip" onClick={() => onUse(Number(method.tc_min.toFixed(1)))}>Usar</button>
          </li>)}
        </ul>
        <div className="tc-summary">
          <span>Media {n1.format(result.mean_min)} min · dispersión {n0.format(result.spread_pct)} %</span>
          <button type="button" className="button button-small" onClick={() => onUse(Number(result.mean_min.toFixed(1)))}>Usar la media</button>
        </div>
        {result.spread_pct > 60 && <p className="nf-warn">Las fórmulas difieren mucho: es normal en montaña. Elige según el tipo de cuenca (pasa el cursor sobre cada método para ver su rango de aplicación) o contrasta con aforos.</p>}
      </>}
    </div>}
  </div>
}

/** Distribución temporal de la tormenta: bloque uniforme o bloques alternos desde una IDF. */
export function StormDistribution({ design, setDesign }: { design: DesignStormSettings; setDesign: (value: DesignStormSettings) => void }) {
  const idf = design.idf
  const setIdf = (key: keyof typeof idf, value: number) => setDesign({ ...design, idf: { ...idf, [key]: value } })
  return <div className="storm-dist">
    <div className="nf-head"><label>Distribución temporal</label></div>
    <div className="segmented" role="group" aria-label="Distribución temporal de la lluvia">
      <button type="button" className={design.mode === 'uniforme' ? 'selected' : ''} aria-pressed={design.mode === 'uniforme'} onClick={() => setDesign({ ...design, mode: 'uniforme' })}>Bloque uniforme</button>
      <button type="button" className={design.mode === 'idf' ? 'selected' : ''} aria-pressed={design.mode === 'idf'} onClick={() => setDesign({ ...design, mode: 'idf' })}>Bloques alternos · IDF</button>
    </div>
    {design.mode === 'idf' ? <div className="idf">
      <p className="idf-eq">i = K · T<sup>m</sup> / (t + c)<sup>n</sup> <small>[mm/h; t en min]</small></p>
      <div className="idf-grid">
        <NumericField id="idf_k" label="K" compact value={idf.k} min={0} positive max={1000000} step={10} onChange={(v) => setIdf('k', v)} />
        <NumericField id="idf_m" label="m" compact value={idf.m} min={0} max={2} step={0.01} onChange={(v) => setIdf('m', v)} />
        <NumericField id="idf_c" label="c" unit="min" compact value={idf.c} min={0} max={500} step={1} onChange={(v) => setIdf('c', v)} />
        <NumericField id="idf_n" label="n" compact value={idf.n} min={0} positive max={3} step={0.01} onChange={(v) => setIdf('n', v)} />
      </div>
      <NumericField id="idf_T" label="Período de retorno T" unit="años" value={idf.return_period_years} min={1} positive max={10000} step={1}
        presets={[2, 5, 10, 25, 50, 100].map((t) => ({ label: String(t), value: t }))} onChange={(v) => setIdf('return_period_years', v)} />
      <NumericField id="idf_peak" label="Posición del pico" value={design.peak_position} min={0} max={1} step={0.05} slider
        presets={[{ label: 'inicio', value: 0.25 }, { label: 'centro', value: 0.5 }, { label: 'final', value: 0.75 }]}
        onChange={(v) => setDesign({ ...design, peak_position: v })} />
      <p className="nf-warn">Los coeficientes iniciales son de ejemplo y no corresponden a ninguna estación. Reemplázalos por los de la curva IDF del IDEAM para Pamplona o por los de un estudio local.</p>
    </div> : <NumericField id="design_T" label="Período de retorno del diseño" unit="años" value={design.return_period_years} min={1} positive max={10000} step={1}
      presets={[2, 5, 10, 25, 50, 100].map((t) => ({ label: String(t), value: t }))}
      onChange={(v) => setDesign({ ...design, return_period_years: v })}
      hint="Solo ajusta el pico racional con el factor de frecuencia Cf de HEC-22 (1,0 hasta 10 años; 1,1 · 1,2 · 1,25 para 25, 50 y 100)." />}
  </div>
}
