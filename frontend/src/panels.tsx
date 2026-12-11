import React, { useEffect, useRef, useState } from 'react'
import {
  ArrowDownToLine, ArrowRight, BarChart3, BookOpen, BrainCircuit, Calculator, CloudRain, FileSpreadsheet,
  FileUp, FlaskConical, Info, Layers3, Mountain, Waves,
} from 'lucide-react'
import { api, download, format, saveLocal } from './api'
import { NumericField } from './fields'
import { IdeamEventPicker, IdeamStations, ObservedHyetograph } from './IdeamData'
import type { Basin, DesignStormSettings, Geography, Method, RainData, RainResult, Runoff, RunoffInput, TerrainResult, TerrainSource } from './types'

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

export const scenarios = [
  { id: 'reference', name: 'De referencia', label: 'Referencia', color: '#3fae8a', changes: {} },
  { id: 'low', name: 'Lluvia de baja intensidad', label: 'Baja', color: '#94d5e8', changes: { intensity_mm_h: 12 } },
  { id: 'moderate', name: 'Lluvia moderada', label: 'Moderada', color: '#5bbcd8', changes: { intensity_mm_h: 28 } },
  { id: 'high', name: 'Lluvia intensa', label: 'Intensa', color: '#2fa3c4', changes: { intensity_mm_h: 70 } },
  { id: 'extraordinary', name: 'Precipitación extraordinaria', label: 'Extraordinaria', color: '#176a87', changes: { intensity_mm_h: 115 } },
  { id: 'urban', name: 'Incremento de urbanización', label: 'Urbanización', color: '#7d8a86', changes: { impervious_pct: 50, vegetation_pct: 15 } },
  { id: 'impervious', name: 'Más superficies impermeables', label: 'Impermeable', color: '#46524f', changes: { impervious_pct: 70, vegetation_pct: 10 } },
  { id: 'vegetation', name: 'Recuperación de cobertura vegetal', label: 'Vegetación', color: '#3a8a5c', changes: { impervious_pct: 10, vegetation_pct: 65 } },
  { id: 'permeable', name: 'Superficies permeables', label: 'Permeable', color: '#7cc49a', changes: { impervious_pct: 5, vegetation_pct: 30, runoff_coefficient: 0.33, curve_number: 67 } },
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

/** Decimales por tipo de columna: volúmenes enteros, láminas y caudales con 2, porcentajes con 1. */
function digitsFor(key: string) {
  if (/_m3$|^volumen/.test(key)) return 0
  if (/_pct$|pct_/.test(key)) return 1
  if (/_mm$|_m3_s$|_mm_h$|^pico/.test(key)) return 2
  return 3
}

export function Table({ rows, columns }: { rows: Record<string, unknown>[]; columns: [string, string][] }) {
  return <div className="table-scroll"><table><thead><tr>{columns.map(([key, label]) => <th key={key} scope="col">{label}</th>)}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={index}>{columns.map(([key]) =>
      <td key={key}>{typeof row[key] === 'number' ? format(row[key] as number, digitsFor(key)) : row[key] == null ? '—' : String(row[key])}</td>,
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
            return <div className="bar-row" role="listitem" key={scenario.id}><span>{detailed ? scenario.name : scenario.label}</span><div className="bar-track"><i style={{ width: `${(value ?? 0) * 100 / max}%`, backgroundColor: scenario.color }} /></div><b>{format(value, metric === 'volume_m3' ? 0 : 2)}</b></div>
          })}
          </div>
        </div>
        {chartError && <Notice warning>{chartError}</Notice>}
        {detailed && <Table columns={[
          ['escenario', 'Escenario'], ['impermeable_pct', 'Impermeable (%)'], ['lluvia_mm', 'Lluvia (mm)'], ['coef_Q_P', 'Q/P'], ['pico_m3_s', 'Pico (m³/s)'], ['volumen_m3', 'Volumen (m³)'], ['escorrentia_mm', 'Escorrentía (mm)'],
        ]} rows={scenarioRows(rows, method)} />}
      </> : <p className="muted">Calculando los escenarios de comparación…</p>}
    </div>
  </section>
}

export function scenarioRows(rows: ScenarioResult[], method: Method) {
  const round = (value: number | null | undefined, digits: number) => value == null ? null : Number(value.toFixed(digits))
  return rows.map(({ scenario, input, result }) => ({
    escenario: scenario.name,
    impermeable_pct: round(input.impervious_pct, 1),
    vegetacion_pct: round(input.vegetation_pct, 1),
    lluvia_mm: round(input.precipitation_mm, 2),
    escorrentia_mm: round(result[method].runoff_mm, 3),
    coef_Q_P: round(input.precipitation_mm > 0 ? result[method].runoff_mm / input.precipitation_mm : 0, 3),
    pico_m3_s: round(result[method].peak_m3_s, 3),
    volumen_m3: round(result[method].volume_m3, 1),
  }))
}

export function Precipitation({ rain, data, source, busy, error, band, setBand, cell, setCell, power, setPower, onFile, onDemo, onIdeam, onBasin, onCalculate, onInterval, onApply, setOverlay }: {
  rain: RainResult | null; data: RainData | null; source: string; busy: boolean; error: string;
  band: number; setBand: (band: number) => void; cell: number; setCell: (cell: number) => void;
  power: number; setPower: (power: number) => void; onFile: (file: File) => void; onDemo: () => void; onIdeam: (fecha: string) => void;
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
        <IdeamEventPicker busy={busy} current={data?.fecha} onLoad={onIdeam} />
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
        <div className="param-grid">
          <NumericField id="cell_size" label="Tamaño de celda IDW" unit="m" value={cell} min={10} max={5000} step={50} onChange={setCell}
            hint="Entre 10 y 5000 m. Celdas más pequeñas: isoyetas más suaves, cálculo más lento." />
          <NumericField id="band_width" label="Intervalo de isoyetas" unit="mm" value={band} min={0} positive max={1000} step={0.5} onChange={setBand}
            hint="Separación entre isoyetas; debe ser mayor que 0." />
          <NumericField id="idw_power" label="Potencia IDW" value={power} min={0} positive max={10} step={0.1} onChange={setPower}
            presets={[{ label: '1', value: 1 }, { label: '2 (usual)', value: 2 }, { label: '3', value: 3 }]}
            hint="Peso de la distancia: valores altos dan más peso a la estación más cercana." />
          <button className="button button-primary" type="button" disabled={busy || !data?.stations.length} onClick={onCalculate}><Calculator size={16} />{busy ? 'Procesando…' : 'Calcular precipitación'}</button>
        </div>
        {!!data?.excluidas?.length && <p className="muted compact">Sin registro completo ese año (no se usan): {data.excluidas.join(', ')}.</p>}
        {data?.hietograma_10min && <ObservedHyetograph data={data} />}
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
        <div className="rain-formulas">
          <div><b>Promedio aritmético</b><p className="formula">P̄ = (1/n) · Σ P<sub>i</sub></p><p className="muted compact">Válido con estaciones uniformes y relieve suave.</p></div>
          <div><b>Polígonos de Thiessen</b><p className="formula">P̄ = Σ (A<sub>i</sub> · P<sub>i</sub>) / A</p><p className="muted compact">A<sub>i</sub>: área de la cuenca más cercana a la estación i (mediatrices entre estaciones). Thiessen (1911).</p></div>
          <div><b>Isoyetas</b><p className="formula">P̄ = Σ (A<sub>j</sub> · P̄<sub>j</sub>) / A</p><p className="muted compact">A<sub>j</sub>: área entre dos isoyetas; P̄<sub>j</sub>: su valor medio. Isoyetas trazadas sobre una malla IDW, w = 1/d<sup>{format(power, 1)}</sup> (Shepard, 1968).</p></div>
        </div>
        <div className="action-row">
          <button type="button" className="button" onClick={() => setOverlay('thiessen')}>Ver polígonos de Thiessen en el mapa</button>
          <button type="button" className="button" onClick={() => setOverlay('isohyets')}>Ver isoyetas en el mapa</button>
        </div>
        <p className="muted compact">Referencias: Thiessen, A. H. (1911). Precipitation averages for large areas. <i>Monthly Weather Review</i>, 39(7), 1082-1089. Shepard, D. (1968). A two-dimensional interpolation function for irregularly-spaced data. <i>Proc. ACM National Conference</i>, 517-524. Chow, V. T., Maidment, D. R. y Mays, L. W. (1988). <i>Applied Hydrology</i>, §3.4. Monsalve Sáenz, G. (1999). <i>Hidrología en la ingeniería</i>, Escuela Colombiana de Ingeniería.</p>
        <details className="calculation-detail"><summary>Áreas de influencia de Thiessen</summary><Table rows={rain.thiessen_areas} columns={[['station_id', 'Punto'], ['precipitation_mm', 'Precipitación (mm)'], ['area_km2', 'Área (km²)'], ['weight', 'Peso'], ['contribution_mm', 'Aporte (mm)']]} /></details>
        <details className="calculation-detail"><summary>Áreas entre isoyetas</summary><Table rows={rain.isohyet_areas} columns={[['lower_mm', 'Desde (mm)'], ['upper_mm', 'Hasta (mm)'], ['area_km2', 'Área (km²)'], ['representative_mm', 'Representante (mm)'], ['contribution_mm', 'Aporte (mm)']]} /></details>
      </div>
    </section>}
    <IdeamStations />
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
    method, residual: Math.abs(balance.residual_m3) < 0.5 ? 0 : balance.residual_m3, relative: balance.relative_error * 100,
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
      <h3>Tormenta de diseño</h3>
      <p className="formula">i = K · T<sup>m</sup> / (t + c)<sup>n</sup> · h = 2P / T<sub>d</sub>, t<sub>a</sub> = r · T<sub>d</sub></p>
      <p>La curva IDF da la intensidad i (mm/h) para una duración t (min) y un período de retorno T (años). La tormenta se reparte en el tiempo como bloque uniforme, como hietograma sintético triangular (Yen y Chow, 1980) o con bloques alternos desde la IDF (Chow, Maidment y Mays, 1988, §14.4). El hidrograma de crecida convoluciona el exceso SCS-CN con el hidrograma unitario adimensional del NRCS (NEH 630, cap. 16).</p>
      <h3>Referencias</h3>
      <ol className="references">
        <li>Thiessen, A. H. (1911). Precipitation averages for large areas. <i>Monthly Weather Review</i>, 39(7), 1082-1089.</li>
        <li>Shepard, D. (1968). A two-dimensional interpolation function for irregularly-spaced data. <i>Proceedings of the 1968 ACM National Conference</i>, 517-524. doi:10.1145/800186.810616.</li>
        <li>Yen, B. C. y Chow, V. T. (1980). Design hyetographs for small drainage structures. <i>Journal of the Hydraulics Division, ASCE</i>, 106(6), 1055-1076.</li>
        <li>Chow, V. T., Maidment, D. R. y Mays, L. W. (1988). <i>Applied Hydrology</i>. McGraw-Hill. (Trad.: <i>Hidrología aplicada</i>, 1994.)</li>
        <li><a target="_blank" rel="noreferrer" href="https://www.nrcs.usda.gov/resources/guides-and-instructions/urban-hydrology-for-small-watersheds-tr-55">USDA SCS (1986). Urban Hydrology for Small Watersheds, TR-55, 2.ª ed.</a></li>
        <li>USDA NRCS. <i>National Engineering Handbook</i>, parte 630 (Hydrology), caps. 9, 10, 15 y 16.</li>
        <li><a target="_blank" rel="noreferrer" href="https://www.fhwa.dot.gov/engineering/hydraulics/library_arc.cfm?pub_number=22">FHWA (2024). Urban Drainage Design Manual, HEC-22, 4.ª ed.</a></li>
        <li>Neitsch, S. L., Arnold, J. G., Kiniry, J. R. y Williams, J. R. (2011). <i>SWAT Theoretical Documentation, Version 2009</i>. TR-406.</li>
        <li>Kirpich, Z. P. (1940). Time of concentration of small agricultural watersheds. <i>Civil Engineering</i>, 10(6), 362.</li>
        <li>Barnes, R., Lehman, C. y Mulla, D. (2014). Priority-flood. <i>Computers &amp; Geosciences</i>, 62, 117-127.</li>
        <li><a target="_blank" rel="noreferrer" href="https://normas.cra.gov.co/gestor/docs/resolucion_minviviendact_0330_2017.htm">MVCT (2017). Resolución 0330, Reglamento Técnico del Sector de Agua Potable y Saneamiento Básico (RAS).</a></li>
      </ol>
      <h3>Fuentes de datos</h3>
      <ul className="references">
        <li>Copernicus DEM GLO-30, doi:10.5270/ESA-c5d3d65. © DLR e.V. 2010-2014 y © Airbus 2014-2018, Copernicus/ESA.</li>
        <li>Zanaga, D. et al. (2022). ESA WorldCover 10 m 2021 v200. doi:10.5281/zenodo.7254221.</li>
        <li>IGAC. Cartografía básica 1:1000 y 1:25 000 de Pamplona (curvas de nivel, drenaje, edificaciones).</li>
        <li>IDEAM. Catálogo Nacional de Estaciones (CC BY-SA 4.0).</li>
        <li>IDEAM. Precipitación, registros de 10 min de estaciones automáticas. datos.gov.co, conjunto s54a-sgyg (CC BY-SA 4.0). Control de calidad e IDF indicativa en la plataforma (scripts/procesar_ideam.py).</li>
        <li>NASA POWER (Langley Research Center). Serie diaria de precipitación de la celda de Pamplona.</li>
      </ul>
      <h3>Créditos y cómo citar</h3>
      <p>El código de HydroPamplona fue desarrollado con asistencia de agentes de inteligencia artificial, bajo la dirección y revisión de su autor: <b>OpenAI Codex</b> (motor hidrológico y módulos científicos), <b>Google Antigravity</b> (interfaz y cartografía) y <b>Claude</b>, de Anthropic, mediante <b>Claude Code</b> (simulación 3D, exportación, hietograma triangular, curva IDF, integración de datos IDEAM e interfaz). Las ecuaciones provienen de las referencias citadas y se verifican con pruebas automáticas contra soluciones a mano; la responsabilidad del uso de los resultados es de quien los aplica.</p>
      <p className="muted compact">Cita sugerida: HydroPamplona AI. Laboratorio de hidrología urbana del río Pamplonita. Versión indicada en el pie de la página. Desarrollado con asistencia de OpenAI Codex, Google Antigravity y Claude (Anthropic, Claude Code). https://hydropamplona-ai-production.up.railway.app</p>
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
  // Se evalúa al abrir la página para que no aparezca vacía (la evaluación es determinista y tarda segundos).
  useEffect(() => { void train() }, [])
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

export function Reports({ rows, geography, method, runoff, rain, input, design }: { rows: ScenarioResult[]; geography?: Geography; method: Method; runoff: Runoff | null; rain: RainResult | null; input: RunoffInput; design?: DesignStormSettings }) {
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
      hydrology: input, method, dataset: datasetName, design,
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
          ['pdf', 'Informe técnico (PDF)', 'Memoria de cálculo: entradas, ecuaciones, hidrograma de crecida, validez y anexo'],
          ['xlsx', 'Excel', 'Parámetros, resultados por método, serie del hidrograma y tabla seleccionada'],
          ['csv', 'CSV', 'Tabla de resultados con formato abierto'],
          ['geojson', 'GeoJSON', 'Capas activas de precipitación o cuenca'],
          ['gpkg', 'GeoPackage', 'Capas activas para QGIS'],
        ].map(([extension, name, description]) => <div className="report-option" key={extension}>
          <FileSpreadsheet size={21} /><div><strong>{name}</strong><span>{description}</span></div>
          <button type="button" className="button button-small" disabled={!!loading || (['gpkg', 'geojson'].includes(extension) ? !geography : extension === 'csv' ? !reportRows.length : false)} onClick={() => void report(extension)}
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
