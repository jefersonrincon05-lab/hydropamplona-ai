import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import type { GeoJsonObject, Geography, Scene3D } from './types'
import type { Coordinate } from './SpatialAnalysis'
import { chainSegments, FlowWalkers } from './flowchain'

export interface TerrainOverlays {
  flow?: Geography | null
  streams?: Geography | null
  basin?: GeoJsonObject | null
  buildings?: Geography | null
  outlet?: Coordinate | null
}

interface Grid {
  rows: number
  columns: number
  transform: number[]
  inverse: number[]
  z: Float32Array
  minZ: number
  maxZ: number
  centerX: number
  centerY: number
  size: number
  spacing: number
  geo?: number[]
}

type Ring = [number, number][]
type LayerKey = 'streams' | 'flow' | 'basin' | 'buildings'

const heightColors = [[20, 81, 112], [30, 139, 135], [146, 182, 128], [231, 219, 172]]
const layerStyle: Record<LayerKey, { color: string; label: string }> = {
  streams: { color: '#9eeeff', label: 'Cauces IGAC' },
  flow: { color: '#2f6bff', label: 'Red D8' },
  basin: { color: '#ff8a3d', label: 'Cuenca' },
  buildings: { color: '#f4f1ea', label: 'Huellas de edificaciones' },
}
const numbers = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })

function invert([a, b, c, d, e, f]: number[]) {
  const det = a * e - b * d
  return [e / det, -b / det, (b * f - c * e) / det, -d / det, a / det, (c * d - a * f) / det]
}

function makeGrid(scene: Scene3D): Grid | null {
  const { rows, columns, transform } = scene
  if (rows < 2 || columns < 2 || scene.elevation_m.length !== rows * columns) return null
  const z = new Float32Array(rows * columns)
  let minZ = Infinity
  let maxZ = -Infinity
  scene.elevation_m.forEach((value, index) => {
    const valid = value !== null && Number.isFinite(value)
    z[index] = valid ? value : NaN
    if (valid) { minZ = Math.min(minZ, value); maxZ = Math.max(maxZ, value) }
  })
  if (!Number.isFinite(minZ)) return null
  const [a, b, c, d, e, f] = transform
  const corners = [[0, 0], [columns, 0], [0, rows], [columns, rows]].map(([col, row]) => [a * col + b * row + c, d * col + e * row + f])
  const xs = corners.map(([x]) => x)
  const ys = corners.map(([, y]) => y)
  return {
    rows, columns, transform, inverse: invert(transform), z, minZ, maxZ,
    centerX: (Math.max(...xs) + Math.min(...xs)) / 2,
    centerY: (Math.max(...ys) + Math.min(...ys)) / 2,
    size: Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)),
    spacing: scene.spacing_m ?? Math.hypot(a, d),
    geo: scene.geo_to_grid,
  }
}

/** Elevación bilineal en x/y del CRS de la malla; NaN fuera de ella o junto a NoData. */
function sample(grid: Grid, x: number, y: number) {
  const [a, b, c, d, e, f] = grid.inverse
  const col = a * x + b * y + c - 0.5
  const row = d * x + e * y + f - 0.5
  if (col < 0 || row < 0 || col > grid.columns - 1 || row > grid.rows - 1) return NaN
  const c0 = Math.min(grid.columns - 2, Math.floor(col))
  const r0 = Math.min(grid.rows - 2, Math.floor(row))
  const u = col - c0
  const v = row - r0
  const at = (r: number, k: number) => grid.z[r * grid.columns + k]
  return (at(r0, c0) * (1 - u) + at(r0, c0 + 1) * u) * (1 - v) + (at(r0 + 1, c0) * (1 - u) + at(r0 + 1, c0 + 1) * u) * v
}

function color(grid: Grid, z: number): [number, number, number] {
  const t = Math.min(1, Math.max(0, (z - grid.minZ) / (grid.maxZ - grid.minZ || 1))) * (heightColors.length - 1)
  const stop = Math.min(heightColors.length - 2, Math.floor(t))
  const [r, g, b] = heightColors[stop].map((value, i) => (value + (heightColors[stop + 1][i] - value) * (t - stop)) / 255)
  // three.js trata los colores de vértice como lineales y la salida como sRGB: se convierten
  // para que la paleta se vea igual que en la leyenda, sin el aspecto lavado.
  const linear = new THREE.Color().setRGB(r, g, b, THREE.SRGBColorSpace)
  return [linear.r, linear.g, linear.b]
}

function terrainMesh(grid: Grid) {
  const { rows, columns, transform: [a, b, c, d, e, f] } = grid
  const positions = new Float32Array(rows * columns * 3)
  const colors = new Float32Array(rows * columns * 3)
  for (let row = 0; row < rows; row += 1) {
    for (let col = 0; col < columns; col += 1) {
      const index = row * columns + col
      const x = a * (col + 0.5) + b * (row + 0.5) + c
      const y = d * (col + 0.5) + e * (row + 0.5) + f
      const z = grid.z[index]
      positions.set([x - grid.centerX, Number.isFinite(z) ? z - grid.minZ : 0, -(y - grid.centerY)], index * 3)
      colors.set(color(grid, Number.isFinite(z) ? z : grid.minZ), index * 3)
    }
  }
  const indices: number[] = []
  const valid = (index: number) => Number.isFinite(grid.z[index])
  for (let row = 1; row < rows; row += 1) {
    for (let col = 1; col < columns; col += 1) {
      const nw = (row - 1) * columns + col - 1
      const ne = nw + 1
      const sw = row * columns + col - 1
      const se = sw + 1
      if (valid(nw) && valid(sw) && valid(ne)) indices.push(nw, sw, ne)
      if (valid(ne) && valid(sw) && valid(se)) indices.push(ne, sw, se)
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  const material = new THREE.MeshLambertMaterial({
    vertexColors: true, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
  })
  return new THREE.Mesh(geometry, material)
}

function rings(geometry: GeoJsonObject | null | undefined, out: Ring[] = []): Ring[] {
  if (!geometry) return out
  const value = geometry as { type: string; coordinates?: unknown; geometry?: GeoJsonObject; features?: GeoJsonObject[]; geometries?: GeoJsonObject[] }
  switch (value.type) {
    case 'FeatureCollection': value.features?.forEach((feature) => rings(feature, out)); break
    case 'Feature': rings(value.geometry, out); break
    case 'GeometryCollection': value.geometries?.forEach((part) => rings(part, out)); break
    case 'LineString': out.push(value.coordinates as Ring); break
    case 'MultiLineString': case 'Polygon': out.push(...(value.coordinates as Ring[])); break
    case 'MultiPolygon': (value.coordinates as Ring[][]).forEach((polygon) => out.push(...polygon)); break
  }
  return out
}

/** Líneas lon/lat drapeadas sobre el terreno, densificadas a media celda y elevadas `lift` m. */
function drapedLines(grid: Grid, geometry: GeoJsonObject | null | undefined, colorValue: string, lift: number, opacity = 1) {
  const geo = grid.geo
  if (!geo || !geometry) return null
  const vertices: number[] = []
  const step = grid.spacing / 2
  for (const ring of rings(geometry)) {
    let previous: [number, number] | null = null
    for (const [lon, lat] of ring) {
      const x = geo[0] * lon + geo[1] * lat + geo[2]
      const y = geo[3] * lon + geo[4] * lat + geo[5]
      if (previous) {
        const [px, py] = previous
        const pieces = Math.max(1, Math.ceil(Math.hypot(x - px, y - py) / step))
        let last: number[] | null = null
        for (let k = 0; k <= pieces; k += 1) {
          const sx = px + (x - px) * k / pieces
          const sy = py + (y - py) * k / pieces
          const sz = sample(grid, sx, sy)
          const point = Number.isFinite(sz) ? [sx - grid.centerX, sz - grid.minZ + lift, -(sy - grid.centerY)] : null
          if (point && last && k > 0) vertices.push(...last, ...point)
          last = point
        }
      }
      previous = [x, y]
    }
  }
  if (!vertices.length) return null
  const buffer = new THREE.BufferGeometry()
  buffer.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  return new THREE.LineSegments(buffer, new THREE.LineBasicMaterial({ color: colorValue, transparent: opacity < 1, opacity }))
}

/** Tramos D8 (x/y del CRS de la malla) drapeados sobre el terreno. */
function networkLines(grid: Grid, segments: number[], lift: number) {
  const vertices: number[] = []
  for (let i = 0; i + 3 < segments.length; i += 4) {
    const z1 = sample(grid, segments[i], segments[i + 1])
    const z2 = sample(grid, segments[i + 2], segments[i + 3])
    if (!Number.isFinite(z1) || !Number.isFinite(z2)) continue
    vertices.push(
      segments[i] - grid.centerX, z1 - grid.minZ + lift, -(segments[i + 1] - grid.centerY),
      segments[i + 2] - grid.centerX, z2 - grid.minZ + lift, -(segments[i + 3] - grid.centerY),
    )
  }
  if (!vertices.length) return null
  const buffer = new THREE.BufferGeometry()
  buffer.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  return new THREE.LineSegments(buffer, new THREE.LineBasicMaterial({ color: layerStyle.flow.color }))
}

function outletMarker(grid: Grid, outlet: Coordinate | null | undefined) {
  if (!outlet || !grid.geo) return null
  const [a, b, c, d, e, f] = grid.geo
  const x = a * outlet.longitude + b * outlet.latitude + c
  const y = d * outlet.longitude + e * outlet.latitude + f
  const z = sample(grid, x, y)
  if (!Number.isFinite(z)) return null
  const height = (grid.maxZ - grid.minZ) * 0.12 || 20
  const geometry = new THREE.BufferGeometry().setFromPoints([
    new THREE.Vector3(x - grid.centerX, z - grid.minZ, -(y - grid.centerY)),
    new THREE.Vector3(x - grid.centerX, z - grid.minZ + height, -(y - grid.centerY)),
  ])
  return new THREE.Line(geometry, new THREE.LineBasicMaterial({ color: layerStyle.basin.color }))
}

function dispose(object: THREE.Object3D) {
  object.traverse((child) => {
    const item = child as THREE.Mesh
    item.geometry?.dispose()
    const material = item.material
    if (Array.isArray(material)) material.forEach((entry) => entry.dispose())
    else material?.dispose()
  })
}

export default function TerrainView({ scene, overlays = {}, caption }: {
  scene: Scene3D; overlays?: TerrainOverlays; caption?: string
}) {
  const grid = useMemo(() => makeGrid(scene), [scene])
  const host = useRef<HTMLDivElement>(null)
  const world = useRef<{ group: THREE.Group; layers: Partial<Record<LayerKey | 'outlet', THREE.Object3D>>; reset: () => void; tick?: (dt: number) => void } | null>(null)
  const [exaggeration, setExaggeration] = useState(1)
  const [visible, setVisible] = useState<Record<LayerKey, boolean>>({ streams: true, flow: true, basin: true, buildings: true })
  const [failed, setFailed] = useState(false)
  const [ready, setReady] = useState(0)
  const [animate, setAnimate] = useState(false)

  useEffect(() => {
    const element = host.current
    if (!element || !grid) return
    let renderer: THREE.WebGLRenderer
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
    } catch {
      setFailed(true)
      return
    }
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1))
    renderer.setClearColor(0x0d2a38)
    element.appendChild(renderer.domElement)
    renderer.domElement.setAttribute('aria-label', `Relieve 3D. Elevaciones de ${numbers.format(grid.minZ)} a ${numbers.format(grid.maxZ)} m.`)
    renderer.domElement.tabIndex = 0

    const view = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(35, 1, grid.size / 1000, grid.size * 20)
    view.add(new THREE.HemisphereLight(0xffffff, 0x1d2a33, 0.9))
    const sun = new THREE.DirectionalLight(0xffffff, 1.9)
    // Luz desde el noroeste con 45° de altura, como el sombreado cartográfico habitual.
    sun.position.set(-1, Math.SQRT2, -1).multiplyScalar(grid.size)
    view.add(sun)
    const group = new THREE.Group()
    group.add(terrainMesh(grid))
    view.add(group)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.enableDamping = true
    controls.maxPolarAngle = Math.PI * 0.48
    controls.minDistance = grid.size * 0.05
    controls.maxDistance = grid.size * 4
    const reset = () => {
      controls.target.set(0, (grid.maxZ - grid.minZ) / 2 * group.scale.y, 0)
      camera.position.set(-grid.size * 0.32, grid.size * 0.5, grid.size * 0.68)
      controls.update()
    }
    reset()
    world.current = { group, layers: {}, reset }
    setReady((value) => value + 1)

    const resize = () => {
      const width = element.clientWidth
      const height = element.clientHeight
      if (!width || !height) return
      renderer.setSize(width, height, false)
      renderer.domElement.style.width = '100%'
      renderer.domElement.style.height = '100%'
      camera.aspect = width / height
      camera.updateProjectionMatrix()
    }
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(element)
    let frame = 0
    const clock = new THREE.Clock()
    const loop = () => {
      world.current?.tick?.(clock.getDelta())
      controls.update()
      renderer.render(view, camera)
      frame = requestAnimationFrame(loop)
    }
    loop()
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      controls.dispose()
      dispose(view)
      renderer.dispose()
      renderer.domElement.remove()
      world.current = null
    }
  }, [grid])

  useEffect(() => {
    const current = world.current
    if (!current || !grid) return
    const lift = Math.max(0.5, grid.spacing * 0.08)
    const built: [LayerKey | 'outlet', THREE.Object3D | null][] = [
      ['streams', drapedLines(grid, overlays.streams, layerStyle.streams.color, lift, 0.55)],
      ['flow', scene.network?.segments_m.length
        ? networkLines(grid, scene.network.segments_m, lift * 1.5)
        : drapedLines(grid, overlays.flow, layerStyle.flow.color, lift * 1.5)],
      ['basin', drapedLines(grid, overlays.basin, layerStyle.basin.color, lift * 2)],
      ['buildings', drapedLines(grid, overlays.buildings, layerStyle.buildings.color, lift * 0.5, 0.8)],
      ['outlet', outletMarker(grid, overlays.outlet)],
    ]
    for (const [key, object] of built) {
      if (!object) continue
      object.visible = key === 'outlet' ? visible.basin : visible[key]
      current.group.add(object)
      current.layers[key] = object
    }
    return () => {
      for (const object of Object.values(current.layers)) {
        if (!object) continue
        current.group.remove(object)
        dispose(object)
      }
      current.layers = {}
    }
    // La visibilidad se aplica en el efecto siguiente sin reconstruir las líneas.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [grid, ready, scene.network, overlays.streams, overlays.flow, overlays.basin, overlays.buildings, overlays.outlet])

  // Partículas que recorren la red D8 encadenada: muestran el sentido del drenaje y la convergencia.
  const flowSegments = useMemo(() => {
    if (!grid) return null
    if (scene.network?.segments_m.length) return scene.network.segments_m
    const geo = grid.geo
    if (!geo || !overlays.flow) return null
    const out: number[] = []
    for (const ring of rings(overlays.flow)) {
      for (let k = 1; k < ring.length; k++) {
        const [lon1, lat1] = ring[k - 1]
        const [lon2, lat2] = ring[k]
        out.push(geo[0] * lon1 + geo[1] * lat1 + geo[2], geo[3] * lon1 + geo[4] * lat1 + geo[5],
          geo[0] * lon2 + geo[1] * lat2 + geo[2], geo[3] * lon2 + geo[4] * lat2 + geo[5])
      }
    }
    return out.length ? out : null
  }, [grid, scene.network, overlays.flow])

  useEffect(() => {
    const current = world.current
    if (!current || !grid || !flowSegments || !animate) return
    const chain = chainSegments(flowSegments, grid.spacing / 20)
    const segments = chain.length.length
    const count = Math.min(4000, Math.max(400, Math.round(segments * 0.6)))
    const walkers = new FlowWalkers(chain, count, 5)
    const lift = Math.max(0.5, grid.spacing * 0.08) * 3
    const positions = new Float32Array(count * 3)
    const geometry = new THREE.BufferGeometry()
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    const points = new THREE.Points(geometry, new THREE.PointsMaterial({
      color: 0xbff4ff, size: 3.5, sizeAttenuation: false, transparent: true, opacity: 0.95, depthWrite: false,
    }))
    points.frustumCulled = false
    current.group.add(points)
    const place = () => {
      for (let p = 0; p < count; p++) {
        const [x, y] = walkers.position(p)
        const z = sample(grid, x, y)
        positions[3 * p] = x - grid.centerX
        positions[3 * p + 1] = (Number.isFinite(z) ? z - grid.minZ : 0) + lift
        positions[3 * p + 2] = -(y - grid.centerY)
      }
      geometry.attributes.position.needsUpdate = true
    }
    place()
    current.tick = (dt) => { walkers.step(dt); place() }
    return () => {
      current.tick = undefined
      current.group.remove(points)
      dispose(points)
    }
  }, [grid, ready, flowSegments, animate])

  // Con una red IGAC densa (1:25 000 del municipio) los cauces tapan la red D8: se ocultan al inicio.
  useEffect(() => {
    const dense = (overlays.streams?.features.length ?? 0) > 2000
    setVisible((current) => ({ ...current, streams: !dense }))
  }, [overlays.streams])

  useEffect(() => {
    const current = world.current
    if (!current) return
    current.group.scale.y = exaggeration
    for (const key of Object.keys(visible) as LayerKey[]) {
      const object = current.layers[key]
      if (object) object.visible = visible[key]
    }
    if (current.layers.outlet) current.layers.outlet.visible = visible.basin
  }, [exaggeration, visible, ready])

  if (!grid) return <p className="muted">La malla de elevación no tiene datos válidos.</p>
  if (failed) return <p className="muted">El navegador no permite WebGL; no se puede mostrar el relieve 3D.</p>

  const available: [LayerKey, boolean][] = [
    ['streams', !!overlays.streams], ['flow', !!overlays.flow || !!scene.network], ['basin', !!overlays.basin], ['buildings', !!overlays.buildings],
  ]
  return <section aria-label="Visualización tridimensional del terreno" style={{ display: 'grid', gap: 10 }}>
    <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
      <h3 style={{ margin: 0 }}>Relieve 3D</h3>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
        <label className="button button-small">
          Escala vertical
          <select aria-label="Escala vertical" value={exaggeration} style={{ minHeight: 0, padding: '2px 3px' }} onChange={(event) => setExaggeration(Number(event.target.value))}>
            {[1, 1.5, 2, 3, 5].map((value) => <option key={value} value={value}>{String(value).replace('.', ',')}×</option>)}
          </select>
        </label>
        {flowSegments && <button className="button button-small" type="button" aria-pressed={animate} onClick={() => setAnimate(!animate)}>{animate ? '❚❚ Pausar flujo' : '▶ Animar flujo'}</button>}
        <button className="button button-small" type="button" onClick={() => world.current?.reset()}>Restablecer vista</button>
      </div>
    </div>
    <div ref={host} style={{ width: '100%', height: 'clamp(280px, 52vw, 560px)', borderRadius: 10, overflow: 'hidden', cursor: 'grab', touchAction: 'none' }} />
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, fontSize: 12, alignItems: 'center' }}>
      {available.filter(([, present]) => present).map(([key]) => <label key={key} style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
        <input type="checkbox" checked={visible[key]} onChange={(event) => setVisible({ ...visible, [key]: event.target.checked })} />
        <span aria-hidden="true" style={{ width: 14, height: 3, background: layerStyle[key].color, borderRadius: 2 }} />
        {layerStyle[key].label}
      </label>)}
    </div>
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, fontSize: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <span>{numbers.format(grid.minZ)} m</span>
        <span aria-hidden="true" style={{ background: 'linear-gradient(90deg, #145170, #1e8b87, #92b680, #e7dbac)', width: 92, height: 8, borderRadius: 6 }} />
        <span>{numbers.format(grid.maxZ)} m</span>
      </div>
      <span>Arrastra para girar, rueda para acercar, botón derecho para desplazar.</span>
    </div>
    <p className="muted" style={{ margin: 0, fontSize: 12 }}>
      Malla de {grid.columns} × {grid.rows} vértices, separación de {numbers.format(grid.spacing)} m{scene.aggregation ? ` (${scene.aggregation.toLowerCase()})` : ''}.
      {scene.network ? ` Red D8 con área contribuyente ≥ ${String(Number(scene.network.threshold_km2.toPrecision(2))).replace('.', ',')} km² (área topográfica, no inundación).` : ''}
      {overlays.buildings ? ' Las edificaciones se muestran solo como huellas: la cartografía IGAC no informa su altura.' : ''}
      {caption ? ` ${caption}` : ''}
    </p>
    {flowSegments && <p className="muted" style={{ margin: 0, fontSize: 12 }}>
      «Animar flujo» mueve partículas por la red D8, celda a celda, en el sentido en que drena el terreno; donde se juntan los tramos se juntan las partículas.
      Es una visualización de las direcciones de flujo calculadas: su rapidez es ilustrativa y no representa caudal, velocidad ni profundidad.
      Para ver cuánta agua escurre con una lluvia dada, usa la simulación de lluvia-escorrentía en <a href="#ciudad">Ciudad 3D</a>.
    </p>}
  </section>
}
