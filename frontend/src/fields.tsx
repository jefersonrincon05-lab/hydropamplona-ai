/** Campos numéricos de la plataforma.
 *
 * Reglas comunes:
 * - Nunca aceptan negativos salvo que el campo lo declare (coordenadas geográficas).
 * - Aceptan 0 cuando el mínimo físico es 0; si la magnitud debe ser positiva (duración, área,
 *   tiempo de concentración) se declara `positive` y el mensaje lo explica.
 * - Admiten coma o punto decimal, borrar el campo y valores intermedios mientras se escribe;
 *   solo se envía un valor completo y dentro del rango. Al salir se ajusta al rango.
 */
import React, { useEffect, useRef, useState } from 'react'
import { Minus, Plus } from 'lucide-react'

const plain = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 6, useGrouping: false })
const display = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 3 })

export function parseDecimal(text: string, allowNegative = false) {
  const clean = text.trim().replace(/\s/g, '').replace(',', '.')
  const pattern = allowNegative ? /^-?(\d+\.?\d*|\.\d+)$/ : /^(\d+\.?\d*|\.\d+)$/
  return pattern.test(clean) ? Number(clean) : NaN
}

function decimalsOf(step: number) {
  const text = String(step)
  return text.includes('.') ? text.split('.')[1].length : 0
}

export interface NumericFieldProps {
  id: string
  label: React.ReactNode
  value: number
  onChange: (value: number) => void
  min: number
  max: number
  step?: number
  unit?: string
  /** El valor debe ser estrictamente mayor que `min` (p. ej. duración > 0). */
  positive?: boolean
  allowNegative?: boolean
  slider?: boolean
  /** Límite visual del deslizador (el campo admite hasta `max`). */
  sliderMax?: number
  hint?: React.ReactNode
  /** Aviso de coherencia (no bloquea el cálculo). */
  warning?: React.ReactNode
  readOnly?: boolean
  disabled?: boolean
  presets?: { label: string; value: number }[]
  compact?: boolean
  adornment?: React.ReactNode
}

export function NumericField({
  id, label, value, onChange, min, max, step = 1, unit, positive, allowNegative, slider, sliderMax, hint, warning,
  readOnly, disabled, presets, compact, adornment,
}: NumericFieldProps) {
  const [draft, setDraft] = useState<string | null>(null)
  const [flash, setFlash] = useState(false)
  const [rejected, setRejected] = useState('')
  const previous = useRef(value)
  useEffect(() => {
    if (previous.current !== value && draft === null) {
      setFlash(true)
      const timer = window.setTimeout(() => setFlash(false), 450)
      previous.current = value
      return () => window.clearTimeout(timer)
    }
    previous.current = value
  }, [value, draft])

  const lower = allowNegative ? min : Math.max(0, min)
  const text = draft ?? (Number.isFinite(value) ? plain.format(value) : '')
  const parsed = parseDecimal(text, allowNegative)
  const below = positive ? parsed <= lower : parsed < lower
  let problem = ''
  if (draft !== null) {
    if (text.trim() === '') problem = 'Escribe un valor.'
    else if (!allowNegative && text.trim().startsWith('-')) problem = 'No se admiten valores negativos.'
    else if (Number.isNaN(parsed)) problem = 'Escribe un número (usa coma o punto para los decimales).'
    else if (below || parsed > max) problem = positive && parsed <= lower
      ? `Debe ser mayor que ${display.format(lower)}${unit ? ` ${unit}` : ''}.`
      : `Debe estar entre ${display.format(lower)} y ${display.format(max)}${unit ? ` ${unit}` : ''}.`
  }
  const valid = (number: number) => !Number.isNaN(number) && !(positive ? number <= lower : number < lower) && number <= max
  const round = (number: number) => Number(number.toFixed(Math.max(decimalsOf(step), 3)))
  const smallest = positive ? Math.min(max, round(lower + step)) : lower

  function send(number: number) {
    if (number !== value) onChange(number)
  }
  function finish() {
    if (draft === null) return
    if (!Number.isNaN(parsed)) {
      let number = round(parsed)
      if (positive ? number <= lower : number < lower) number = smallest
      send(Math.min(max, number))
    }
    setDraft(null)
  }
  function nudge(direction: number) {
    setDraft(null)
    const base = Number.isFinite(value) ? value : lower
    const next = round(Math.min(max, Math.max(smallest, base + direction * step)))
    send(next)
  }
  const top = Math.min(max, sliderMax ? Math.max(sliderMax, value) : max)
  const position = Math.max(0, Math.min(100, ((value - lower) / ((top - lower) || 1)) * 100))
  const helpId = `${id}-ayuda`
  const message = rejected || problem || warning || hint

  return <div className={`nf${compact ? ' nf-compact' : ''}${problem ? ' nf-invalid' : warning ? ' nf-warning' : ''}${readOnly ? ' nf-readonly' : ''}`}>
    <div className="nf-head">
      <label htmlFor={id}>{label}</label>
      {adornment}
    </div>
    <div className={`nf-box${flash ? ' nf-flash' : ''}`}>
      {!readOnly && <button type="button" className="nf-step" tabIndex={-1} aria-label={`Disminuir ${typeof label === 'string' ? label : ''}`} disabled={disabled || value <= smallest} onClick={() => nudge(-1)}><Minus size={13} /></button>}
      <input id={id} type="text" inputMode="decimal" autoComplete="off" spellCheck={false} value={text}
        readOnly={readOnly} disabled={disabled} aria-invalid={!!problem} aria-describedby={message ? helpId : undefined}
        onFocus={(event) => !readOnly && event.target.select()}
        onChange={(event) => {
          // Se filtran caracteres imposibles (letras, signo negativo cuando no aplica).
          const typed = event.target.value
          const raw = typed.replace(allowNegative ? /[^\d.,\s-]/g : /[^\d.,\s]/g, '')
          setRejected(raw === typed ? '' : !allowNegative && typed.includes('-') ? 'No se admiten valores negativos.' : 'Solo se admiten números.')
          setDraft(raw)
          const number = parseDecimal(raw, allowNegative)
          if (valid(number)) send(number)
        }}
        onBlur={() => { setRejected(''); finish() }}
        onKeyDown={(event) => {
          if (event.key === 'Enter') { finish(); event.currentTarget.blur() }
          else if (event.key === 'Escape') { setDraft(null); event.currentTarget.blur() }
          else if (event.key === 'ArrowUp') { event.preventDefault(); nudge(event.shiftKey ? 10 : 1) }
          else if (event.key === 'ArrowDown') { event.preventDefault(); nudge(event.shiftKey ? -10 : -1) }
        }} />
      {unit && <span className="nf-unit">{unit}</span>}
      {!readOnly && <button type="button" className="nf-step" tabIndex={-1} aria-label={`Aumentar ${typeof label === 'string' ? label : ''}`} disabled={disabled || value >= max} onClick={() => nudge(1)}><Plus size={13} /></button>}
    </div>
    {slider && !readOnly && <input className="nf-range" type="range" min={lower} max={top} step={step} value={Math.min(value, top)} disabled={disabled}
      style={{ '--position': `${position}%` } as React.CSSProperties} aria-label={typeof label === 'string' ? label : id}
      onChange={(event) => { setDraft(null); send(Math.min(max, Math.max(smallest, Number(event.target.value)))) }} />}
    {presets && !readOnly && <div className="nf-presets" role="group" aria-label="Valores típicos">
      {presets.map((preset) => <button type="button" key={preset.label} className={preset.value === value ? 'active' : ''} disabled={disabled} onClick={() => { setDraft(null); send(preset.value) }}>{preset.label}</button>)}
    </div>}
    {message && <small id={helpId} className={rejected || problem ? 'nf-error' : warning ? 'nf-warn' : 'nf-hint'}>{message}</small>}
  </div>
}

/** Número que se anima suavemente hacia su nuevo valor. */
export function AnimatedNumber({ value, digits = 0, format }: { value: number | null | undefined; digits?: number; format?: (value: number) => string }) {
  const [shown, setShown] = useState(value ?? 0)
  const from = useRef(value ?? 0)
  useEffect(() => {
    if (value == null || !Number.isFinite(value)) return
    const start = performance.now()
    const origin = from.current
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { setShown(value); from.current = value; return }
    let frame = 0
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / 420)
      const eased = 1 - (1 - t) ** 3
      const current = origin + (value - origin) * eased
      setShown(current)
      from.current = current
      if (t < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [value])
  if (value == null || !Number.isFinite(value)) return <>—</>
  const formatter = new Intl.NumberFormat('es-CO', { minimumFractionDigits: digits, maximumFractionDigits: digits })
  return <>{format ? format(shown) : formatter.format(shown)}</>
}
