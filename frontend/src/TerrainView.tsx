import { useEffect, useMemo, useRef, useState } from 'react'

export interface TerrainSurface {
  x_m: number[][]
  y_m: number[][]
  elevation_m: (number | null)[][]
}

interface Point {
  x: number
  y: number
  z: number
}

interface Face {
  corners: [Point, Point, Point, Point]
  elevation: number
  light: number
}

interface Mesh {
  faces: Face[]
  centerX: number
  centerY: number
  minZ: number
  maxZ: number
}

const heightColors = [[20, 81, 112], [30, 139, 135], [146, 182, 128], [231, 219, 172]]
const numbers = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })
const initialBearing = -32
const initialTilt = 37
const clampTilt = (angle: number) => Math.min(80, Math.max(12, angle))

function makeMesh(surface: TerrainSurface): Mesh | null {
  const points = surface.elevation_m.map((row, j) => row.map((z, i) => {
    const x = surface.x_m[j]?.[i]
    const y = surface.y_m[j]?.[i]
    return z !== null && Number.isFinite(z) && Number.isFinite(x) && Number.isFinite(y)
      ? { x, y, z } : null
  }))
  const bounds = points.flat().filter((point): point is Point => point !== null)
  if (bounds.length < 4) return null
  const x = bounds.map((point) => point.x)
  const y = bounds.map((point) => point.y)
  const z = bounds.map((point) => point.z)
  const faces: Face[] = []
  for (let j = 1; j < points.length; j += 1) {
    const previous = points[j - 1]
    const row = points[j]
    for (let i = 1; i < row.length; i += 1) {
      const nw = previous[i - 1]
      const ne = previous[i]
      const se = row[i]
      const sw = row[i - 1]
      if (!nw || !ne || !se || !sw) continue
      const dx = { x: ne.x - nw.x, y: ne.y - nw.y, z: ne.z - nw.z }
      const dy = { x: sw.x - nw.x, y: sw.y - nw.y, z: sw.z - nw.z }
      const normal = {
        x: dx.y * dy.z - dx.z * dy.y,
        y: dx.z * dy.x - dx.x * dy.z,
        z: dx.x * dy.y - dx.y * dy.x,
      }
      const forward = normal.z < 0 ? -1 : 1
      const light = forward * (-0.4 * normal.x + 0.45 * normal.y + 0.8 * normal.z)
        / (Math.hypot(normal.x, normal.y, normal.z) || 1)
      faces.push({ corners: [nw, ne, se, sw], elevation: (nw.z + ne.z + se.z + sw.z) / 4, light })
    }
  }
  return faces.length ? {
    faces,
    centerX: (Math.min(...x) + Math.max(...x)) / 2,
    centerY: (Math.min(...y) + Math.max(...y)) / 2,
    minZ: Math.min(...z),
    maxZ: Math.max(...z),
  } : null
}

function draw(
  canvas: HTMLCanvasElement, mesh: Mesh, bearing: number, tilt: number, exaggeration: number,
) {
  const { clientWidth: width, clientHeight: height } = canvas
  const renderer = canvas.getContext('2d')
  if (!renderer || !width || !height) return
  const density = Math.min(2, window.devicePixelRatio || 1)
  canvas.width = Math.round(width * density)
  canvas.height = Math.round(height * density)
  renderer.scale(density, density)

  const angle = bearing * Math.PI / 180
  const pitch = tilt * Math.PI / 180
  const angleCos = Math.cos(angle)
  const angleSin = Math.sin(angle)
  const pitchCos = Math.cos(pitch)
  const pitchSin = Math.sin(pitch)
  let minX = Infinity
  let maxX = -Infinity
  let minY = Infinity
  let maxY = -Infinity
  const projected = mesh.faces.map((face) => {
    const corners = face.corners.map((point) => {
      const x = point.x - mesh.centerX
      const y = point.y - mesh.centerY
      const u = angleCos * x - angleSin * y
      const v = angleSin * x + angleCos * y
      const z = (point.z - mesh.minZ) * exaggeration
      const screenY = -v * pitchSin - z * pitchCos
      minX = Math.min(minX, u)
      maxX = Math.max(maxX, u)
      minY = Math.min(minY, screenY)
      maxY = Math.max(maxY, screenY)
      return { x: u, y: screenY, depth: -v * pitchCos + z * pitchSin }
    })
    const depth = corners.reduce((sum, corner) => sum + corner.depth, 0) / 4
    return { face, corners, depth }
  })
  projected.sort((first, second) => first.depth - second.depth)
  const margin = Math.min(30, width / 14, height / 10)
  const scale = Math.min((width - 2 * margin) / (maxX - minX || 1), (height - 2 * margin) / (maxY - minY || 1))
  const offsetX = width / 2 - (maxX + minX) * scale / 2
  const offsetY = height / 2 - (maxY + minY) * scale / 2
  for (const { face, corners } of projected) {
    const normalizedHeight = (face.elevation - mesh.minZ) / (mesh.maxZ - mesh.minZ || 1)
    const paletteIndex = normalizedHeight * (heightColors.length - 1)
    const stop = Math.min(heightColors.length - 2, Math.floor(paletteIndex))
    const start = heightColors[stop]
    const end = heightColors[stop + 1]
    const lighting = 0.77 + 0.28 * face.light
    const color = start.map((component, i) => Math.round((component + (end[i] - component) * (paletteIndex - stop)) * lighting))
    renderer.beginPath()
    renderer.moveTo(corners[0].x * scale + offsetX, corners[0].y * scale + offsetY)
    for (const corner of corners.slice(1)) renderer.lineTo(corner.x * scale + offsetX, corner.y * scale + offsetY)
    renderer.closePath()
    renderer.fillStyle = `rgb(${color.join(',')})`
    renderer.fill()
    renderer.strokeStyle = renderer.fillStyle
    renderer.lineWidth = 0.6
    renderer.stroke()
  }
}

export default function TerrainView({ surface }: { surface?: TerrainSurface | null }) {
  const mesh = useMemo(() => surface ? makeMesh(surface) : null, [surface])
  const canvas = useRef<HTMLCanvasElement>(null)
  const drag = useRef<{ x: number; y: number; bearing: number; tilt: number } | null>(null)
  const [bearing, setBearing] = useState(initialBearing)
  const [tilt, setTilt] = useState(initialTilt)
  const [exaggeration, setExaggeration] = useState(1)

  useEffect(() => {
    const element = canvas.current
    if (!element || !mesh) return
    const render = () => draw(element, mesh, bearing, tilt, exaggeration)
    render()
    const observer = new ResizeObserver(render)
    observer.observe(element)
    return () => observer.disconnect()
  }, [mesh, bearing, tilt, exaggeration])

  if (!mesh) return null

  function resetView() {
    setBearing(initialBearing)
    setTilt(initialTilt)
    setExaggeration(1)
  }

  return <section aria-label="Visualización tridimensional del DEM" style={{ display: 'grid', gap: 10 }}>
    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
      <h3 style={{ margin: 0 }}>Relieve 3D</h3>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
        <button className="button button-small" type="button" aria-label="Girar el relieve 30 grados a la izquierda" onClick={() => setBearing(bearing - 30)}>↶ Girar</button>
        <button className="button button-small" type="button" aria-label="Girar el relieve 30 grados a la derecha" onClick={() => setBearing(bearing + 30)}>Girar ↷</button>
        <label className="button button-small">
          Escala vertical
          <select aria-label="Escala vertical" value={exaggeration} style={{ minHeight: 0, padding: '2px 3px' }} onChange={(event) => setExaggeration(Number(event.target.value))}>
            <option value={1}>1×</option><option value={1.5}>1,5×</option><option value={2}>2×</option><option value={3}>3×</option>
          </select>
        </label>
        <button className="button button-small" type="button" onClick={resetView}>Restablecer</button>
      </div>
    </div>
    <canvas
      ref={canvas}
      aria-label={`Malla de elevación. Valores de ${numbers.format(mesh.minZ)} a ${numbers.format(mesh.maxZ)} metros.`}
      tabIndex={0}
      style={{
        display: 'block', width: '100%', height: 'clamp(240px, 46vw, 490px)', borderRadius: 10,
        background: 'radial-gradient(ellipse at 50% 45%, #164652, #0a2334 76%)',
        cursor: 'grab', touchAction: 'none',
      }}
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId)
        drag.current = { x: event.clientX, y: event.clientY, bearing, tilt }
      }}
      onPointerMove={(event) => {
        const start = drag.current
        if (!start) return
        setBearing(start.bearing + (event.clientX - start.x) * 0.55)
        setTilt(clampTilt(start.tilt + (event.clientY - start.y) * 0.4))
      }}
      onLostPointerCapture={() => { drag.current = null }}
      onKeyDown={(event) => {
        const adjustment: Record<string, () => void> = {
          ArrowUp: () => setTilt(clampTilt(tilt + 5)),
          ArrowDown: () => setTilt(clampTilt(tilt - 5)),
          ArrowLeft: () => setBearing(bearing - 12),
          ArrowRight: () => setBearing(bearing + 12),
        }
        if (adjustment[event.key]) {
          event.preventDefault()
          adjustment[event.key]()
        }
      }}
    />
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, fontSize: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <span>{numbers.format(mesh.minZ)} m</span>
        <span aria-hidden="true" style={{ background: 'linear-gradient(90deg, #145170, #1e8b87, #92b680, #e7dbac)', width: 92, height: 8, borderRadius: 6 }} />
        <span>{numbers.format(mesh.maxZ)} m</span>
      </div>
      <span>Gira e inclina la malla al arrastrar o con las flechas del teclado.</span>
    </div>
  </section>
}
