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
        {!idfMode && <DesignStorm intensity={input.intensity_mm_h} duration={input.duration_minutes} tc={input.concentration_minutes} />}
        <StormDistribution design={design} setDesign={setDesign} />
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
      </Section>
    </div>
  </section>
}
