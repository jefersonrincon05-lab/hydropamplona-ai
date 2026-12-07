import { useEffect, useState } from 'react'

const one = new Intl.NumberFormat('es-CO', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

interface PowerSummary {
  consulta: { diaria: string; horaria: string }
  celda: { elevacion_media_m: number; nota: string }
  precipitacion: {
    anual_media_mm: number
    mensual_media_mm: number[]
    maxima_por_duracion_y_año_mm: Record<string, Record<string, number>>
    maxima_diaria_por_año_mm: Record<string, number>
  }
  advertencias: string[]
}

const MONTHS = ['E', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D']
const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length

/** Contexto climático regional (NASA POWER): estacionalidad y máximos por duración, no diseño. */
export default function ClimateContext() {
  const [data, setData] = useState<PowerSummary | null>(null)
  useEffect(() => {
    fetch('/data/pamplona-nasa-power.json').then((response) => response.ok ? response.json() : null).then(setData).catch(() => {})
  }, [])
  if (!data) return null
  const monthly = data.precipitacion.mensual_media_mm
  const top = Math.max(...monthly)
  const durations = Object.entries(data.precipitacion.maxima_por_duracion_y_año_mm)
  return <section className="card climate-card">
    <div className="climate-head"><h2>Contexto climático regional · NASA POWER</h2><span className="climate-tag">Reanálisis MERRA-2 · no apto para IDF</span></div>
    <div className="climate-body">
      <figure>
        <svg viewBox="0 0 240 110" role="img" aria-label={`Precipitación media mensual, ${data.precipitacion.anual_media_mm} mm al año`}>
          {monthly.map((value, index) => {
            const h = (value / top) * 86
            return <g key={index}><rect x={4 + index * 19.5} y={92 - h} width={14} height={h} rx={2} className="climate-bar"><title>{`${value} mm`}</title></rect>
              <text x={11 + index * 19.5} y={106} textAnchor="middle">{MONTHS[index]}</text></g>
          })}
        </svg>
        <figcaption>Media mensual {data.consulta.diaria.slice(0, 4)}–{data.consulta.diaria.slice(-8, -4)} · <b>{one.format(data.precipitacion.anual_media_mm)} mm/año</b></figcaption>
      </figure>
      <table>
        <thead><tr><th>Duración</th><th>Máx. anual medio</th><th>Mayor registrado</th></tr></thead>
        <tbody>{durations.map(([key, values]) => <tr key={key}><td>{key}</td><td>{one.format(mean(Object.values(values)))} mm</td><td>{one.format(Math.max(...Object.values(values)))} mm</td></tr>)}</tbody>
      </table>
    </div>
    <p className="climate-note">Celda de ≈ 55 × 69 km con cota media de {Math.round(data.celda.elevacion_media_m)} m. {data.advertencias.join(' ')}</p>
  </section>
}
