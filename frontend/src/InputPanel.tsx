/** Panel de datos de entrada del evento: tormenta de diseño, cuenca y método. */
import { useState, type ReactNode } from 'react'
import { CloudRain, Link2, Mountain, RotateCcw, Settings2, Sigma, Unlink2 } from 'lucide-react'
import { NumericField } from './fields'
import { StormDistribution, TcEstimator } from './FloodPanel'
import type { DesignStormSettings, Method, Moisture, Runoff, RunoffInput } from './types'

const fmt = (value: number, digits = 1) => new Intl.NumberFormat('es-CO', { maximumFractionDigits: digits }).format(value)

/** Hietograma del evento de bloque uniforme (lo que el cálculo supone) con el Tc de referencia. */
function DesignStorm({ intensity, duration, tc }: { intensity: number; duration: number; tc: number }) {
  const width = 280
  const height = 92
  const pad = { l: 30, r: 8, t: 10, b: 20 }
  const tMax = Math.max(duration, tc, 1) * 1.25
  const iMax = Math.max(intensity, 1) * 1.25
  const x = (t: number) => pad.l + (t / tMax) * (width - pad.l - pad.r)
  const y = (i: number) => height - pad.b - (i / iMax) * (height - pad.t - pad.b)
  const ticks = [0, tMax / 2, tMax].map((t) => Math.round(t))
  return <figure className="storm" aria-label={`Hietograma de diseño: ${fmt(intensity)} mm/h durante ${fmt(duration, 0)} min; Tc ${fmt(tc, 0)} min`}>
    <svg viewBox={`0 0 ${width} ${height}`} role="img">
      <defs>
        <linearGradient id="storm-fill" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="var(--water-500)" stopOpacity=".95" />
          <stop offset="1" stopColor="var(--water-300)" stopOpacity=".55" />
        </linearGradient>
      </defs>
      <line x1={pad.l} x2={width - pad.r} y1={height - pad.b} y2={height - pad.b} className="axis" />
      <line x1={pad.l} x2={pad.l} y1={pad.t} y2={height - pad.b} className="axis" />
      <rect className="storm-bar" x={x(0)} y={y(intensity)} width={Math.max(0, x(duration) - x(0))} height={Math.max(0, y(0) - y(intensity))} fill="url(#storm-fill)" rx="2" />
      <line className="storm-tc" x1={x(tc)} x2={x(tc)} y1={pad.t - 4} y2={height - pad.b} />
      <text className="storm-tc-label" x={Math.min(x(tc) + 3, width - 34)} y={pad.t + 4}>Tc</text>
      <text className="tick" x={pad.l - 4} y={y(intensity) + 3} textAnchor="end">{fmt(intensity, 0)}</text>
      {ticks.map((t) => <text key={t} className="tick" x={x(t)} y={height - 6} textAnchor="middle">{t}</text>)}
    </svg>
    <figcaption><span>i (mm/h)</span><span>t (min)</span></figcaption>
  </figure>
}

/** Origen y uso del coeficiente C: ponderación por áreas, dónde entra en el cálculo y rangos de referencia. */
function CoefficientOrigin({ input, effective }: { input: RunoffInput; effective?: number }) {
  const imp = input.impervious_pct / 100
  const veg = input.vegetation_pct / 100
  const rest = Math.max(0, 1 - imp - veg)
  const c = effective ?? rest * input.runoff_coefficient + imp * 0.9 + veg * 0.2
  const f2 = (v: number) => fmt(v, 2)
  return <details className="calculation-detail coefficient-origin"><summary>¿De dónde sale C y cómo se usa?</summary>
    <p><b>1. Ponderación por áreas.</b> La cuenca se divide en tres superficies y C se promedia con su fracción de área (Chow, Maidment y Mays, 1988, §15.1; HEC-22, 2024, §3.2.2):</p>
    <p className="formula">C = (C<sub>resto</sub>·A<sub>resto</sub> + C<sub>imp</sub>·A<sub>imp</sub> + C<sub>veg</sub>·A<sub>veg</sub>) / A</p>
    <p className="formula">C = {f2(input.runoff_coefficient)}·{f2(rest)} + 0,90·{f2(imp)} + 0,20·{f2(veg)} = <b>{f2(c)}</b></p>
    <ul>
      <li><b>C<sub>resto</sub> = {f2(input.runoff_coefficient)}</b>: lo elige usted con el control de arriba. El valor inicial 0,45 es ilustrativo (zona residencial media de la tabla de HEC-22), no una medición en Pamplona.</li>
      <li><b>C<sub>imp</sub> = 0,90</b>: techos, vías y andenes (pavimento asfáltico o de concreto: 0,70–0,95).</li>
      <li><b>C<sub>veg</sub> = 0,20</b>: prados y zonas verdes (0,05–0,35 según suelo y pendiente).</li>
      <li>Las fracciones A<sub>imp</sub> = {fmt(input.impervious_pct, 0)} % y A<sub>veg</sub> = {fmt(input.vegetation_pct, 0)} % son las de la sección «Cuenca»; A<sub>resto</sub> = 100 % − A<sub>imp</sub> − A<sub>veg</sub>.</li>
    </ul>
    <p><b>2. Dónde se usa.</b> Solo en el método racional: caudal pico Q<sub>p</sub> = C·i·A/3,6 (m³/s, con i en mm/h para t = Tc y A en km²) y lámina escurrida C·P. Para T &gt; 10 años se multiplica por el factor de frecuencia C<sub>f</sub> de HEC-22 (1,1; 1,2; 1,25), con C·C<sub>f</sub> ≤ 1. El método SCS-CN no usa C: usa el número de curva CN, ponderado de la misma manera.</p>
    <table className="mini-table"><thead><tr><th>Superficie</th><th>C de referencia</th></tr></thead><tbody>
      <tr><td>Centro comercial</td><td>0,70–0,95</td></tr><tr><td>Residencial unifamiliar</td><td>0,30–0,50</td></tr>
      <tr><td>Residencial multifamiliar</td><td>0,40–0,75</td></tr><tr><td>Parques y cementerios</td><td>0,10–0,25</td></tr>
      <tr><td>Pavimento asfáltico o de concreto</td><td>0,70–0,95</td></tr><tr><td>Prados, suelo arcilloso con pendiente &gt; 7 %</td><td>0,25–0,35</td></tr>
    </tbody></table>
    <p className="muted compact">Fuentes: FHWA (2024). <i>Urban Drainage Design Manual</i>, HEC-22, 4.ª ed., tabla 3-1. Chow, V. T., Maidment, D. R. y Mays, L. W. (1988). <i>Applied Hydrology</i>, tabla 15.1.1. MVCT (2017). Resolución 0330, art. 135 (racional solo para áreas menores de 80 ha). Para diseño, C debe justificarse con la cobertura real de la cuenca.</p>
  </details>
}

function Section({ index, icon, title, aside, children }: { index: number; icon: ReactNode; title: string; aside?: ReactNode; children: ReactNode }) {
  return <fieldset className="param-section">
    <legend><span className="param-index">{index}</span>{icon}<span>{title}</span>{aside}</legend>
    <div className="param-body">{children}</div>
  </fieldset>
}

export function Simulation({ input, onInput, method, setMethod, onReset, result, design, setDesign }: {
  input: RunoffInput; onInput: (input: RunoffInput) => void; method: Method; setMethod: (method: Method) => void
  onReset: () => void; result?: Runoff | null; design: DesignStormSettings; setDesign: (value: DesignStormSettings) => void
}) {
  const idfMode = design.mode === 'idf'
  const expected = Number((input.intensity_mm_h * input.duration_minutes / 60).toFixed(2))
  const linked = idfMode || Math.abs(input.precipitation_mm - expected) <= Math.max(0.02, expected * 0.005)
  const remainder = Math.max(0, 100 - input.impervious_pct - input.vegetation_pct)
  const composition = result?.composition
  const [showCover, setShowCover] = useState(true)

  function set<K extends keyof RunoffInput>(key: K, value: RunoffInput[K]) {
    const next = { ...input, [key]: value }
    // P = i · D mientras el acumulado esté vinculado a la intensidad y la duración.
    if ((key === 'intensity_mm_h' || key === 'duration_minutes') && linked) {
      next.precipitation_mm = Number((next.intensity_mm_h * next.duration_minutes / 60).toFixed(2))
    }
    onInput(next)
  }

  const implied = input.duration_minutes > 0 ? input.precipitation_mm / (input.duration_minutes / 60) : 0
  const rationalShort = method === 'rational' && input.duration_minutes < input.concentration_minutes
  const largeArea = method === 'rational' && input.area_km2 >= 0.8

  return <section className="card params simulation" aria-label="Datos de entrada">
    <div className="card-heading">
      <div className="card-title"><span className="inline-icon"><Settings2 size={18} /></span><div><h2>Datos de entrada</h2><p>Evento de diseño, cuenca y método</p></div></div>
      <button type="button" className="icon-button" title="Restablecer parámetros" aria-label="Restablecer parámetros" onClick={onReset}><RotateCcw size={16} /></button>
    </div>
    <div className="params-body">
      <Section index={1} icon={<CloudRain size={15} />} title="Tormenta de diseño">
        {design.mode === 'uniforme' && <DesignStorm intensity={input.intensity_mm_h} duration={input.duration_minutes} tc={input.concentration_minutes} />}
        <StormDistribution design={design} setDesign={setDesign} total={input.precipitation_mm} duration={input.duration_minutes} tc={input.concentration_minutes} />
        <NumericField id="intensity_mm_h" label={idfMode ? 'Intensidad de diseño i(Tc)' : 'Intensidad'} readOnly={idfMode} unit="mm/h" value={input.intensity_mm_h} min={0} max={500} step={1} slider sliderMax={150}
          onChange={(value) => set('intensity_mm_h', value)}
          presets={idfMode ? undefined : [{ label: '12', value: 12 }, { label: '28', value: 28 }, { label: '45', value: 45 }, { label: '70', value: 70 }, { label: '115', value: 115 }]}
          hint={idfMode ? 'Calculada con la IDF para una duración igual a Tc, como exige el método racional.' : undefined}
          warning={input.intensity_mm_h > 150 ? 'Intensidad muy alta: verifícala con una curva IDF de estación IDEAM.' : undefined} />
        <NumericField id="duration_minutes" label="Duración" unit="min" value={input.duration_minutes} min={0} positive max={1440} step={1} slider sliderMax={240}
          onChange={(value) => set('duration_minutes', value)}
          presets={[{ label: '15', value: 15 }, { label: '30', value: 30 }, { label: '60', value: 60 }, { label: '120', value: 120 }, { label: '180', value: 180 }]}
          hint="Debe ser mayor que 0: con duración nula no hay evento." />
        <NumericField id="precipitation_mm" label="Precipitación acumulada" readOnly={idfMode} unit="mm" value={input.precipitation_mm} min={0} max={3000} step={0.1}
          onChange={(value) => onInput({ ...input, precipitation_mm: value })}
          adornment={idfMode ? <span className="chip chip-ok">IDF · D</span> : linked
            ? <span className="chip chip-ok" title="P = i · D"><Link2 size={12} /> P = i·D</span>
            : <button type="button" className="chip chip-warn" title="Volver a calcular P = i · D" onClick={() => onInput({ ...input, precipitation_mm: expected })}><Unlink2 size={12} /> Vincular</button>}
          warning={linked ? undefined : `P no coincide con i·D = ${fmt(expected, 2)} mm. La intensidad media equivalente sería ${fmt(implied)} mm/h; el pico racional usa la intensidad escrita.`}
          hint={idfMode ? 'Lámina de la tormenta: i(D) · D con la curva IDF.' : linked ? 'Se calcula con la intensidad y la duración; puedes escribir un acumulado medido.' : undefined} />
      </Section>

      <Section index={2} icon={<Mountain size={15} />} title="Cuenca">
        <NumericField id="area_km2" label="Área" unit="km²" value={input.area_km2} min={0} positive max={15000} step={0.01}
          onChange={(value) => set('area_km2', value)}
          warning={largeArea ? 'El método racional se recomienda para áreas menores de 0,8 km² (HEC-22).' : undefined}
          hint="Mayor que 0. Puedes traerla desde una cuenca delimitada en Territorio." />
        <NumericField id="concentration_minutes" label="Tiempo de concentración" unit="min" value={input.concentration_minutes} min={0} positive max={1440} step={1} slider sliderMax={180}
          onChange={(value) => set('concentration_minutes', value)}
          warning={rationalShort ? 'La lluvia dura menos que el Tc: no toda la cuenca aporta a la vez y el pico racional se sobrestima.' : undefined}
          hint="Tiempo que tarda el agua del punto más lejano en llegar a la salida." />
        <TcEstimator curveNumber={result?.composition?.effective_curve_number ?? input.curve_number} current={input.concentration_minutes} onUse={(value) => set('concentration_minutes', Math.max(1, value))} />
        <button type="button" className="text-button" aria-expanded={showCover} onClick={() => setShowCover(!showCover)}>{showCover ? 'Ocultar coberturas' : 'Coberturas del área'}</button>
        {showCover && <div className="cover">
          <NumericField id="impervious_pct" label="Impermeable" unit="%" compact value={input.impervious_pct} min={0} max={100 - input.vegetation_pct} step={1} slider sliderMax={100}
            onChange={(value) => set('impervious_pct', value)} />
          <NumericField id="vegetation_pct" label="Vegetación" unit="%" compact value={input.vegetation_pct} min={0} max={100 - input.impervious_pct} step={1} slider sliderMax={100}
            onChange={(value) => set('vegetation_pct', value)} />
          <div className="cover-bar" aria-hidden="true">
            <i style={{ width: `${input.impervious_pct}%` }} className="c-imp" />
            <i style={{ width: `${input.vegetation_pct}%` }} className="c-veg" />
            <i style={{ width: `${remainder}%` }} className="c-rest" />
          </div>
          <dl className="cover-legend">
            <dt><i className="c-imp" />Impermeable</dt><dd>{fmt(input.impervious_pct, 0)} % · C 0,90 · CN 98</dd>
            <dt><i className="c-veg" />Vegetación</dt><dd>{fmt(input.vegetation_pct, 0)} % · C 0,20 · CN 61</dd>
            <dt><i className="c-rest" />Resto</dt><dd>{fmt(remainder, 0)} % · {method === 'rational' ? `C ${fmt(input.runoff_coefficient, 2)}` : `CN ${fmt(input.curve_number, 0)}`}</dd>
          </dl>
          <p className="fine">La suma no puede pasar de 100 %. Los C y CN de la superficie impermeable y de la vegetación son valores típicos de referencia.</p>
        </div>}
      </Section>

      <Section index={3} icon={<Sigma size={15} />} title="Método de escorrentía">
        <div className="segmented" role="group" aria-label="Método de escorrentía">
          <button type="button" className={method === 'rational' ? 'selected' : ''} onClick={() => setMethod('rational')} aria-pressed={method === 'rational'}>Racional</button>
          <button type="button" className={method === 'scs_cn' ? 'selected' : ''} onClick={() => setMethod('scs_cn')} aria-pressed={method === 'scs_cn'}>SCS-CN</button>
        </div>
        {method === 'rational'
          ? <NumericField id="runoff_coefficient" label="Coeficiente C del resto" value={input.runoff_coefficient} min={0} max={1} step={0.01} slider
            onChange={(value) => set('runoff_coefficient', value)} hint="0 = toda la lluvia se infiltra · 1 = toda escurre." />
          : <>
            <NumericField id="curve_number" label="Número de curva CN del resto" value={input.curve_number} min={30} max={100} step={1} slider
              onChange={(value) => set('curve_number', value)} hint="Entre 30 (suelo muy permeable) y 100 (impermeable)." />
            <div className="nf">
              <div className="nf-head"><label>Humedad antecedente</label></div>
              <div className="segmented segmented-3" role="group" aria-label="Humedad antecedente">
                {(['dry', 'normal', 'wet'] as Moisture[]).map((value) => <button key={value} type="button" className={input.moisture === value ? 'selected' : ''} aria-pressed={input.moisture === value} onClick={() => set('moisture', value)}>
                  {value === 'dry' ? 'Seca · I' : value === 'normal' ? 'Normal · II' : 'Húmeda · III'}</button>)}
              </div>
            </div>
            <NumericField id="initial_abstraction_ratio" label="Abstracción inicial λ = Ia/S" value={input.initial_abstraction_ratio} min={0} max={1} step={0.01}
              onChange={(value) => set('initial_abstraction_ratio', value)}
              presets={[{ label: '0,05', value: 0.05 }, { label: '0,20 (TR-55)', value: 0.2 }]}
              warning={input.initial_abstraction_ratio > 0.3 ? 'λ mayor que 0,3 es poco habitual; TR-55 usa 0,20.' : undefined} />
          </>}
        {composition && <div className="weighted">
          <span>Valor ponderado del área</span>
          <b>{method === 'rational' ? `C = ${fmt(composition.effective_coefficient, 2)}` : `CN = ${fmt(composition.effective_curve_number, 1)}`}</b>
        </div>}
        {method === 'rational' && <CoefficientOrigin input={input} effective={composition?.effective_coefficient} />}
      </Section>
    </div>
  </section>
}
