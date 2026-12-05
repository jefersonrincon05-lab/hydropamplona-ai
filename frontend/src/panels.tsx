import React, { useRef, useState } from 'react'
import {
  ArrowDownToLine, ArrowRight, BarChart3, BookOpen, BrainCircuit, Calculator, CloudRain, FileSpreadsheet,
  FileUp, FlaskConical, Info, Layers3, Mountain, Settings2, Waves,
} from 'lucide-react'
import { api, download, format, saveLocal } from './api'
import type { Basin, Geography, Method, RainData, RainResult, Runoff, RunoffInput, TerrainResult, TerrainSource } from './types'

export function FileInput({ accept, label, disabled, onFile }: {
  accept: string; label: string; disabled?: boolean; onFile: (file: File) => void
}) {
  return <label className={`button upload-button ${disabled ? 'disabled' : ''}`}><FileUp size={16} />{label}
    <input type="file" disabled={disabled} accept={accept} onChange={(event) => {
      const file = event.currentTarget.files?.[0]
      if (file) onFile(file)
      event.currentTarget.value = ''
    }} />
  </label>
}

export function Notice({ children, warning }: { children: React.ReactNode; warning?: boolean }) {
  return <div className={`notice ${warning ? 'notice-warning' : ''}`} role={warning ? 'alert' : undefined}><Info size={17} /> <div>{children}</div></div>
}

export function CardHeader({ title, subtitle, icon, children }: {
  title: string; subtitle?: string; icon: React.ReactNode; children?: React.ReactNode
}) {
  return <div className="card-heading">
    <div className="card-title"><span className="inline-icon">{icon}</span><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div></div>
    {children}
  </div>
}

const fieldDetails = {
  intensity_mm_h: { label: 'Intensidad de lluvia', unit: 'mm/h', min: 0, max: 500, ceiling: 120, step: 1 },
  duration_minutes: { label: 'Duración de la lluvia', unit: 'min', min: 1, max: 10080, ceiling: 180, step: 1 },
  precipitation_mm: { label: 'Precipitación acumulada', unit: 'mm', min: 0, max: 3000, ceiling: 200, step: 0.1 },
  runoff_coefficient: { label: 'Coeficiente C del resto del área', unit: '', min: 0, max: 1, ceiling: 1, step: 0.01 },
  curve_number: { label: 'Número de curva CN del resto del área', unit: '', min: 30, max: 100, ceiling: 100, step: 1 },
  initial_abstraction_ratio: { label: 'Relación de abstracción inicial (λ)', unit: '', min: 0, max: 1, ceiling: 1, step: 0.01 },
  concentration_minutes: { label: 'Tiempo de concentración', unit: 'min', min: 1, max: 10080, ceiling: 180, step: 1 },
  area_km2: { label: 'Área del escenario', unit: 'km²', min: 0.001, max: 15000, ceiling: 100, step: 0.001 },
  impervious_pct: { label: 'Área impermeable', unit: '%', min: 0, max: 100, ceiling: 100, step: 1 },
  vegetation_pct: { label: 'Cobertura vegetal', unit: '%', min: 0, max: 100, ceiling: 100, step: 1 },
} as const
type NumericField = keyof typeof fieldDetails

const fieldNumbers = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 3, useGrouping: false })

/** Acepta coma o punto decimal; devuelve NaN si el texto no es un número completo. */
function parseNumber(text: string) {
  const clean = text.trim().replace(/\s/g, '').replace(',', '.')
  return /^-?(\d+\.?\d*|\.\d+)$/.test(clean) ? Number(clean) : NaN
}

function NumberField({ name, value, onChange, range, maxOverride, hint }: {
  name: NumericField; value: number; onChange: (name: NumericField, value: number) => void; range?: boolean
  maxOverride?: number; hint?: string
}) {
  const { label, unit, min, step, ceiling } = fieldDetails[name]
  const max = maxOverride ?? fieldDetails[name].max
  // Borrador de texto: permite borrar el campo, escribir con coma y pasar por valores intermedios.
  const [draft, setDraft] = useState<string | null>(null)
  const text = draft ?? fieldNumbers.format(value)
  const parsed = parseNumber(text)
  const problem = draft === null ? '' : Number.isNaN(parsed)
    ? 'Escribe un número.'
    : parsed < min || parsed > max ? `Debe estar entre ${fieldNumbers.format(min)} y ${fieldNumbers.format(max)}${unit ? ` ${unit}` : ''}.` : ''
  function commit(textValue: string) {
    const number = parseNumber(textValue)
    if (!Number.isNaN(number) && number >= min && number <= max && number !== value) onChange(name, number)
  }
  function finish() {
    const number = parseNumber(text)
    if (!Number.isNaN(number)) {
      const clamped = Math.min(max, Math.max(min, number))
      if (clamped !== value) onChange(name, clamped)
    }
    setDraft(null)
  }
  function nudge(direction: number) {
    const next = Math.min(max, Math.max(min, Number((value + direction * step).toFixed(3))))
    setDraft(null)
    if (next !== value) onChange(name, next)
  }
  const top = Math.min(fieldDetails[name].max, Math.max(value, ceiling))
  return <div className="number-field">
    <label htmlFor={name}>{label}</label>
    <div className={`input-wrap${problem ? ' input-invalid' : ''}`}><input id={name} type="text" inputMode="decimal" autoComplete="off"
      value={text} aria-invalid={!!problem} aria-describedby={problem || hint ? `${name}-help` : undefined}
      onFocus={(event) => event.target.select()}
      onChange={(event) => { setDraft(event.target.value); commit(event.target.value) }}
      onBlur={finish}
      onKeyDown={(event) => {
        if (event.key === 'Enter') { finish(); (event.target as HTMLInputElement).blur() }
        else if (event.key === 'Escape') { setDraft(null); (event.target as HTMLInputElement).blur() }
        else if (event.key === 'ArrowUp') { event.preventDefault(); nudge(event.shiftKey ? 10 : 1) }
        else if (event.key === 'ArrowDown') { event.preventDefault(); nudge(event.shiftKey ? -10 : -1) }
      }} />
      {unit && <span>{unit}</span>}</div>
    {(problem || hint) && <small id={`${name}-help`} className={problem ? 'field-error' : 'field-hint'}>{problem || hint}</small>}
    {range && <input className="value-range" type="range" min={min} max={top} step={step} value={Math.min(value, top)}
      style={{ '--position': `${Math.max(0, Math.min(100, (value - min) / (top - min) * 100))}%` } as React.CSSProperties}
      onChange={(event) => { setDraft(null); onChange(name, Math.min(max, Number(event.target.value))) }} aria-label={label} />}
  </div>
}

export function Simulation({ input, onInput, method, setMethod, onReset, composition }: {
  input: RunoffInput; onInput: (input: RunoffInput) => void; method: Method; setMethod: (method: Method) => void; onReset: () => void
  composition?: { effective_coefficient: number; effective_curve_number: number; remainder_pct: number }
}) {
  const [showComposition, setComposition] = useState(false)
  const remainder = Math.max(0, 100 - input.impervious_pct - input.vegetation_pct)
  function update(field: NumericField, value: number) {
    const next = { ...input, [field]: value }
    if (field === 'duration_minutes' || field === 'intensity_mm_h') {
      next.precipitation_mm = Number((next.duration_minutes * next.intensity_mm_h / 60).toFixed(2))
    }
    onInput(next)
  }
  return <section className="card simulation">
    <CardHeader title="Parámetros" subtitle="Ajusta el evento de lluvia" icon={<Settings2 size={18} />} />
    <div className="simulation-body">
      <div className="field-caption">Método de escorrentía</div>
      <div className="segmented" role="group" aria-label="Método de escorrentía">
        <button type="button" className={method === 'rational' ? 'selected' : ''} onClick={() => setMethod('rational')} aria-pressed={method === 'rational'}>Racional</button>
        <button type="button" className={method === 'scs_cn' ? 'selected' : ''} onClick={() => setMethod('scs_cn')} aria-pressed={method === 'scs_cn'}>SCS-CN</button>
      </div>
      <NumberField name="intensity_mm_h" value={input.intensity_mm_h} onChange={update} range />
      <NumberField name="duration_minutes" value={input.duration_minutes} onChange={update} range />
      <NumberField name="precipitation_mm" value={input.precipitation_mm} onChange={update} />
      <div className="input-divider" />
      {Math.abs(input.precipitation_mm - input.intensity_mm_h * input.duration_minutes / 60) > 0.02 && <p className="muted compact">El acumulado se editó por separado. El pico racional usa la intensidad ingresada.</p>}
      <NumberField name={method === 'rational' ? 'runoff_coefficient' : 'curve_number'} value={method === 'rational' ? input.runoff_coefficient : input.curve_number} onChange={update} />
      {method === 'scs_cn' && <label className="select-field">Humedad antecedente
        <select value={input.moisture} onChange={(event) => onInput({ ...input, moisture: event.target.value as RunoffInput['moisture'] })}>
          <option value="dry">Seca (I)</option><option value="normal">Normal (II)</option><option value="wet">Húmeda (III)</option>
        </select>
      </label>}
      {method === 'scs_cn' && <NumberField name="initial_abstraction_ratio" value={input.initial_abstraction_ratio} onChange={update} />}
      <button className="text-button composition-toggle" type="button" onClick={() => setComposition(!showComposition)} aria-expanded={showComposition}>
        {showComposition ? 'Ocultar configuración del área' : 'Configurar área y cobertura'} <ArrowRight size={14} />
      </button>
      {showComposition && <div className="composition">
        <NumberField name="area_km2" value={input.area_km2} onChange={update} hint="Área sobre la que se calculan el caudal pico y el volumen." />
        <NumberField name="concentration_minutes" value={input.concentration_minutes} onChange={update} hint="Tiempo que tarda en llegar a la salida el agua del punto más lejano." />
        <NumberField name="impervious_pct" value={input.impervious_pct} onChange={update} range maxOverride={100 - input.vegetation_pct} />
        <NumberField name="vegetation_pct" value={input.vegetation_pct} onChange={update} range maxOverride={100 - input.impervious_pct} />
        <div className="composition-bar" aria-label={`Composición del área: ${format(input.impervious_pct, 0)} % impermeable, ${format(input.vegetation_pct, 0)} % vegetación, ${format(remainder, 0)} % resto`}>
          <i style={{ width: `${input.impervious_pct}%`, background: '#8a8f98' }} />
          <i style={{ width: `${input.vegetation_pct}%`, background: '#4f9d69' }} />
          <i style={{ width: `${remainder}%`, background: '#c9b48a' }} />
        </div>
        <dl className="composition-legend">
          <dt><i style={{ background: '#8a8f98' }} />Impermeable</dt><dd>{format(input.impervious_pct, 0)} % · C 0,90 · CN 98</dd>
          <dt><i style={{ background: '#4f9d69' }} />Vegetación</dt><dd>{format(input.vegetation_pct, 0)} % · C 0,20 · CN 61</dd>
          <dt><i style={{ background: '#c9b48a' }} />Resto del área</dt><dd>{format(remainder, 0)} % · {method === 'rational' ? `C ${format(input.runoff_coefficient, 2)}` : `CN ${format(input.curve_number, 0)}`} (arriba)</dd>
          {composition && <><dt><b>Valor ponderado</b></dt><dd><b>{method === 'rational' ? `C = ${format(composition.effective_coefficient, 2)}` : `CN = ${format(composition.effective_curve_number, 1)}`}</b></dd></>}
        </dl>
        <p>El resultado usa el promedio ponderado por área de las tres partes. Los valores de C y CN de la superficie impermeable y de la vegetación son típicos de referencia y no se editan aquí.</p>
      </div>}
      <button type="button" className="button reset-button" onClick={onReset}>Restablecer parámetros</button>
    </div>
  </section>
}

export const scenarios = [
  { id: 'reference', name: 'De referencia', label: 'Referencia', color: '#15a99e', changes: {} },
  { id: 'low', name: 'Lluvia de baja intensidad', label: 'Baja', color: '#82c1c7', changes: { intensity_mm_h: 12 } },
  { id: 'moderate', name: 'Lluvia moderada', label: 'Moderada', color: '#54aebd', changes: { intensity_mm_h: 28 } },
  { id: 'high', name: 'Lluvia intensa', label: 'Intensa', color: '#3795b1', changes: { intensity_mm_h: 70 } },
  { id: 'extraordinary', name: 'Precipitación extraordinaria', label: 'Extraordinaria', color: '#355f99', changes: { intensity_mm_h: 115 } },
  { id: 'urban', name: 'Incremento de urbanización', label: 'Urbanización', color: '#7f73b6', changes: { impervious_pct: 50, vegetation_pct: 15 } },
  { id: 'impervious', name: 'Más superficies impermeables', label: 'Impermeable', color: '#996ca8', changes: { impervious_pct: 70, vegetation_pct: 10 } },
  { id: 'vegetation', name: 'Recuperación de cobertura vegetal', label: 'Vegetación', color: '#409f77', changes: { impervious_pct: 10, vegetation_pct: 65 } },
  { id: 'permeable', name: 'Superficies permeables', label: 'Permeable', color: '#579d87', changes: { impervious_pct: 5, vegetation_pct: 30, runoff_coefficient: 0.33, curve_number: 67 } },
] as const

export function scenarioInput(base: RunoffInput, scenario: typeof scenarios[number]): RunoffInput {
  const input = { ...base, ...scenario.changes }
  if ('intensity_mm_h' in scenario.changes) input.precipitation_mm = Number((input.intensity_mm_h * input.duration_minutes / 60).toFixed(2))
  return input
}

export type ScenarioResult = { scenario: typeof scenarios[number]; input: RunoffInput; result: Runoff }
type Metric = 'volume_m3' | 'peak_m3_s' | 'runoff_mm'
const metrics: Record<Metric, { label: string; unit: string }> = {
  volume_m3: { label: 'Volumen de escorrentía', unit: 'm³' },
  peak_m3_s: { label: 'Caudal pico estimado', unit: 'm³/s' },
  runoff_mm: { label: 'Lámina de escorrentía', unit: 'mm' },
}

export function Table({ rows, columns }: { rows: Record<string, unknown>[]; columns: [string, string][] }) {
  return <div className="table-scroll"><table><thead><tr>{columns.map(([key, label]) => <th key={key} scope="col">{label}</th>)}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={index}>{columns.map(([key]) =>
      <td key={key}>{typeof row[key] === 'number' ? format(row[key] as number, 3) : row[key] == null ? '—' : String(row[key])}</td>,
    )}</tr>)}</tbody></table></div>
}

export function Comparison({ rows, method, detailed, onOpen }: { rows: ScenarioResult[]; method: Method; detailed?: boolean; onOpen: () => void }) {
  const [metric, setMetric] = useState<Metric>('volume_m3')
  const [chartError, setChartError] = useState('')
  const chart = useRef<HTMLDivElement>(null)
  async function exportChart() {
    if (!chart.current) return
    setChartError('')
    try {
      const capture = (await import('html2canvas')).default
      const canvas = await capture(chart.current, {
        backgroundColor: getComputedStyle(chart.current).getPropertyValue('--card').trim(),
        logging: false,
        scale: 2,
      })
      canvas.toBlob((blob) => {
        if (blob) saveLocal(blob, 'hydropamplona-comparacion.png')
        else setChartError('No se pudo generar la gráfica en PNG.')
      })
    } catch {
      setChartError('No se pudo generar la gráfica en PNG.')
    }
  }
  const values = detailed ? rows : rows.filter((row) => ['low', 'moderate', 'high', 'extraordinary'].includes(row.scenario.id))
  const max = Math.max(1, ...values.map((item) => item.result[method][metric] ?? 0))
  return <section className="card">
    <CardHeader title="Comparación de escenarios" subtitle={detailed ? 'Sensibilidad a la lluvia y a cambios de cobertura' : 'Respuesta de escorrentía por intensidad'} icon={<BarChart3 size={19} />}>
      {detailed ? <div className="action-row"><select aria-label="Variable de la gráfica" value={metric} onChange={(event) => setMetric(event.target.value as Metric)}>{Object.entries(metrics).map(([id, option]) => <option key={id} value={id}>{option.label}</option>)}</select>
        <button type="button" className="button button-small" disabled={!values.length} onClick={() => void exportChart()}><ArrowDownToLine size={15} />Gráfica PNG</button></div>
        : <button type="button" className="text-button" onClick={onOpen}>Ver escenarios <ArrowRight size={15} /></button>}
    </CardHeader>
    <div className="panel-body comparison">
      {values.length ? <>
        <div ref={chart} className="comparison-capture">
          <div className="chart-caption">{metrics[metric].label} · {metrics[metric].unit} · {method === 'rational' ? 'Racional' : 'SCS-CN'}</div>
          <div className="bar-chart" role="list" aria-label={metrics[metric].label}>
          {values.map(({ scenario, result }) => {
            const value = result[method][metric]
            return <div className="bar-row" role="listitem" key={scenario.id}><span>{detailed ? scenario.name : scenario.label}</span><div className="bar-track"><i style={{ width: `${(value ?? 0) * 100 / max}%`, backgroundColor: scenario.color }} /></div><b>{format(value, 2)}</b></div>
          })}
          </div>
        </div>
        {chartError && <Notice warning>{chartError}</Notice>}
        {detailed && <Table columns={[
          ['escenario', 'Escenario'], ['lluvia_mm', 'Lluvia (mm)'], ['pico_m3_s', 'Pico (m³/s)'], ['volumen_m3', 'Volumen (m³)'], ['escorrentia_mm', 'Escorrentía (mm)'],
        ]} rows={scenarioRows(rows, method)} />}
      </> : <p className="muted">Calculando los escenarios de comparación…</p>}
    </div>
  </section>
}

export function scenarioRows(rows: ScenarioResult[], method: Method) {
  return rows.map(({ scenario, input, result }) => ({
    escenario: scenario.name,
    lluvia_mm: input.precipitation_mm,
    pico_m3_s: result[method].peak_m3_s,
    volumen_m3: result[method].volume_m3,
    escorrentia_mm: result[method].runoff_mm,
    perdidas_mm: result[method].losses_mm,
  }))
}

export function Precipitation({ rain, data, source, busy, error, band, setBand, cell, setCell, power, setPower, onFile, onDemo, onBasin, onCalculate, onInterval, onApply, setOverlay }: {
  rain: RainResult | null; data: RainData | null; source: string; busy: boolean; error: string;
  band: number; setBand: (band: number) => void; cell: number; setCell: (cell: number) => void;
  power: number; setPower: (power: number) => void; onFile: (file: File) => void; onDemo: () => void;
  onBasin: (file: File) => void; onCalculate: () => void; onInterval: (timestamp: string) => void; onApply: (amount: number) => void;
  setOverlay: (overlay: 'thiessen' | 'isohyets') => void
}) {
  const group = new Map<string, { depth: number; count: number }>()
  for (const row of data?.records ?? []) {
    if (!row.timestamp) continue
    const interval = group.get(row.timestamp) ?? { depth: 0, count: 0 }
    interval.depth += row.precipitation_mm
    interval.count += 1
    group.set(row.timestamp, interval)
  }
  const intervals = [...group.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([timestamp, { depth, count }]) => ({
    timestamp, mm: depth / count, count,
  }))
  const columns = intervals.slice(-48)
  const max = Math.max(1, ...columns.map((row) => row.mm))
  return <div className="module-stack">
    <section className="card">
      <CardHeader title="Análisis de precipitación" subtitle="Estima la lluvia media sobre el área de estudio" icon={<CloudRain size={19} />} />
      <div className="panel-body module-stack">
        <div className="action-row">
          <FileInput label="Importar CSV o Excel" accept=".csv,.xlsx" disabled={busy} onFile={onFile} />
          <FileInput label="Importar cuenca GeoJSON" accept=".geojson,.json" disabled={busy} onFile={onBasin} />
          <button className="button" type="button" disabled={busy} onClick={onDemo}><FlaskConical size={16} /> Cargar muestra sintética</button>
        </div>
        <p className="muted compact">Columnas requeridas: <code>id</code>, <code>longitude</code>, <code>latitude</code> y <code>precipitation_mm</code>. Agrega <code>timestamp</code> en ISO 8601, sin zona horaria, para ver el historial. Registra la lluvia de cada intervalo en mm. El análisis utiliza únicamente la fecha y hora seleccionadas.</p>
        {source && <Notice>{source}</Notice>}
        {error && <Notice warning>{error}</Notice>}
        {intervals.length > 0 && <div className="action-row">
          <label className="select-field">Fecha y hora de análisis
            <select disabled={busy} value={data?.timestamp ?? intervals.at(-1)?.timestamp} onChange={(event) => onInterval(event.target.value)}>
              {[...intervals].reverse().map(({ timestamp, count }) => <option key={timestamp} value={timestamp}>{timestamp.replace('T', ' ')} · {count} {count === 1 ? 'punto' : 'puntos'}</option>)}
            </select>
          </label>
        </div>}
        <div className="action-row precipitation-parameters">
          <label>Tamaño de celda (m)<input type="number" min="50" step="50" value={cell} onChange={(event) => setCell(Number(event.target.value))} /></label>
          <label>Intervalo de isoyetas (mm)<input type="number" min="0.1" step="0.1" value={band} onChange={(event) => setBand(Number(event.target.value))} /></label>
          <label>Potencia IDW<input type="number" min="0.1" max="10" step="0.1" value={power} onChange={(event) => setPower(Number(event.target.value))} /></label>
          <button className="button button-primary" type="button" disabled={busy || !data?.stations.length} onClick={onCalculate}><Calculator size={16} />{busy ? 'Procesando…' : 'Calcular precipitación'}</button>
        </div>
        {!!data?.stations.length && <Table rows={data.stations as unknown as Record<string, unknown>[]} columns={[['id', 'Punto'], ['longitude', 'Longitud'], ['latitude', 'Latitud'], ['precipitation_mm', 'Precipitación (mm)']]} />}
      </div>
    </section>
    {rain && <section className="card">
      <CardHeader title="Comparación de métodos" subtitle={`Área analizada ${format(rain.area_km2, 3)} km² · celda IDW ${format(rain.grid_cell_size_m)} m${data?.timestamp ? ` · ${data.timestamp.replace('T', ' ')}` : ''}`} icon={<BarChart3 size={19} />} />
      <div className="panel-body module-stack">
        <div className="rain-methods">
          {([
            ['Promedio aritmético', rain.arithmetic_mm, null],
            ['Thiessen', rain.thiessen_mm, 'thiessen'],
            ['Isoyetas · IDW', rain.isohyet_mm, 'isohyets'],
          ] as const).map(([name, value, overlay]) => <div className="method-cell" key={name}><span>{name}</span><strong>{format(value, 2)} <small>mm</small></strong>
            <span className="method-meter" aria-hidden="true"><i style={{ width: `${value / Math.max(1, rain.arithmetic_mm, rain.thiessen_mm, rain.isohyet_mm) * 100}%` }} /></span>
            <div>{overlay && <button type="button" className="text-button" onClick={() => setOverlay(overlay)}>Ver capa</button>}
              <button type="button" className="text-button" onClick={() => onApply(value)}>Usar lluvia <ArrowRight size={13} /></button></div></div>)}
        </div>
        <details className="calculation-detail"><summary>Áreas de influencia de Thiessen</summary><Table rows={rain.thiessen_areas} columns={[['station_id', 'Punto'], ['precipitation_mm', 'Precipitación (mm)'], ['area_km2', 'Área (km²)'], ['weight', 'Peso'], ['contribution_mm', 'Aporte (mm)']]} /></details>
        <details className="calculation-detail"><summary>Áreas entre isoyetas</summary><Table rows={rain.isohyet_areas} columns={[['lower_mm', 'Desde (mm)'], ['upper_mm', 'Hasta (mm)'], ['area_km2', 'Área (km²)'], ['representative_mm', 'Representante (mm)'], ['contribution_mm', 'Aporte (mm)']]} /></details>
      </div>
    </section>}
    {columns.length > 0 && <section className="card">
      <CardHeader title="Hietograma" subtitle="Media aritmética de lluvia (mm) por intervalo · hasta 48 marcas recientes" icon={<BarChart3 size={19} />} />
      <div className="panel-body module-stack">
        <div className="hyetogram" aria-label="Hietograma en milímetros por intervalo" role="list">
          {columns.map(({ timestamp, mm }) => <div role="listitem" key={timestamp} className="hyetogram-column" title={`${timestamp.replace('T', ' ')} · ${format(mm, 2)} mm`} aria-label={`${timestamp} · ${format(mm, 2)} milímetros`}>
            <i style={{ height: `${mm * 100 / max}%` }} />
          </div>)}
        </div>
        <Table rows={columns} columns={[['timestamp', 'Fecha y hora'], ['mm', 'Precipitación (mm)'], ['count', 'Puntos']]}/>
      </div>
    </section>}
  </div>
}

export function Methodology({ result }: { result: Runoff | null }) {
  const balances = [
    { method: 'Racional', balance: result?.rational.water_balance },
    { method: 'SCS-CN', balance: result?.scs_cn.water_balance },
  ].flatMap(({ method, balance }) => balance ? [{
    method, residual: balance.residual_m3, relative: balance.relative_error * 100,
    status: balance.within_tolerance ? 'Dentro de tolerancia' : 'Fuera de tolerancia',
  }] : [])
  return <section className="card">
    <CardHeader title="Memoria de cálculo" subtitle="Ecuaciones, supuestos y variables intermedias" icon={<BookOpen size={19} />} />
    <div className="panel-body methodology">
      <h3>Precipitación media</h3>
      <p>El promedio aritmético asigna el mismo peso a cada registro. Thiessen asigna a cada punto su proporción del área de la cuenca. Para isoyetas, se interpola por IDW y se ponderan las franjas entre isoyetas según su área recortada. Las áreas se calculan en coordenadas proyectadas.</p>
      <h3>Método racional</h3>
      <p className="formula">Qp = C · i · A / 3,6</p>
      <p>El caudal pico se expresa en m³/s para la intensidad <i>i</i> en mm/h y el área <i>A</i> en km². El coeficiente <i>C</i> es adimensional. La estimación de volumen usa una abstracción proporcional, <i>C · P</i>. La intensidad de diseño debe corresponder al tiempo de concentración.</p>
      <h3>Método SCS-CN</h3>
      <p className="formula">S = 25&nbsp;400 / CN − 254 · Iₐ = λ S · Q = (P − Iₐ)² / (P − Iₐ + S)</p>
      <p><i>S</i>, <i>Iₐ</i>, <i>P</i> y <i>Q</i> se expresan en mm. El valor inicial de λ es 0,20. Si <i>P</i> ≤ <i>Iₐ</i>, la escorrentía es cero. Las pérdidas agregan abstracciones y retención. El volumen equivale a <i>Q · A · 1&nbsp;000</i> en m³. El cálculo de pico requiere una hipótesis de transformación temporal.</p>
      {balances.length > 0 && <>
        <h3>Balance de agua del evento</h3>
        <Table rows={balances} columns={[[ 'method', 'Método' ], ['residual', 'Residuo (m³)'], ['relative', 'Error relativo (%)'], ['status', 'Cierre numérico']]} />
      </>}
      {result && <details className="calculation-detail"><summary>Resultados intermedios de la ejecución actual</summary><pre>{JSON.stringify(result, null, 2)}</pre></details>}
      <h3>Referencias</h3>
      <ul><li><a target="_blank" rel="noreferrer" href="https://www.nrcs.usda.gov/resources/guides-and-instructions/urban-hydrology-for-small-watersheds-tr-55">USDA SCS. Urban Hydrology for Small Watersheds, TR-55.</a></li>
      <li><a target="_blank" rel="noreferrer" href="https://www.fhwa.dot.gov/engineering/hydraulics/pubs/10009/10009.pdf">FHWA. Urban Drainage Design Manual, HEC-22.</a></li></ul>
      <Notice>Los resultados son estimaciones hidrológicas de evento. Un pronóstico de inundación requiere un modelo hidráulico calibrado y validado.</Notice>
    </div>
  </section>
}

export function Terrain({ terrain, file, busy, error, onFile, onLoad, source, contours, setContours }: {
  terrain: TerrainResult | null; file: File | null; busy: boolean; error: string; onFile: (file: File) => void
  onLoad: (source: TerrainSource) => void; source: TerrainSource; contours: boolean; setContours: (value: boolean) => void
}) {
  const [exportError, setExportError] = useState('')
  const [choice, setChoice] = useState<TerrainSource>(source)
  async function exportRaster(layer: string) {
    setExportError('')
    const body = file ? new FormData() : undefined
    if (body && file) body.set('file', file)
    const path = file ? `/api/terrain/${layer}` : `/api/terrain/${layer}?fuente=${source}`
    try { await download(path, `hydropamplona-${file ? 'dem' : source}-${layer}.tif`, body) }
    catch (error) { setExportError((error as Error).message) }
  }
  const conditioning = terrain?.conditioning
  const summary = terrain ? [
    ['Elevación mínima (m)', terrain.min_elevation_m], ['Elevación máxima (m)', terrain.max_elevation_m],
    ['Pendiente media (°)', terrain.mean_slope_deg], ['Celdas válidas', terrain.valid_cells],
    ['Área contribuyente máxima (km²)', terrain.largest_contributing_area_km2], ['Celdas de salida D8 (borde o sin datos)', terrain.outlet_cells],
    ...(conditioning?.conditioned ? [
      ['Acondicionamiento', conditioning.method],
      ['Celdas quemadas / profundidad (m)', `${conditioning.burned_cells ?? 0} / ${conditioning.burn_depth_m ?? 0}`],
      ['Celdas rellenadas / relleno máximo (m)', `${conditioning.filled_cells ?? 0} / ${(conditioning.max_fill_m ?? 0).toFixed(1)}`],
    ] : [['Acondicionamiento', 'Ninguno: D8 sobre el DEM original']]),
  ].map(([indicador, valor]) => ({ indicador, valor })) : []
  return <section className="card">
    <CardHeader title="Relieve y flujo superficial" subtitle="Modelo digital de elevación y derivadas topográficas" icon={<Mountain size={19} />} />
    <div className="panel-body module-stack">
      <label className="action-row">
        Modelo de terreno integrado
        <select aria-label="Modelo de terreno integrado" value={choice} disabled={busy} onChange={(event) => setChoice(event.target.value as TerrainSource)}>
          <option value="municipio">Municipio y cuenca alta · Copernicus DSM 30 m</option>
          <option value="cabecera">Cabecera urbana · DTM IGAC 1:1000 a 4 m</option>
        </select>
      </label>
      <div className="action-row">
        <button type="button" className="button button-primary" disabled={busy} onClick={() => onLoad(choice)}><Layers3 size={16} />{busy ? 'Procesando terreno…' : 'Procesar terreno seleccionado'}</button>
        <FileInput label="Importar DEM GeoTIFF" accept=".tif,.tiff" disabled={busy} onFile={onFile} />
      </div>
      {error && <Notice warning>{error}</Notice>}
      {exportError && <Notice warning>{exportError}</Notice>}
      {terrain && <>
        {terrain.dem && <Notice>{terrain.dem.description}{terrain.dem.streams ? ` Cauces quemados: ${terrain.dem.streams}.` : ''}</Notice>}
        <Table rows={summary} columns={[['indicador', 'Indicador'], ['valor', 'Valor']]} />
        {Boolean(terrain.contours) && <label className="checkbox"><input type="checkbox" checked={contours} onChange={(event) => setContours(event.target.checked)} /> Mostrar curvas de nivel</label>}
        <div className="action-row">{[['elevation', 'Elevación'], ['slope', 'Pendiente'], ['direction', 'Dirección D8'], ['accumulation', 'Acumulación'], ['conditioned', 'DEM acondicionado']].map(([layer, label]) =>
          <button type="button" className="button button-small" key={layer} onClick={() => void exportRaster(layer)}><ArrowDownToLine size={15} />{label}</button>,
        )}</div>
      </>}
      <Notice>Las trayectorias D8 indican hacia dónde escurre el terreno a escala de celda y se calculan sobre un DEM acondicionado (relleno de depresiones y quema de cauces IGAC). La acumulación es un área contribuyente topográfica, no una inundación. El DTM de la cabecera solo cubre el casco urbano: las cuencas que nacen fuera quedan cortadas en su borde.</Notice>
    </div>
  </section>
}

export function Learning() {
  const [status, setStatus] = useState<'empty' | 'loading' | 'loaded'>('empty')
  const [result, setResult] = useState<Record<string, unknown> | null>(null)
  const [error, setError] = useState('')
  async function train() {
    setError('')
    setStatus('loading')
    try { setResult(await api('/api/learning')); setStatus('loaded') }
    catch (error) { setError((error as Error).message); setStatus('empty') }
  }
  const names: Record<string, string> = { linear_regression: 'Regresión lineal', random_forest: 'Random Forest', xgboost: 'XGBoost' }
  const models = result?.metrics
  const rows = Array.isArray(models) ? models : models && typeof models === 'object'
    ? Object.entries(models).map(([model, values]) => ({ model: names[model] ?? model, ...(typeof values === 'object' && values ? values : {}) })) : []
  return <section className="card">
    <CardHeader title="Modelos de aprendizaje automático" subtitle="Evaluación sobre escenarios sintéticos" icon={<BrainCircuit size={19} />} />
    <div className="panel-body module-stack">
      <Notice>La referencia se genera con un modelo hidrológico sobre escenarios sintéticos. Las métricas cuantifican el ajuste a ese conjunto, sin validación de campo.</Notice>
      <div className="action-row"><button type="button" className="button button-primary" disabled={status === 'loading'} onClick={() => void train()}><BrainCircuit size={16} />{status === 'loading' ? 'Evaluando modelos…' : 'Ejecutar evaluación'}</button></div>
      {error && <Notice warning>{error}</Notice>}
      {result && <>
        {rows.length > 0 && <Table rows={rows} columns={[['model', 'Modelo'], ['mae_mm', 'MAE (mm)'], ['rmse_mm', 'RMSE (mm)'], ['r2', 'R²']]} />}
        <details className="calculation-detail"><summary>Detalles de la evaluación</summary><pre>{JSON.stringify(result, null, 2)}</pre></details>
      </>}
    </div>
  </section>
}

export function Reports({ rows, geography, method, runoff, rain }: { rows: ScenarioResult[]; geography?: Geography; method: Method; runoff: Runoff | null; rain: RainResult | null }) {
  const [dataset, setDataset] = useState('escenarios')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState('')
  const reportRows = dataset === 'thiessen' ? rain?.thiessen_areas ?? []
    : dataset === 'isoyetas' ? rain?.isohyet_areas ?? [] : scenarioRows(rows, method)
  const datasetName = dataset === 'thiessen' ? 'Áreas de Thiessen' : dataset === 'isoyetas' ? 'Franjas de isoyetas'
    : `Escenarios · ${method === 'rational' ? 'Método racional' : 'Método SCS-CN'}`
  async function report(format: string) {
    setError('')
    setLoading(format)
    try { await download(`/api/export/${format}`, `hydropamplona.${format}`, {
      title: `HydroPamplona AI · ${datasetName}`,
      rows: reportRows, geography,
    }) }
    catch (error) { setError((error as Error).message) }
    finally { setLoading('') }
  }
  return <section className="card">
    <CardHeader title="Exportar resultados" subtitle="Informes, tablas y capas de análisis" icon={<ArrowDownToLine size={19} />} />
    <div className="panel-body module-stack">
      <label className="select-field report-dataset">Datos de la tabla o informe
        <select value={dataset} onChange={(event) => setDataset(event.target.value)}>
          <option value="escenarios">Comparación de escenarios</option>
          <option value="thiessen" disabled={!rain}>Áreas de Thiessen</option>
          <option value="isoyetas" disabled={!rain}>Franjas de isoyetas</option>
        </select>
      </label>
      <div className="report-options">
        {[
          ['pdf', 'Informe técnico', 'Resumen de los resultados seleccionados'],
          ['xlsx', 'Excel', 'Tabla para hoja de cálculo'],
          ['csv', 'CSV', 'Tabla de resultados con formato abierto'],
          ['geojson', 'GeoJSON', 'Capas activas de precipitación o cuenca'],
          ['gpkg', 'GeoPackage', 'Capas activas para QGIS'],
        ].map(([extension, name, description]) => <div className="report-option" key={extension}>
          <FileSpreadsheet size={21} /><div><strong>{name}</strong><span>{description}</span></div>
          <button type="button" className="button button-small" disabled={!!loading || (['gpkg', 'geojson'].includes(extension) ? !geography : !reportRows.length)} onClick={() => void report(extension)}
            aria-label={`Descargar ${name}`}>{loading === extension ? '…' : <ArrowDownToLine size={16} />}</button>
        </div>)}
        <div className="report-option"><Waves size={21} /><div><strong>Memoria de cálculo</strong><span>Resultados e intermedios en JSON</span></div>
          <button type="button" className="button button-small" aria-label="Descargar memoria de cálculo" disabled={!runoff} onClick={() => {
            saveLocal(new Blob([JSON.stringify(runoff, null, 2)], { type: 'application/json' }), 'memoria-calculo.json')
          }}><ArrowDownToLine size={16} /></button></div>
      </div>
      {error && <Notice warning>{error}</Notice>}
    </div>
  </section>
}

export function normalizeBasin(candidate: unknown): Basin {
  if (!candidate || typeof candidate !== 'object' || !('type' in candidate)) throw new Error('El archivo debe contener un GeoJSON válido.')
  if (candidate.type === 'Polygon' || candidate.type === 'MultiPolygon') return candidate as Basin
  if (candidate.type === 'Feature' && 'geometry' in candidate) {
    normalizeBasin(candidate.geometry)
    return candidate as Basin
  }
  if (candidate.type === 'FeatureCollection' && 'features' in candidate && Array.isArray(candidate.features) && candidate.features.length === 1) {
    return normalizeBasin(candidate.features[0])
  }
  throw new Error('Importa un único polígono o multipolígono en WGS 84 (longitud, latitud).')
}
