import { useMemo, useState } from 'react'
import { ArrowDownToLine, Mountain } from 'lucide-react'
import { format, saveLocal } from './api'
import { CardHeader, Notice } from './panels'
import type { Catchment, Morphometry } from './SpatialAnalysis'
import { orderColor, orderWeight } from './streamStyle'


const THRESHOLDS = [0.02, 0.05, 0.1, 0.25, 0.5, 1]

type Row = { name: string; symbol: string; value: number | null | undefined; unit: string; digits?: number; note?: string }

function ParamTable({ title, rows }: { title: string; rows: Row[] }) {
  return <div className="mf-table">
    <h3>{title}</h3>
    <table>
      <tbody>{rows.map((row) => <tr key={row.name}>
        <th scope="row">{row.name}{row.note && <small>{row.note}</small>}</th>
        <td className="mf-sym">{row.symbol}</td>
        <td className="mf-val">{row.value == null ? '—' : format(row.value, row.digits ?? 2)}</td>
        <td className="mf-unit">{row.unit}</td>
      </tr>)}</tbody>
    </table>
  </div>
}

function formLabel(kf: number | null | undefined) {
  if (kf == null) return undefined
  if (kf < 0.22) return 'Muy alargada'
  if (kf < 0.30) return 'Alargada'
  if (kf < 0.37) return 'Ligeramente alargada'
  if (kf < 0.45) return 'Ni alargada ni ensanchada'
  if (kf < 0.60) return 'Ligeramente ensanchada'
  return 'Ensanchada'
}

function elongationLabel(re: number | null | undefined) {
  if (re == null) return undefined
  if (re > 0.9) return 'Circular'
  if (re > 0.8) return 'Oval'
  if (re > 0.7) return 'Menos alargada'
  if (re > 0.5) return 'Alargada'
  return 'Muy alargada'
}

function densityLabel(dd: number | null | undefined) {
  if (dd == null) return undefined
  if (dd < 1) return 'Baja: drenaje pobre'
  if (dd < 2) return 'Moderada'
  if (dd < 3) return 'Alta'
  return 'Muy alta: respuesta rápida'
}

/** Curva hipsométrica (área relativa sobre cada altura relativa) e histograma de cotas. */
function Hypsometric({ data }: { data: Morphometry['hipsometria'] }) {
  const W = 340, H = 240, L = 44, R = 14, T = 14, B = 36
  const x = (a: number) => L + a * (W - L - R)
  const y = (h: number) => H - B - h * (H - T - B)
  const curve = data.altura_relativa.map((h, i) => `${i ? 'L' : 'M'}${x(data.area_relativa_sobre[i]).toFixed(1)},${y(h).toFixed(1)}`).join('')
  const area = `${curve}L${x(0)},${y(1)}L${x(0)},${y(0)}Z`
  const maxFreq = Math.max(...data.frecuencia_pct, 1)
  return <figure className="mf-chart">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Curva hipsométrica">
      {[0, .25, .5, .75, 1].map((v) => <g key={v}>
        <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="mf-grid" />
        <text x={L - 6} y={y(v) + 3} textAnchor="end" className="mf-tick">{format(v, 2)}</text>
        <text x={x(v)} y={H - B + 14} textAnchor="middle" className="mf-tick">{format(v, 2)}</text>
      </g>)}
      {data.frecuencia_pct.map((f, i) => {
        const h0 = i / data.frecuencia_pct.length, h1 = (i + 1) / data.frecuencia_pct.length
        return <rect key={i} x={x(0)} y={y(h1)} width={(f / maxFreq) * (W - L - R) * 0.35} height={y(h0) - y(h1) - 1} className="mf-freq" />
      })}
      <line x1={x(0)} y1={y(1)} x2={x(1)} y2={y(0)} className="mf-ref" />
      <path d={area} className="mf-area" />
      <path d={curve} className="mf-line" />
      <text x={W - R} y={T + 10} textAnchor="end" className="mf-big">HI = {format(data.integral_hipsometrica, 3)}</text>
      <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle" className="mf-axis">a/A · área relativa sobre la cota</text>
      <text transform={`translate(11 ${(T + H - B) / 2}) rotate(-90)`} textAnchor="middle" className="mf-axis">h/H · altura relativa</text>
    </svg>
    <figcaption>Curva hipsométrica (línea), frecuencia de cotas por décimos del relieve (barras) y diagonal de referencia. {data.etapa}.</figcaption>
  </figure>
}

/** Perfil longitudinal del cauce principal. */
function Profile({ channel }: { channel: Morphometry['cauce_principal'] }) {
  const W = 520, H = 240, L = 52, R = 14, T = 16, B = 36
  const d = channel.perfil.distancia_km, z = channel.perfil.cota_m, raw = channel.perfil.cota_dem_m
  const dmax = d[d.length - 1] || 1
  const zmin = Math.min(...z, ...raw), zmax = Math.max(...z, ...raw)
  const step = niceStep((zmax - zmin) / 4)
  const z0 = Math.floor(zmin / step) * step, z1 = Math.ceil(zmax / step) * step
  const x = (v: number) => L + (v / dmax) * (W - L - R)
  const y = (v: number) => H - B - ((v - z0) / (z1 - z0 || 1)) * (H - T - B)
  const line = (values: number[]) => values.map((v, i) => `${i ? 'L' : 'M'}${x(d[i]).toFixed(1)},${y(v).toFixed(1)}`).join('')
  const ticks: number[] = []
  for (let v = z0; v <= z1 + 1e-6; v += step) ticks.push(v)
  const dstep = niceStep(dmax / 5)
  const dticks: number[] = []
  for (let v = 0; v <= dmax + 1e-6; v += dstep) dticks.push(v)
  return <figure className="mf-chart mf-wide">
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Perfil longitudinal del cauce principal">
      {ticks.map((v) => <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} className="mf-grid" /><text x={L - 6} y={y(v) + 3} textAnchor="end" className="mf-tick">{format(v, 0)}</text></g>)}
      {dticks.map((v) => <text key={v} x={x(v)} y={H - B + 14} textAnchor="middle" className="mf-tick">{format(v, 1)}</text>)}
      <path d={`${line(z)}L${x(dmax)},${y(z0)}L${x(0)},${y(z0)}Z`} className="mf-area" />
      <path d={line(raw)} className="mf-raw" />
      <path d={line(z)} className="mf-line" />
      <line x1={x(0)} y1={y(channel.cota_cabecera_m)} x2={x(dmax)} y2={y(channel.cota_salida_m)} className="mf-ref" />
      <text x={W - R} y={T + 10} textAnchor="end" className="mf-big">S = {format(channel.pendiente_media_pct, 1)} % · S_TS = {format(channel.pendiente_taylor_schwarz_pct, 1)} %</text>
      <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle" className="mf-axis">distancia desde la cabecera (km)</text>
      <text transform={`translate(12 ${(T + H - B) / 2}) rotate(-90)`} textAnchor="middle" className="mf-axis">cota (m)</text>
    </svg>
    <figcaption>Perfil del cauce principal: envolvente usada en los cálculos (línea), DEM original (gris) y pendiente media (discontinua).</figcaption>
  </figure>
}

function niceStep(raw: number) {
  if (!(raw > 0)) return 1
  const power = 10 ** Math.floor(Math.log10(raw))
  const unit = raw / power
  return (unit <= 1 ? 1 : unit <= 2 ? 2 : unit <= 5 ? 5 : 10) * power
}

export function BasinPanel({ catchment, busy, error, threshold, setThreshold, onApply, title }: {
  catchment: Catchment | null
  busy: boolean
  error: string
  threshold: number | null
  setThreshold: (value: number | null) => void
  onApply: () => void
  title: string
}) {
  const [tab, setTab] = useState<'forma' | 'red' | 'relieve'>('forma')
  const m = catchment?.morfometria
  const csv = useMemo(() => m ? parameterRows(m).map((row) => `"${row.name}";"${row.symbol}";${row.value ?? ''};"${row.unit}"`).join('\n') : '', [m])
  if (!catchment || !m) {
    return <section className="card mf-card">
      <CardHeader title={title} subtitle="Delimitación D8, red de cauces y parámetros morfométricos" icon={<Mountain size={19} />} />
      <div className="panel-body">{error ? <Notice warning>{error}</Notice> : <p className="muted" role="status">{busy ? 'Delimitando la cuenca y extrayendo la red de cauces…' : 'Sin cuenca delimitada.'}</p>}</div>
    </section>
  }
  const f = m.forma, r = m.relieve, d = m.drenaje, c = m.cauce_principal
  const kirpich = m.tiempo_concentracion?.methods.find((method) => method.id === 'kirpich')
  const temez = m.tiempo_concentracion?.methods.find((method) => method.id === 'temez')
  const source = catchment.dem.source === 'cabecera' ? 'DTM IGAC 4 m' : catchment.dem.source === 'municipio' ? 'DSM Copernicus GLO-30 (30 m)' : 'DEM cargado'

  const shape: Row[] = [
    { name: 'Área', symbol: 'A', value: f.area_km2, unit: 'km²', digits: 2 },
    { name: 'Perímetro', symbol: 'P', value: f.perimetro_km, unit: 'km', note: `escalonado: ${format(f.perimetro_escalonado_km, 2)} km` },
    { name: 'Longitud axial', symbol: 'Lb', value: f.longitud_axial_km, unit: 'km' },
    { name: 'Ancho medio', symbol: 'B = A/Lb', value: f.ancho_medio_km, unit: 'km' },
    { name: 'Coeficiente de compacidad (Gravelius)', symbol: 'Kc', value: f.coeficiente_compacidad, unit: '—', digits: 3, note: f.clase_compacidad ?? undefined },
    { name: 'Factor de forma (Horton)', symbol: 'Kf = A/Lb²', value: f.factor_forma, unit: '—', digits: 3, note: formLabel(f.factor_forma) },
    { name: 'Relación de circularidad (Miller)', symbol: 'Rc = 4πA/P²', value: f.relacion_circularidad, unit: '—', digits: 3 },
    { name: 'Relación de elongación (Schumm)', symbol: 'Re', value: f.relacion_elongacion, unit: '—', digits: 3, note: elongationLabel(f.relacion_elongacion) },
    { name: 'Rectángulo equivalente · lado mayor', symbol: 'L', value: f.rectangulo_lado_mayor_km, unit: 'km' },
    { name: 'Rectángulo equivalente · lado menor', symbol: 'l', value: f.rectangulo_lado_menor_km, unit: 'km' },
  ]
  const relief: Row[] = [
    { name: 'Cota máxima', symbol: 'Hmáx', value: r.cota_maxima_m, unit: 'm', digits: 0 },
    { name: 'Cota mínima (salida)', symbol: 'Hmín', value: r.cota_minima_m, unit: 'm', digits: 0 },
    { name: 'Cota media', symbol: 'Hmed', value: r.cota_media_m, unit: 'm', digits: 0 },
    { name: 'Cota mediana', symbol: 'H50', value: m.hipsometria.cota_mediana_m, unit: 'm', digits: 0 },
    { name: 'Relieve', symbol: 'H', value: r.relieve_m, unit: 'm', digits: 0 },
    { name: 'Relación de relieve (Schumm)', symbol: 'Rh = H/Lb', value: r.relacion_relieve, unit: 'm/m', digits: 3 },
    { name: 'Número de rugosidad (Melton)', symbol: 'Rn = Dd·H', value: r.numero_rugosidad, unit: '—', digits: 2 },
    { name: 'Pendiente media de la cuenca', symbol: 'Sc', value: catchment.morphometry?.pendiente_media_cuenca_pct, unit: '%', digits: 1 },
    { name: 'Integral hipsométrica', symbol: 'HI', value: m.hipsometria.integral_hipsometrica, unit: '—', digits: 3, note: m.hipsometria.etapa ?? undefined },
  ]
  const channel: Row[] = [
    { name: 'Longitud del cauce principal', symbol: 'Lc', value: c.longitud_km, unit: 'km' },
    { name: 'Cota en la cabecera', symbol: 'Hc', value: c.cota_cabecera_m, unit: 'm', digits: 0 },
    { name: 'Desnivel del cauce', symbol: 'ΔH', value: c.desnivel_m, unit: 'm', digits: 0 },
    { name: 'Pendiente media del cauce', symbol: 'S = ΔH/Lc', value: c.pendiente_media_pct, unit: '%', digits: 2 },
    { name: 'Pendiente 10-85', symbol: 'S10-85', value: c.pendiente_10_85_pct, unit: '%', digits: 2 },
    { name: 'Pendiente equivalente (Taylor-Schwarz)', symbol: 'S_TS', value: c.pendiente_taylor_schwarz_pct, unit: '%', digits: 2 },
    { name: 'Sinuosidad', symbol: 'Si', value: c.sinuosidad, unit: '—', digits: 3 },
  ]
  const network: Row[] = [
    { name: 'Orden de la cuenca (Strahler)', symbol: 'u', value: d.orden_maximo, unit: '—', digits: 0 },
    { name: 'Número de cauces', symbol: 'ΣNu', value: d.numero_cauces, unit: '—', digits: 0 },
    { name: 'Longitud total de cauces', symbol: 'ΣLu', value: d.longitud_total_km, unit: 'km' },
    { name: 'Densidad de drenaje', symbol: 'Dd = ΣL/A', value: d.densidad_drenaje_km_km2, unit: 'km/km²', note: densityLabel(d.densidad_drenaje_km_km2) },
    { name: 'Frecuencia de cauces', symbol: 'Fs = ΣN/A', value: d.frecuencia_cauces_km2, unit: 'cauces/km²' },
    { name: 'Constante de mantenimiento', symbol: 'C = 1/Dd', value: d.constante_mantenimiento_km2_km, unit: 'km²/km', digits: 3 },
    { name: 'Longitud de flujo superficial', symbol: 'Lo = 1/(2Dd)', value: d.longitud_flujo_superficial_km, unit: 'km', digits: 3 },
    { name: 'Relación de bifurcación media', symbol: 'Rb', value: d.relacion_bifurcacion_media, unit: '—', note: `ponderada (Schumm): ${format(d.relacion_bifurcacion_ponderada, 2)}` },
    ...(d.referencia_cartografica ? [{ name: 'Densidad de drenaje con cauces cartografiados', symbol: 'Dd IGAC', value: d.referencia_cartografica.densidad_drenaje_km_km2, unit: 'km/km²', note: `${format(d.referencia_cartografica.longitud_km, 1)} km de ${catchment.dem.streams ?? 'cartografía de referencia'}` }] : []),
  ]
  const maxN = Math.max(...d.por_orden.map((row) => row.numero), 1)

  return <section className="card mf-card">
    <CardHeader title={title} subtitle={`Delimitación D8 sobre ${source} · red con umbral de ${format(d.umbral_km2, 3)} km²`} icon={<Mountain size={19} />}>
      <div className="mf-actions">
        <label className="mf-threshold">Umbral de cauce
          <select value={threshold ?? ''} disabled={busy} onChange={(event) => setThreshold(event.target.value ? Number(event.target.value) : null)}>
            <option value="">Automático ({format(d.umbral_km2, 3)} km²)</option>
            {THRESHOLDS.map((value) => <option key={value} value={value}>{format(value, 2)} km²</option>)}
          </select>
        </label>
      </div>
    </CardHeader>
    <div className="kpi-grid mf-kpis">
      <article className="kpi"><div className="kpi-top"><h2>Área</h2></div><div className="kpi-value">{format(f.area_km2, 1)}<span>km²</span></div><p>P = {format(f.perimetro_km, 1)} km</p></article>
      <article className="kpi"><div className="kpi-top"><h2>Compacidad</h2></div><div className="kpi-value">{format(f.coeficiente_compacidad, 2)}<span>Kc</span></div><p>{f.clase_compacidad?.split(':')[0]}</p></article>
      <article className="kpi"><div className="kpi-top"><h2>Orden Strahler</h2></div><div className="kpi-value">{d.orden_maximo}<span>{d.numero_cauces} cauces</span></div><p>Rb = {format(d.relacion_bifurcacion_media, 2)}</p></article>
      <article className="kpi"><div className="kpi-top"><h2>Densidad de drenaje</h2></div><div className="kpi-value">{format(d.densidad_drenaje_km_km2, 2)}<span>km/km²</span></div><p>ΣL = {format(d.longitud_total_km, 1)} km</p></article>
      <article className="kpi"><div className="kpi-top"><h2>Cauce principal</h2></div><div className="kpi-value">{format(c.longitud_km, 1)}<span>km</span></div><p>S = {format(c.pendiente_media_pct, 1)} % · ΔH {format(c.desnivel_m, 0)} m</p></article>
      <article className="kpi"><div className="kpi-top"><h2>Tc · Témez</h2></div><div className="kpi-value">{format(temez?.tc_min, 0)}<span>min</span></div><p>Kirpich {format(kirpich?.tc_min, 0)} min</p></article>
    </div>
    <div className="panel-body module-stack">
      {(catchment.touches_dem_edge || catchment.touches_nodata) && <Notice warning>La cuenca toca el borde del DEM o celdas sin datos: el área y los parámetros pueden estar incompletos.</Notice>}
      {catchment.nombre && <p className="muted">{catchment.criterio_salida} Salida: {format(catchment.outlet.latitude, 5)}° N, {format(-catchment.outlet.longitude, 5)}° O.</p>}

      <div className="segmented mf-tabs" role="tablist">
        {([['forma', 'Forma y relieve'], ['red', 'Red de drenaje'], ['relieve', 'Cauce principal e hipsometría']] as const).map(([id, label]) =>
          <button key={id} type="button" role="tab" aria-selected={tab === id} className={tab === id ? 'selected' : ''} onClick={() => setTab(id)}>{label}</button>)}
      </div>

      {tab === 'forma' && <div className="mf-grid">
        <ParamTable title="Parámetros de forma" rows={shape} />
        <ParamTable title="Parámetros de relieve" rows={relief} />
      </div>}

      {tab === 'red' && <div className="mf-grid">
        <ParamTable title="Parámetros de la red de drenaje" rows={network} />
        <div className="mf-table">
          <h3>Leyes de Horton por orden de Strahler</h3>
          <table className="mf-orders">
            <thead><tr><th>Orden</th><th>Nu</th><th>ΣLu (km)</th><th>L̄u (km)</th><th>Rb</th><th>RL</th></tr></thead>
            <tbody>{d.por_orden.map((row) => <tr key={row.orden}>
              <td><i className="mf-swatch" style={{ background: orderColor(row.orden), height: Math.max(3, orderWeight(row.orden)) }} />{row.orden}</td>
              <td><span className="mf-bar" style={{ width: `${(row.numero / maxN) * 100}%` }} />{row.numero}</td>
              <td>{format(row.longitud_total_km, 2)}</td>
              <td>{format(row.longitud_media_km, 2)}</td>
              <td>{format(row.relacion_bifurcacion, 2)}</td>
              <td>{format(row.relacion_longitudes, 2)}</td>
            </tr>)}</tbody>
          </table>
          <p className="muted">Nu: número de cauces de orden u · L̄u: longitud media · Rb = Nu/Nu+1 · RL = L̄u+1/L̄u. Valores de Rb entre 3 y 5 indican una red sin control geológico marcado (Strahler, 1957).</p>
        </div>
      </div>}

      {tab === 'relieve' && <>
        <div className="mf-grid mf-grid-charts">
          <Profile channel={c} />
          <Hypsometric data={m.hipsometria} />
        </div>
        <div className="mf-grid">
          <ParamTable title="Cauce principal" rows={channel} />
          {m.tiempo_concentracion && <div className="mf-table">
            <h3>Tiempo de concentración con el cauce principal</h3>
            <table><tbody>{m.tiempo_concentracion.methods.map((method) => <tr key={method.id}>
              <th scope="row">{method.name}<small>{method.formula}</small></th>
              <td className="mf-val">{format(method.tc_min, 1)}</td><td className="mf-unit">min</td>
            </tr>)}</tbody></table>
            <p className="muted">Dispersión entre métodos: {format(m.tiempo_concentracion.spread_pct, 0)} %. Kirpich y California se desarrollaron para cuencas pequeñas y pueden subestimar Tc en cuencas de este tamaño; Témez se calibró para cuencas naturales de hasta 3000 km². Use «Usar» en Escorrentía para llevar un valor al cálculo.</p>
          </div>}
        </div>
      </>}

      <div className="action-row">
        <button type="button" className="button button-primary" onClick={onApply}>Usar área y Tc (Témez) en Escorrentía</button>
        <button type="button" className="button" onClick={() => {
          const features = [catchment.basin, ...(c.geometria ? [c.geometria] : []), ...m.red.features]
          saveLocal(new Blob([JSON.stringify({ type: 'FeatureCollection', features })], { type: 'application/geo+json' }), 'cuenca-red-drenaje.geojson')
        }}><ArrowDownToLine size={16} /> Cuenca y cauces (GeoJSON)</button>
        <button type="button" className="button" onClick={() => saveLocal(new Blob([`﻿Parámetro;Símbolo;Valor;Unidad\n${csv}`], { type: 'text/csv' }), 'morfometria-cuenca.csv')}><ArrowDownToLine size={16} /> Parámetros (CSV)</button>
      </div>
      <details className="mf-notes"><summary>Método y limitaciones</summary>
        <ul>{m.notas.map((note) => <li key={note}>{note}</li>)}</ul>
        <p className="muted">La red de cauces se deriva del DEM y no reemplaza la cartografía oficial: compárela con la capa «Red hidrográfica · IGAC». La salida y la divisoria dependen de la resolución del DEM ({source}).</p>
      </details>
    </div>
  </section>
}

function parameterRows(m: Morphometry): { name: string; symbol: string; value: number | null; unit: string }[] {
  const rows: [string, string, number | null | undefined, string][] = [
    ['Área', 'A', m.forma.area_km2, 'km²'], ['Perímetro', 'P', m.forma.perimetro_km, 'km'],
    ['Longitud axial', 'Lb', m.forma.longitud_axial_km, 'km'], ['Ancho medio', 'B', m.forma.ancho_medio_km, 'km'],
    ['Coeficiente de compacidad', 'Kc', m.forma.coeficiente_compacidad, '-'], ['Factor de forma', 'Kf', m.forma.factor_forma, '-'],
    ['Relación de circularidad', 'Rc', m.forma.relacion_circularidad, '-'], ['Relación de elongación', 'Re', m.forma.relacion_elongacion, '-'],
    ['Rectángulo equivalente L', 'L', m.forma.rectangulo_lado_mayor_km, 'km'], ['Rectángulo equivalente l', 'l', m.forma.rectangulo_lado_menor_km, 'km'],
    ['Cota máxima', 'Hmax', m.relieve.cota_maxima_m, 'm'], ['Cota mínima', 'Hmin', m.relieve.cota_minima_m, 'm'],
    ['Cota media', 'Hmed', m.relieve.cota_media_m, 'm'], ['Relieve', 'H', m.relieve.relieve_m, 'm'],
    ['Relación de relieve', 'Rh', m.relieve.relacion_relieve, 'm/m'], ['Número de rugosidad', 'Rn', m.relieve.numero_rugosidad, '-'],
    ['Integral hipsométrica', 'HI', m.hipsometria.integral_hipsometrica, '-'],
    ['Orden de Strahler', 'u', m.drenaje.orden_maximo, '-'], ['Número de cauces', 'N', m.drenaje.numero_cauces, '-'],
    ['Longitud total de cauces', 'L', m.drenaje.longitud_total_km, 'km'], ['Densidad de drenaje', 'Dd', m.drenaje.densidad_drenaje_km_km2, 'km/km²'],
    ['Frecuencia de cauces', 'Fs', m.drenaje.frecuencia_cauces_km2, '1/km²'], ['Relación de bifurcación media', 'Rb', m.drenaje.relacion_bifurcacion_media, '-'],
    ['Umbral de cauce', 'Au', m.drenaje.umbral_km2, 'km²'],
    ['Longitud del cauce principal', 'Lc', m.cauce_principal.longitud_km, 'km'], ['Desnivel del cauce', 'dH', m.cauce_principal.desnivel_m, 'm'],
    ['Pendiente media del cauce', 'S', m.cauce_principal.pendiente_media_pct, '%'], ['Pendiente 10-85', 'S1085', m.cauce_principal.pendiente_10_85_pct, '%'],
    ['Pendiente Taylor-Schwarz', 'STS', m.cauce_principal.pendiente_taylor_schwarz_pct, '%'], ['Sinuosidad', 'Si', m.cauce_principal.sinuosidad, '-'],
    ...(m.tiempo_concentracion?.methods ?? []).map((method) => [`Tc ${method.name}`, 'Tc', method.tc_min, 'min'] as [string, string, number, string]),
  ]
  return rows.map(([name, symbol, value, unit]) => ({ name, symbol, value: value ?? null, unit }))
}
