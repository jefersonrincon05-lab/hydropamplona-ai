/** Datos y geometría del gemelo urbano 3D (data/ciudad3d, generado por data/preparar_ciudad3d.py).
 *
 * Coordenadas locales: metros de EPSG:9377 respecto a ``manifest.origin`` (x al este, y al norte).
 * En three.js: X = x, Y = cota − Z_REF (la exageración vertical se aplica con la escala del grupo),
 * Z = −y.
 */
import * as THREE from 'three'

export const Z_REF = 2300
const BASE = '/data/ciudad3d/'

type Affine = [number, number, number, number, number, number]

interface GridInfo {
  file: string
  rows: number
  columns: number
  transform: Affine
  encoding: { dtype: string; scale: number; offset: number; nodata: number }
  min_m: number
  max_m: number
  source: string
  vertical_datum?: string
  vertical_shift_m?: number
  vertical_shift_note?: string
}

export interface CityManifest {
  crs: string
  origin: { x: number; y: number; longitude: number; latitude: number }
  geo_to_local: Affine
  local_to_geo: Affine
  geo_fit_max_error_m: number
  urban_terrain: GridInfo
  regional_terrain: GridInfo
  textures: Record<'urban' | 'regional', { file: string; pixel_m: number; extent: [number, number, number, number] }>
  classes: { index: number; name: string; color: string }[]
  buildings: { file: string; count: number }
  names: { file: string; count: number }
  trees: { file: string; count: number }
  credits: string[]
}

export interface Building {
  r: [number, number][][]
  z0: number
  z1: number
  a: number
  t: number
  d?: string
}

export interface PlaceName { n: string; x: number; y: number; z: number | null; c: number; s: number }

export interface Grid {
  rows: number
  columns: number
  /** Coordenadas locales del centro de la celda (0, 0) y paso (y decrece con la fila). */
  x0: number
  y0: number
  step: number
  values: Float32Array
}

export interface CityData {
  manifest: CityManifest
  urban: Grid
  regional: Grid
  buildings: Building[]
  names: PlaceName[]
  trees: number[][]
  urbanTexture: THREE.Texture
  regionalTexture: THREE.Texture
}

async function json<T>(name: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(BASE + name, { signal })
  if (!response.ok) throw new Error(`No se pudo cargar ${name} (${response.status}).`)
  return response.json() as Promise<T>
}

async function grid(info: GridInfo, signal: AbortSignal): Promise<Grid> {
  const response = await fetch(BASE + info.file, { signal })
  if (!response.ok) throw new Error(`No se pudo cargar ${info.file} (${response.status}).`)
  const raw = new DataView(await response.arrayBuffer())
  const count = info.rows * info.columns
  const values = new Float32Array(count)
  const { scale, offset, nodata } = info.encoding
  for (let index = 0; index < count; index++) {
    const code = raw.getUint16(index * 2, true)
    values[index] = code === nodata ? NaN : offset + code * scale
  }
  const [a, , c, , e, f] = info.transform
  return { rows: info.rows, columns: info.columns, x0: c + a / 2, y0: f + e / 2, step: a, values }
}

function texture(name: string, signal: AbortSignal): Promise<THREE.Texture> {
  return new Promise((resolve, reject) => {
    const loader = new THREE.TextureLoader()
    signal.addEventListener('abort', () => reject(new DOMException('Cancelado', 'AbortError')))
    loader.load(BASE + name, (map) => {
      map.colorSpace = THREE.SRGBColorSpace
      map.anisotropy = 8
      resolve(map)
    }, undefined, () => reject(new Error(`No se pudo cargar ${name}.`)))
  })
}

export async function loadCity(signal: AbortSignal, progress: (step: string) => void): Promise<CityData> {
  progress('Manifiesto')
  const manifest = await json<CityManifest>('manifest.json', signal)
  progress('Terreno y cobertura')
  const [urban, regional, urbanTexture, regionalTexture] = await Promise.all([
    grid(manifest.urban_terrain, signal), grid(manifest.regional_terrain, signal),
    texture(manifest.textures.urban.file, signal), texture(manifest.textures.regional.file, signal),
  ])
  progress('Edificaciones, vegetación y nombres')
  const [buildings, names, trees] = await Promise.all([
    json<{ edificaciones: Building[] }>(manifest.buildings.file, signal),
    json<{ nombres: PlaceName[] }>(manifest.names.file, signal),
    json<{ arboles: number[][] }>(manifest.trees.file, signal),
  ])
  return {
    manifest, urban, regional, urbanTexture, regionalTexture,
    buildings: buildings.edificaciones, names: names.nombres, trees: trees.arboles,
  }
}

/** Interpolación bilineal; NaN fuera de la malla o junto a celdas sin dato. */
export function sampleGrid(g: Grid, x: number, y: number): number {
  const column = (x - g.x0) / g.step
  const row = (g.y0 - y) / g.step
  if (column < 0 || row < 0 || column > g.columns - 1 || row > g.rows - 1) return NaN
  const c0 = Math.min(Math.floor(column), g.columns - 2)
  const r0 = Math.min(Math.floor(row), g.rows - 2)
  const fx = column - c0
  const fy = row - r0
  const v = g.values
  const i = r0 * g.columns + c0
  const top = v[i] * (1 - fx) + v[i + 1] * fx
  const bottom = v[i + g.columns] * (1 - fx) + v[i + g.columns + 1] * fx
  return top * (1 - fy) + bottom * fy
}

export interface HeightSample { z: number; source: 'urbano' | 'regional' | null }

export function makeHeight(data: Pick<CityData, 'urban' | 'regional'>) {
  return (x: number, y: number): HeightSample => {
    const urban = sampleGrid(data.urban, x, y)
    if (Number.isFinite(urban)) return { z: urban, source: 'urbano' }
    const regional = sampleGrid(data.regional, x, y)
    if (Number.isFinite(regional)) return { z: regional, source: 'regional' }
    return { z: NaN, source: null }
  }
}

export function applyAffine(t: Affine, a: number, b: number): [number, number] {
  return [t[0] * a + t[1] * b + t[2], t[3] * a + t[4] * b + t[5]]
}

/** Malla de altura con normales analíticas y UV en la extensión de la textura. */
export function terrainGeometry(g: Grid, extent: [number, number, number, number], below?: (x: number, y: number) => number) {
  const { rows, columns, values, step } = g
  const count = rows * columns
  const position = new Float32Array(count * 3)
  const normal = new Float32Array(count * 3)
  const uv = new Float32Array(count * 2)
  const heights = new Float32Array(count)
  const [minx, miny, maxx, maxy] = extent
  for (let row = 0; row < rows; row++) {
    for (let column = 0; column < columns; column++) {
      const i = row * columns + column
      const x = g.x0 + column * step
      const y = g.y0 - row * step
      let z = values[i]
      // La malla regional se hunde 2 m bajo el DTM urbano donde ambos existen, para que el
      // DSM (que incluye vegetación y edificios) no tape el borde del modelo urbano.
      if (below && Number.isFinite(z)) {
        const urban = below(x, y)
        if (Number.isFinite(urban)) z = Math.min(z, urban - 2)
      }
      heights[i] = z
      position[i * 3] = x
      position[i * 3 + 1] = Number.isFinite(z) ? z - Z_REF : 0
      position[i * 3 + 2] = -y
      uv[i * 2] = (x - minx) / (maxx - minx)
      uv[i * 2 + 1] = (y - miny) / (maxy - miny)
    }
  }
  const at = (row: number, column: number, fallback: number) => {
    const value = heights[Math.max(0, Math.min(rows - 1, row)) * columns + Math.max(0, Math.min(columns - 1, column))]
    return Number.isFinite(value) ? value : fallback
  }
  for (let row = 0; row < rows; row++) {
    for (let column = 0; column < columns; column++) {
      const i = row * columns + column
      const z = Number.isFinite(heights[i]) ? heights[i] : 0
      const dzdx = (at(row, column + 1, z) - at(row, column - 1, z)) / (2 * step)
      const dzdy = (at(row - 1, column, z) - at(row + 1, column, z)) / (2 * step)
      // Normal de z = f(x, y) en ejes three (X = x, Y = z, Z = −y).
      const length = Math.hypot(dzdx, 1, dzdy)
      normal[i * 3] = -dzdx / length
      normal[i * 3 + 1] = 1 / length
      normal[i * 3 + 2] = dzdy / length
    }
  }
  const indices: number[] = []
  const valid = (i: number) => Number.isFinite(heights[i])
  for (let row = 0; row < rows - 1; row++) {
    for (let column = 0; column < columns - 1; column++) {
      const a = row * columns + column
      const b = a + 1
      const c = a + columns
      const d = c + 1
      if (valid(a) && valid(c) && valid(b)) indices.push(a, c, b)
      if (valid(b) && valid(c) && valid(d)) indices.push(b, c, d)
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(position, 3))
  geometry.setAttribute('normal', new THREE.BufferAttribute(normal, 3))
  geometry.setAttribute('uv', new THREE.BufferAttribute(uv, 2))
  geometry.setIndex(new THREE.BufferAttribute(count > 65535 ? Uint32Array.from(indices) : Uint16Array.from(indices), 1))
  geometry.computeBoundingSphere()
  geometry.computeBoundingBox()
  return geometry
}

const ROOF = new THREE.Color('#ece6dc')
const WALL = new THREE.Color('#cbbfae')
const TANK = new THREE.Color('#9fb3c2')
const MONUMENT = new THREE.Color('#d9c38c')

export interface BuildingMesh {
  geometry: THREE.BufferGeometry
  /** Edificación de cada triángulo (para la selección por rayo). */
  triangleBuilding: Int32Array
  /** Por vértice: edificación y si pertenece a la cubierta. */
  vertexBuilding: Int32Array
  vertexRoof: Uint8Array
  update: (height: (index: number) => number, exaggeration: number) => void
}

/** Extrusión de las huellas IGAC: base 1 m bajo la cota mínima, cubierta plana. */
export function buildingGeometry(buildings: Building[]): BuildingMesh {
  const positions: number[] = []
  const colors: number[] = []
  const triangleBuilding: number[] = []
  const vertexBuilding: number[] = []
  const vertexRoof: number[] = []
  const push = (x: number, y: number, roof: boolean, index: number, color: THREE.Color) => {
    positions.push(x, 0, -y)
    colors.push(color.r, color.g, color.b)
    vertexBuilding.push(index)
    vertexRoof.push(roof ? 1 : 0)
  }
  buildings.forEach((building, index) => {
    const special = building.d === 'Tanque' ? TANK : building.d === 'Monumento' ? MONUMENT : null
    const tint = 0.93 + ((index * 2654435761) % 1000) / 1000 * 0.1
    const roofColor = (special ?? ROOF).clone().multiplyScalar(tint)
    const wallColor = (special ? special.clone().multiplyScalar(0.85) : WALL).clone().multiplyScalar(tint)
    const rings = building.r.map((ring) => {
      const points = ring.map(([x, y]) => new THREE.Vector2(x, y))
      if (points.length > 1 && points[0].equals(points[points.length - 1])) points.pop()
      return points
    }).filter((ring) => ring.length >= 3)
    if (!rings.length) return
    const [outer, ...holes] = rings
    if (THREE.ShapeUtils.isClockWise(outer)) outer.reverse()
    holes.forEach((hole) => { if (!THREE.ShapeUtils.isClockWise(hole)) hole.reverse() })
    const all = [outer, ...holes].flat()
    for (const [a, b, c] of THREE.ShapeUtils.triangulateShape(outer, holes)) {
      // Antihorario en planta (x, y) → con Z = −y la cara mira hacia +Y.
      for (const k of [a, b, c]) push(all[k].x, all[k].y, true, index, roofColor)
      triangleBuilding.push(index)
    }
    for (const ring of [outer, ...holes]) {
      for (let k = 0; k < ring.length; k++) {
        const p = ring[k]
        const q = ring[(k + 1) % ring.length]
        push(p.x, p.y, false, index, wallColor); push(q.x, q.y, false, index, wallColor); push(q.x, q.y, true, index, wallColor)
        push(p.x, p.y, false, index, wallColor); push(q.x, q.y, true, index, wallColor); push(p.x, p.y, true, index, wallColor)
        triangleBuilding.push(index, index)
      }
    }
  })
  const geometry = new THREE.BufferGeometry()
  const position = new THREE.BufferAttribute(new Float32Array(positions), 3)
  geometry.setAttribute('position', position)
  geometry.setAttribute('color', new THREE.BufferAttribute(new Float32Array(colors), 3))
  const vb = Int32Array.from(vertexBuilding)
  const vr = Uint8Array.from(vertexRoof)
  const update = (height: (index: number) => number, exaggeration: number) => {
    const array = position.array as Float32Array
    for (let v = 0; v < vb.length; v++) {
      const building = buildings[vb[v]]
      array[v * 3 + 1] = vr[v] ? building.z1 - Z_REF + height(vb[v]) / exaggeration : building.z0 - 1 - Z_REF
    }
    position.needsUpdate = true
    geometry.computeVertexNormals()
    geometry.computeBoundingSphere()
    geometry.computeBoundingBox()
  }
  return { geometry, triangleBuilding: Int32Array.from(triangleBuilding), vertexBuilding: vb, vertexRoof: vr, update }
}

export function polygonArea(points: [number, number][]) {
  let sum = 0
  for (let i = 0; i < points.length; i++) {
    const [x1, y1] = points[i]
    const [x2, y2] = points[(i + 1) % points.length]
    sum += x1 * y2 - x2 * y1
  }
  return Math.abs(sum) / 2
}

export function niceLength(target: number) {
  const power = 10 ** Math.floor(Math.log10(target))
  for (const m of [5, 2, 1]) if (m * power <= target) return m * power
  return power
}

export function formatLength(m: number) {
  return m >= 1000 ? `${(m / 1000).toLocaleString('es-CO', { maximumFractionDigits: 2 })} km` : `${m.toLocaleString('es-CO', { maximumFractionDigits: m < 10 ? 1 : 0 })} m`
}
