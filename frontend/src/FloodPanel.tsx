/** Hidrología de crecidas: hietograma + hidrograma por convolución, estimador de Tc y tormenta IDF. */
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'
import { NumericField } from './fields'
import { useIdeamIdf } from './IdeamData'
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

const IDF_PERIODS = [2, 5, 10, 25, 50, 100]
const IDF_COLORS = ['#8fd3f4', '#4db7e5', '#2b8fd6', '#5b6fd8', '#9a5fd0', '#c4569f']

/** Curvas IDF i(t) = K·T^m/(t + c)^n para varios períodos de retorno, con la ecuación sustituida. */
export function IdfChart({ idf, tc, duration }: { idf: DesignStormSettings['idf']; tc?: number; duration?: number }) {
  const width = 340, height = 210
  const pad = { l: 44, r: 12, t: 12, b: 30 }
  const tMax = Math.max(120, Math.ceil(Math.max(tc ?? 0, duration ?? 0) / 30) * 30)
  const intensity = (t: number, T: number) => idf.k * T ** idf.m / (t + idf.c) ** idf.n
  const iMax = niceMax(intensity(5, Math.max(100, idf.return_period_years)))
  const x = (t: number) => pad.l + (t / tMax) * (width - pad.l - pad.r)
  const y = (i: number) => height - pad.b - (Math.min(i, iMax) / iMax) * (height - pad.t - pad.b)
  const samples = Array.from({ length: 80 }, (_, k) => 5 + (tMax - 5) * (k / 79) ** 1.4)
  const periods = [...new Set([...IDF_PERIODS, idf.return_period_years])].sort((a, b) => a - b)
  const marks = [tc && { t: tc, label: 'Tc' }, duration && { t: duration, label: 'D' }].filter(Boolean) as { t: number; label: string }[]
  return <figure className="idf-chart">
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Curvas IDF para T de 2 a 100 años; i(Tc) = ${tc ? n1.format(intensity(tc, idf.return_period_years)) : '—'} mm/h`}>
      {Array.from({ length: 5 }, (_, k) => iMax * k / 4).map((i) => <g key={i}>
        <line className="grid" x1={pad.l} x2={width - pad.r} y1={y(i)} y2={y(i)} />
        <text className="tick" x={pad.l - 5} y={y(i) + 3} textAnchor="end">{n0.format(i)}</text></g>)}
      {Array.from({ length: 5 }, (_, k) => tMax * k / 4).map((t) => <text key={t} className="tick" x={x(t)} y={height - 12} textAnchor="middle">{n0.format(t)}</text>)}
      {periods.map((T) => {
        const active = T === idf.return_period_years
        const color = IDF_COLORS[IDF_PERIODS.indexOf(T)] ?? '#e07a3f'
        return <path key={T} d={samples.map((t, k) => `${k ? 'L' : 'M'}${x(t)},${y(intensity(t, T))}`).join(' ')} fill="none" stroke={color} strokeWidth={active ? 3 : 1.3} opacity={active ? 1 : 0.8} />
      })}
      {marks.map(({ t, label }) => <g key={label}>
        <line className="storm-tc" x1={x(t)} x2={x(t)} y1={pad.t} y2={height - pad.b} />
        <circle cx={x(t)} cy={y(intensity(t, idf.return_period_years))} r="4" fill="#e07a3f" stroke="#fff" strokeWidth="1.2" />
        <text className="storm-tc-label" x={x(t) + 4} y={pad.t + 10}>{label}</text>
      </g>)}
    </svg>
    <figcaption><span>i (mm/h)</span><span>duración t (min)</span></figcaption>
    <div className="idf-legend">{periods.map((T) => <span key={T} className={T === idf.return_period_years ? 'active' : ''}><i style={{ background: IDF_COLORS[IDF_PERIODS.indexOf(T)] ?? '#e07a3f' }} />T = {n0.format(T)} años</span>)}</div>
    <p className="idf-eq">i = {n1.format(idf.k)} · T<sup>{n3.format(idf.m)}</sup> / (t + {n1.format(idf.c)})<sup>{n3.format(idf.n)}</sup>
      {tc ? <> · i(Tc = {n0.format(tc)} min; T = {n0.format(idf.return_period_years)} a) = <b>{n1.format(intensity(tc, idf.return_period_years))} mm/h</b></> : null}
      {duration ? <> · P(D) = i(D)·D = <b>{n1.format(intensity(duration, idf.return_period_years) * duration / 60)} mm</b></> : null}</p>
    <p className="muted compact">Forma de Sherman (Aparicio, 1992; Chow, Maidment y Mays, 1988, §14.2). La curva se dibuja con los coeficientes ingresados: no es la IDF oficial del IDEAM.</p>
  </figure>
}

/** Hietograma triangular de Yen y Chow (1980): h = 2P/Td en ta = r·Td. */
function TriangularPreview({ total, duration, r }: { total: number; duration: number; r: number }) {
  const width = 300, height = 110
  const pad = { l: 36, r: 10, t: 12, b: 24 }
  const h = 2 * total / duration * 60
  const x = (t: number) => pad.l + (t / duration) * (width - pad.l - pad.r)
  const y = (i: number) => height - pad.b - (i / Math.max(h, 1e-6)) * (height - pad.t - pad.b)
  return <figure className="storm">
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Hietograma triangular: pico ${n1.format(h)} mm/h a los ${n0.format(r * duration)} min`}>
      <line x1={pad.l} x2={width - pad.r} y1={y(0)} y2={y(0)} className="axis" />
      <line x1={pad.l} x2={pad.l} y1={pad.t} y2={y(0)} className="axis" />
      <path d={`M${x(0)},${y(0)} L${x(r * duration)},${y(h)} L${x(duration)},${y(0)} Z`} fill="var(--water-500)" fillOpacity=".55" stroke="var(--water-500)" />
      <text className="tick" x={pad.l - 4} y={y(h) + 3} textAnchor="end">{n0.format(h)}</text>
      <text className="tick" x={x(r * duration)} y={height - 8} textAnchor="middle">ta = {n0.format(r * duration)}</text>
      <text className="tick" x={x(duration)} y={height - 8} textAnchor="end">Td = {n0.format(duration)}</text>
    </svg>
    <figcaption><span>i (mm/h)</span><span>t (min)</span></figcaption>
  </figure>
}

/** Distribución temporal de la tormenta: bloque uniforme, triangular o bloques alternos desde una IDF. */
export function StormDistribution({ design, setDesign, total, duration, tc }: {
  design: DesignStormSettings; setDesign: (value: DesignStormSettings) => void; total?: number; duration?: number; tc?: number
}) {
  const idf = design.idf
  const observed = useIdeamIdf()
  const setIdf = (key: keyof typeof idf, value: number) => setDesign({ ...design, idf: { ...idf, [key]: value } })
  const peak = <NumericField id="idf_peak" label={design.mode === 'triangular' ? 'Coeficiente de avance r = ta/Td' : 'Posición del pico'} value={design.peak_position} min={0} max={1} step={0.05} slider
    presets={[{ label: 'inicio', value: 0.25 }, { label: 'centro', value: 0.5 }, { label: 'final', value: 0.75 }]}
    onChange={(v) => setDesign({ ...design, peak_position: v })}
    hint={design.mode === 'triangular' ? 'Yen y Chow (1980) hallaron r ≈ 0,375 en tormentas de Urbana (Illinois); úselo solo como referencia sin datos locales.' : undefined} />
  const idfBlock = <div className="idf">
    <p className="idf-eq">i = K · T<sup>m</sup> / (t + c)<sup>n</sup> <small>[mm/h; t en min]</small></p>
    <div className="idf-grid">
      <NumericField id="idf_k" label="K" compact value={idf.k} min={0} positive max={1000000} step={10} onChange={(v) => setIdf('k', v)} />
      <NumericField id="idf_m" label="m" compact value={idf.m} min={0} max={2} step={0.01} onChange={(v) => setIdf('m', v)} />
      <NumericField id="idf_c" label="c" unit="min" compact value={idf.c} min={0} max={500} step={1} onChange={(v) => setIdf('c', v)} />
      <NumericField id="idf_n" label="n" compact value={idf.n} min={0} positive max={3} step={0.01} onChange={(v) => setIdf('n', v)} />
    </div>
    <NumericField id="idf_T" label="Período de retorno T" unit="años" value={idf.return_period_years} min={1} positive max={10000} step={1}
      presets={IDF_PERIODS.map((t) => ({ label: String(t), value: t }))} onChange={(v) => setIdf('return_period_years', v)} />
    <IdfChart idf={idf} tc={tc} duration={duration} />
    {observed && observed.ajuste.k === idf.k && observed.ajuste.n === idf.n
      ? <p className="nf-warn">Curva en uso: ajuste indicativo a {observed.anios} años completos de la estación automática Universidad de Pamplona. Para diseño se requiere la IDF oficial del IDEAM o un estudio con serie larga (Res. 0330 de 2017).</p>
      : <p className="nf-warn">Los coeficientes iniciales son de ejemplo y no corresponden a ninguna estación. Reemplázalos por los de la curva IDF del IDEAM para Pamplona, por los de un estudio local o por el ajuste indicativo a la estación automática.</p>}
    {observed && <div className="idf-observed">
      <button type="button" className="button" onClick={() => setDesign({ ...design, idf: { ...idf, k: observed.ajuste.k, m: observed.ajuste.m, c: observed.ajuste.c, n: observed.ajuste.n } })}>
        Usar IDF ajustada a la estación Universidad de Pamplona (IDEAM)</button>
      <p className="muted compact">i = {n1.format(observed.ajuste.k)} · T<sup>{n3.format(observed.ajuste.m)}</sup> / (t + {n1.format(observed.ajuste.c)})<sup>{n3.format(observed.ajuste.n)}</sup> · R² = {n3.format(observed.ajuste.r2)} · {observed.anios} años completos de registros de 10 min (datos.gov.co, s54a-sgyg). {observed.metodo}. {observed.advertencia} No es la IDF oficial del IDEAM.</p>
    </div>}
  </div>
  return <div className="storm-dist">
    <div className="nf-head"><label>Distribución temporal</label></div>
    <div className="segmented segmented-3" role="group" aria-label="Distribución temporal de la lluvia">
      {([['uniforme', 'Uniforme'], ['triangular', 'Triangular'], ['idf', 'Bloques alternos · IDF']] as const).map(([mode, label]) =>
        <button type="button" key={mode} className={design.mode === mode ? 'selected' : ''} aria-pressed={design.mode === mode} onClick={() => setDesign({ ...design, mode })}>{label}</button>)}
    </div>
    {design.mode === 'idf' && <>{idfBlock}{peak}</>}
    {design.mode === 'triangular' && <div className="idf">
      <p className="idf-eq">h = 2P / T<sub>d</sub> · t<sub>a</sub> = r · T<sub>d</sub> · t<sub>b</sub> = T<sub>d</sub> − t<sub>a</sub></p>
      {total != null && duration ? <TriangularPreview total={total} duration={duration} r={design.peak_position} /> : null}
      {peak}
      <p className="muted compact">Hietograma sintético triangular (Yen y Chow, 1980; Chow, Maidment y Mays, 1988, §14.4): la lámina P cae en T<sub>d</sub> con intensidad que sube linealmente hasta h y baja a cero. Cada bloque es la integral exacta del triángulo, de modo que la suma es P. P puede salir de la IDF como i(D)·D.</p>
    </div>}
    {design.mode !== 'idf' && <>
      <NumericField id="design_T" label="Período de retorno del diseño" unit="años" value={design.return_period_years} min={1} positive max={10000} step={1}
        presets={IDF_PERIODS.map((t) => ({ label: String(t), value: t }))}
        onChange={(v) => setDesign({ ...design, return_period_years: v })}
        hint="Solo ajusta el pico racional con el factor de frecuencia Cf de HEC-22 (1,0 hasta 10 años; 1,1 · 1,2 · 1,25 para 25, 50 y 100)." />
      <details className="calculation-detail"><summary>Curva IDF: ecuación y gráfica</summary>{idfBlock}</details>
    </>}
  </div>
}
