import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { MapControls } from 'three/examples/jsm/controls/MapControls.js'
import { Line2 } from 'three/examples/jsm/lines/Line2.js'
import { LineGeometry } from 'three/examples/jsm/lines/LineGeometry.js'
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js'
import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js'
import { LineSegmentsGeometry } from 'three/examples/jsm/lines/LineSegmentsGeometry.js'
import {
  Box, CloudRain, Crosshair, Pause, Play, RotateCcw, Layers, Maximize2, MousePointerClick, Ruler, Spline, SquareDashed, Sun, Trash2, X,
} from 'lucide-react'
import {
  applyAffine, buildingGeometry, formatLength, loadCity, makeHeight, niceLength, polygonArea, terrainGeometry, Z_REF,
  type BuildingMesh, type CityData, type PlaceName,
} from './city3d'
import type { Catchment } from './SpatialAnalysis'
import type { Basin, TerrainResult } from './types'
import type { VersionInfo } from './version'
import { NumericField } from './fields'
import { loadSimGrid, RunoffSim, type RainEvent, type SimDomain, type SimGrid } from './rainsim'
import { classOf, cssGradient, fetchRunoffScale, formatDischarge, rampColor, scalePosition, type RunoffScale } from './runoffScale'

type Mode = 'realista' | 'topografico' | 'hidrologico'
type Tool = 'consulta' | 'distancia' | 'area' | 'perfil'
type LayerKey = 'edificaciones' | 'arboles' | 'nombres' | 'cauces' | 'red' | 'cuenca' | 'regional'
type Local = [number, number]

interface Selection {
  kind: 'edificacion' | 'terreno'
  point: Local
  z: number
  source: 'urbano' | 'regional' | null
  building?: number
}

interface Engine {
  setMode: (mode: Mode) => void
  setLayers: (layers: Record<LayerKey, boolean>) => void
  setExaggeration: (value: number) => void
  setShadows: (on: boolean) => void
  setBuildingHeights: (height: (index: number) => number) => void
  setSelection: (index: number | null, point: Local | null) => void
  setStreams: (lines: { points: Local[]; major: boolean }[] | null) => void
  setNetwork: (segments: number[] | null, areas: number[]) => void
  setBasin: (rings: Local[][] | null, outlet: Local | null, variant?: 'local' | 'global') => void
  setMeasure: (points: Local[], closed: boolean) => void
  setView2D: (on: boolean) => void
  flyTo: (view: keyof typeof VIEWS) => void
  northUp: () => void
  setTool: (tool: Tool) => void
  setSimulation: (sim: RunoffSim | null) => void
  setPlayback: (playing: boolean, speed: number) => void
  setRunoffStyle: (style: RunoffStyle) => void
  refreshWater: () => void
  capture: () => string
  dispose: () => void
}

/** Presentación de la escorrentía: escala (fija durante el evento), transparencia, grosor y capas. */
export interface RunoffStyle {
  scale: Pick<RunoffScale, 'minimo' | 'maximo'> | null
  opacity: number
  width: number
  cells: boolean
  trails: boolean
  particles: boolean
  rain: boolean
  network: boolean
}

const DEFAULT_STYLE: RunoffStyle = { scale: null, opacity: 0.85, width: 2.2, cells: true, trails: true, particles: true, rain: true, network: true }

const LAYER_LABELS: Record<LayerKey, string> = {
  edificaciones: 'Edificaciones (IGAC, altura estimada)',
  arboles: 'Arbolado (IGAC, símbolos)',
  nombres: 'Nombres geográficos (IGAC)',
  cauces: 'Ríos y quebradas (IGAC)',
  red: 'Red de drenaje D8 (DTM 4 m)',
  cuenca: 'Cuenca delimitada',
  regional: 'Montañas del entorno (Copernicus 30 m)',
}

/** Vistas predefinidas: objetivo local (x, y), distancia, inclinación y azimut de la cámara (grados). */
const VIEWS = {
  general: { label: 'Vista general de la cabecera', target: [0, 300], distance: 4200, polar: 52, azimuth: 200 },
  centro: { label: 'Centro histórico (Parque Águeda Gallardo)', target: [44, 676], distance: 650, polar: 55, azimuth: 160 },
  rio: { label: 'Valle del río Pamplonita', target: [250, 420], distance: 1500, polar: 62, azimuth: 250 },
  universidad: { label: 'Universidad de Pamplona', target: [-30, 1700], distance: 900, polar: 55, azimuth: 190 },
  valle: { label: 'Entorno montañoso', target: [0, 0], distance: 15000, polar: 58, azimuth: 205 },
} as const

/** Dominios de la simulación: la zona completa del gemelo (recuadro regional) o solo la cabecera. */
const SIM_DOMAINS: Record<SimDomain, { label: string; detail: string; networkKm2: number; majorKm2: number; lift: number }> = {
  zona: { label: 'Zona completa', detail: '18 × 18 km · celdas de 30 m (DSM Copernicus)', networkKm2: 0.1, majorKm2: 5, lift: 2.5 },
  cabecera: { label: 'Cabecera urbana', detail: 'casco urbano · celdas de 8 m (DTM IGAC)', networkKm2: 0.02, majorKm2: 0.5, lift: 0.8 },
}

const MODE_LABEL: Record<Mode, string> = { realista: 'Realista', topografico: 'Topográfico', hidrologico: 'Hidrológico' }
const SUN = new THREE.Vector3(-0.55, 0.78, -0.3).normalize()
const HYPSO = ['#2f6e5a', '#6f9a5a', '#b9b670', '#d8b27a', '#b9876a', '#efe7dd']
const NETWORK_CLASSES = [
  { min: 0, label: '0,01 – 0,05 km²', color: '#7cc7f2' },
  { min: 0.05, label: '0,05 – 0,5 km²', color: '#3c9be0' },
  { min: 0.5, label: '0,5 – 5 km²', color: '#1d64c4' },
  { min: 5, label: '> 5 km²', color: '#16378f' },
]
const numbers = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 0 })
const decimals = new Intl.NumberFormat('es-CO', { maximumFractionDigits: 1, minimumFractionDigits: 1 })

function terrainMaterial(map: THREE.Texture, uniforms: Record<string, THREE.IUniform>, interval: number, regional: boolean) {
  const material = new THREE.MeshLambertMaterial({ map })
  if (regional) {
    material.polygonOffset = true
    material.polygonOffsetFactor = 2
    material.polygonOffsetUnits = 2
  }
  const local: Record<string, THREE.IUniform> = { uInterval: { value: interval } }
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms, local)
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uZRef;\nvarying float vElev;\nvarying vec2 vLocal;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvElev = position.y + uZRef;\nvLocal = vec2(position.x, -position.z);')
    const stops = HYPSO.map((hex) => `vec3(${new THREE.Color(hex).toArray().map((v) => v.toFixed(4)).join(', ')})`)
    const ramp = stops.slice(1).map((stop, index) => `if (s <= ${index + 1}.0) return mix(${stops[index]}, ${stop}, s - ${index}.0);`).join('\n  ')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
uniform int uMode;
uniform float uMin;
uniform float uMax;
uniform float uInterval;
uniform sampler2D uWater;
uniform float uWaterOn;
uniform vec4 uWaterRect;
varying float vElev;
varying vec2 vLocal;
vec3 hypso(float t) {
  float s = t * ${HYPSO.length - 1}.0;
  ${ramp}
  return ${stops[stops.length - 1]};
}
float contourLine(float value, float interval) {
  float w = fwidth(value);
  float d = abs(fract(value / interval + 0.5) - 0.5) * interval;
  return (1.0 - smoothstep(0.4 * w, 1.4 * w, d)) * (1.0 - smoothstep(interval * 0.25, interval * 0.6, w));
}`)
      .replace('#include <map_fragment>', `#include <map_fragment>
if (uMode == 1) {
  float t = clamp((vElev - uMin) / (uMax - uMin), 0.0, 1.0);
  vec3 c = hypso(t);
  c = mix(c, c * 0.62, contourLine(vElev, uInterval) * 0.55);
  c = mix(c, c * 0.35, contourLine(vElev, uInterval * 5.0));
  diffuseColor.rgb = c;
} else if (uMode == 2) {
  vec3 base = diffuseColor.rgb;
  float gray = dot(base, vec3(0.299, 0.587, 0.114));
  bool water = base.b > base.r + 0.06 && base.b > base.g;
  diffuseColor.rgb = water ? vec3(0.08, 0.32, 0.72) : mix(vec3(gray), base, 0.2) * 0.55 + 0.42;
}
if (uWaterOn > 0.5) {
  vec2 wuv = vec2((vLocal.x - uWaterRect.x) / uWaterRect.z, (uWaterRect.y - vLocal.y) / uWaterRect.w);
  if (wuv.x >= 0.0 && wuv.x <= 1.0 && wuv.y >= 0.0 && wuv.y <= 1.0) {
    vec4 w = texture2D(uWater, wuv);
    // Oscurece el terreno bajo la lámina para que los tonos claros de caudal bajo contrasten.
    diffuseColor.rgb = mix(diffuseColor.rgb * (1.0 - 0.45 * w.a), w.rgb, w.a);
  }
}`)
  }
  material.customProgramCacheKey = () => `ciudad3d-${regional}`
  return material
}

function lineMaterial(color: string, width: number, opacity = 1) {
  return new LineMaterial({ color: new THREE.Color(color).getHex(), linewidth: width, transparent: opacity < 1, opacity, depthTest: true })
}

function createEngine(container: HTMLDivElement, labels: HTMLDivElement, data: CityData, events: {
  cursor: (point: Local | null, z: number, source: string | null) => void
  pick: (selection: Selection | null) => void
  measure: (point: Local) => void
  view: (azimuth: number, metersPerPixel: number) => void
  simTick: (sim: RunoffSim) => void
}): Engine {
  const height = makeHeight(data)
  const renderer = new THREE.WebGLRenderer({ antialias: true, logarithmicDepthBuffer: true, preserveDrawingBuffer: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = THREE.PCFSoftShadowMap
  container.appendChild(renderer.domElement)
  const scene = new THREE.Scene()
  const sky = new THREE.Color('#c4d7e8')
  scene.background = sky
  scene.fog = new THREE.Fog(sky, 7000, 30000)
  const camera = new THREE.PerspectiveCamera(45, 1, 0.5, 80000)
  camera.rotation.order = 'YXZ'
  const controls = new MapControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.12
  controls.screenSpacePanning = false
  controls.zoomToCursor = true
  controls.minDistance = 15
  controls.maxDistance = 32000
  controls.maxPolarAngle = THREE.MathUtils.degToRad(86)

  scene.add(new THREE.HemisphereLight('#e2ecf6', '#6a6650', 1.05))
  const sun = new THREE.DirectionalLight('#fff3df', 2.1)
  sun.castShadow = true
  sun.shadow.mapSize.set(4096, 4096)
  sun.shadow.bias = -0.0004
  sun.shadow.normalBias = 0.6
  scene.add(sun, sun.target)

  const world = new THREE.Group()
  scene.add(world)
  let exaggeration = 1
  const uniforms: Record<string, THREE.IUniform> = {
    uMode: { value: 0 }, uZRef: { value: Z_REF },
    uMin: { value: data.manifest.urban_terrain.min_m }, uMax: { value: 2800 },
    uWater: { value: new THREE.DataTexture(new Uint8Array(4), 1, 1) }, uWaterOn: { value: 0 }, uWaterRect: { value: new THREE.Vector4(0, 0, 1, 1) },
  }
  const urbanMesh = new THREE.Mesh(
    terrainGeometry(data.urban, data.manifest.textures.urban.extent),
    terrainMaterial(data.urbanTexture, uniforms, 5, false),
  )
  urbanMesh.receiveShadow = true
  const regionalMesh = new THREE.Mesh(
    terrainGeometry(data.regional, data.manifest.textures.regional.extent, (x, y) => {
      const value = height(x, y)
      return value.source === 'urbano' ? value.z : NaN
    }),
    terrainMaterial(data.regionalTexture, uniforms, 25, true),
  )
  regionalMesh.receiveShadow = true
  world.add(regionalMesh, urbanMesh)

  const buildings: BuildingMesh = buildingGeometry(data.buildings)
  const buildingMesh = new THREE.Mesh(buildings.geometry, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }))
  buildingMesh.castShadow = true
  buildingMesh.receiveShadow = true
  world.add(buildingMesh)
  let buildingHeight: (index: number) => number = () => 6

  // Arbolado: copas simbólicas con el radio del polígono IGAC (no es un inventario de árboles).
  const crown = new THREE.IcosahedronGeometry(1, 1)
  crown.translate(0, 1, 0)
  const trees = new THREE.InstancedMesh(crown, new THREE.MeshLambertMaterial({ color: '#4f7a3a' }), data.trees.length)
  trees.castShadow = true
  const treeColor = new THREE.Color()
  data.trees.forEach((_tree, index) => trees.setColorAt(index, treeColor.setHSL(0.26 + (index % 7) * 0.01, 0.38, 0.34 + (index % 5) * 0.03)))
  world.add(trees)
  const placeTrees = () => {
    const matrix = new THREE.Matrix4()
    data.trees.forEach(([x, y, z, r], index) => {
      const radius = Math.max(1.6, Math.min(r, 6))
      matrix.makeScale(radius, (radius * 1.15) / exaggeration, radius).setPosition(x, z - Z_REF, -y)
      trees.setMatrixAt(index, matrix)
    })
    trees.instanceMatrix.needsUpdate = true
    trees.computeBoundingSphere()
  }

  const selectionMaterial = new THREE.MeshBasicMaterial({ color: '#ff8a3d', transparent: true, opacity: 0.55, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, side: THREE.DoubleSide })
  let selected: { mesh: THREE.Mesh; mesh3: BuildingMesh; index: number } | null = null
  const marker = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), new THREE.MeshBasicMaterial({ color: '#ff8a3d' }))
  marker.visible = false
  scene.add(marker)

  const resolution = new THREE.Vector2(1, 1)
  const fatMaterials: LineMaterial[] = []
  const trackMaterial = (material: LineMaterial) => { material.resolution.copy(resolution); fatMaterials.push(material); return material }
  let network: LineSegments2 | null = null
  let streams: THREE.Group | null = null
  // Durante la simulación los cauces IGAC se atenúan para que se vea el color del caudal de la red.
  const dimStreams = () => {
    streams?.children.forEach((child) => {
      const material = (child as LineSegments2).material as LineMaterial
      material.transparent = true
      material.opacity = sim ? 0.35 : 1
      material.needsUpdate = true
    })
    invalidate()
  }
  const basins: Record<'local' | 'global', THREE.Group | null> = { local: null, global: null }
  let measure: THREE.Group | null = null
  const layers: Record<LayerKey, boolean> = { edificaciones: true, arboles: true, nombres: true, cauces: true, red: false, cuenca: true, regional: true }

  const terrainY = (x: number, y: number) => {
    const sample = height(x, y)
    return Number.isFinite(sample.z) ? (sample.z - Z_REF) * exaggeration : NaN
  }

  /** Polilínea sobre el terreno, densificada cada `step` metros y elevada `lift` metros. */
  const draped = (points: Local[], closed: boolean, step: number, lift: number) => {
    const out: number[] = []
    const path = closed ? [...points, points[0]] : points
    for (let i = 0; i < path.length - 1; i++) {
      const [x1, y1] = path[i]
      const [x2, y2] = path[i + 1]
      const n = Math.max(1, Math.ceil(Math.hypot(x2 - x1, y2 - y1) / step))
      for (let k = i === 0 ? 0 : 1; k <= n; k++) {
        const x = x1 + ((x2 - x1) * k) / n
        const y = y1 + ((y2 - y1) * k) / n
        const z = height(x, y).z
        out.push(x, Number.isFinite(z) ? z - Z_REF + lift : 0, -y)
      }
    }
    return out
  }

  let dirty = true
  let mode2d = false
  let tool: Tool = 'consulta'
  let flight: { from: THREE.Vector3; to: THREE.Vector3; fromTarget: THREE.Vector3; toTarget: THREE.Vector3; start: number } | null = null
  const invalidate = () => { dirty = true }
  controls.addEventListener('change', invalidate)

  const resize = () => {
    const { clientWidth: width, clientHeight: h } = container
    renderer.setSize(width, h)
    camera.aspect = width / Math.max(1, h)
    camera.updateProjectionMatrix()
    resolution.set(width, h)
    fatMaterials.forEach((material) => material.resolution.copy(resolution))
    invalidate()
  }
  const observer = new ResizeObserver(resize)
  observer.observe(container)

  const placeCamera = (view: (typeof VIEWS)[keyof typeof VIEWS], animate: boolean) => {
    const [tx, ty] = view.target
    const tz = height(tx, ty).z
    const target = new THREE.Vector3(tx, Number.isFinite(tz) ? (tz - Z_REF) * exaggeration : 0, -ty)
    const polar = THREE.MathUtils.degToRad(mode2d ? 0.01 : view.polar)
    const azimuth = THREE.MathUtils.degToRad(view.azimuth)
    // Azimut desde el norte, en sentido horario: la cámara se ubica en esa dirección desde el objetivo.
    const offset = new THREE.Vector3(Math.sin(polar) * Math.sin(azimuth), Math.cos(polar), -Math.sin(polar) * Math.cos(azimuth)).multiplyScalar(view.distance)
    const position = target.clone().add(offset)
    if (animate) flight = { from: camera.position.clone(), to: position, fromTarget: controls.target.clone(), toTarget: target, start: performance.now() }
    else { camera.position.copy(position); controls.target.copy(target); controls.update() }
    invalidate()
  }

  const ray = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  const rayFrom = (event: PointerEvent | MouseEvent) => {
    const rect = renderer.domElement.getBoundingClientRect()
    pointer.set(((event.clientX - rect.left) / rect.width) * 2 - 1, -((event.clientY - rect.top) / rect.height) * 2 + 1)
    ray.setFromCamera(pointer, camera)
    return ray.ray
  }
  /** Intersección rayo-terreno por avance adaptativo y bisección sobre la función de altura. */
  const marchTerrain = (r: THREE.Ray): { point: THREE.Vector3; distance: number } | null => {
    const p = new THREE.Vector3()
    let previous = 0
    let t = 0
    for (let i = 0; i < 4000 && t < 60000; i++) {
      r.at(t, p)
      const ground = terrainY(p.x, -p.z)
      if (Number.isFinite(ground) && p.y <= ground) {
        let low = previous
        let high = t
        for (let k = 0; k < 24; k++) {
          const mid = (low + high) / 2
          r.at(mid, p)
          const g = terrainY(p.x, -p.z)
          if (Number.isFinite(g) && p.y <= g) high = mid
          else low = mid
        }
        r.at(high, p)
        return { point: p.clone(), distance: high }
      }
      previous = t
      t += Math.max(0.4, t * 0.004)
    }
    return null
  }

  let downAt: [number, number] | null = null
  const onPointerDown = (event: PointerEvent) => {
    downAt = [event.clientX, event.clientY]
  }
  const onPointerMove = (event: PointerEvent) => {
    hover = event
  }
  const onPointerUp = (event: PointerEvent) => {
    if (!downAt) return
    const moved = Math.hypot(event.clientX - downAt[0], event.clientY - downAt[1])
    downAt = null
    if (moved > 5 || event.button !== 0) return
    const r = rayFrom(event)
    const ground = marchTerrain(r)
    if (tool !== 'consulta') {
      if (ground) events.measure([ground.point.x, -ground.point.z])
      return
    }
    let building: number | null = null
    let buildingDistance = Infinity
    if (layers.edificaciones) {
      const hit = ray.intersectObject(buildingMesh, false)[0]
      if (hit && hit.faceIndex != null) { building = buildings.triangleBuilding[hit.faceIndex]; buildingDistance = hit.distance }
    }
    if (building !== null && (!ground || buildingDistance <= ground.distance + 1)) {
      const b = data.buildings[building]
      const ring = b.r[0]
      const cx = ring.reduce((sum, [x]) => sum + x, 0) / ring.length
      const cy = ring.reduce((sum, [, y]) => sum + y, 0) / ring.length
      events.pick({ kind: 'edificacion', point: [cx, cy], z: b.z0, source: 'urbano', building })
    } else if (ground) {
      const point: Local = [ground.point.x, -ground.point.z]
      const sample = height(...point)
      events.pick({ kind: 'terreno', point, z: sample.z, source: sample.source })
    } else events.pick(null)
  }
  const onLeave = () => { hover = null; events.cursor(null, NaN, null) }
  let hover: PointerEvent | null = null
  renderer.domElement.addEventListener('pointerdown', onPointerDown)
  renderer.domElement.addEventListener('pointermove', onPointerMove)
  renderer.domElement.addEventListener('pointerup', onPointerUp)
  renderer.domElement.addEventListener('pointerleave', onLeave)

  // Etiquetas HTML: las más cercanas e importantes, sin solaparse.
  const pool: HTMLDivElement[] = Array.from({ length: 36 }, () => {
    const element = document.createElement('div')
    element.className = 'city-label'
    labels.appendChild(element)
    return element
  })
  const named = data.names.filter((name): name is PlaceName & { z: number } => name.z !== null)
  const priority = (name: PlaceName) => name.c === 1 ? { reach: 9000, weight: 0, kind: 'agua' }
    : name.c === 10 ? { reach: 3500, weight: 2, kind: 'barrio' }
      : [3, 4, 5, 7, 9, 11].includes(name.c) ? { reach: 1800, weight: 1, kind: 'lugar' }
        : { reach: 700, weight: 3, kind: 'otro' }
  const labelPosition = new THREE.Vector3()
  const updateLabels = () => {
    const width = container.clientWidth
    const h = container.clientHeight
    const candidates: { name: PlaceName; sx: number; sy: number; distance: number; weight: number; kind: string }[] = []
    if (layers.nombres) {
      for (const name of named) {
        const rule = priority(name)
        labelPosition.set(name.x, (name.z - Z_REF) * exaggeration + 10, -name.y)
        const distance = labelPosition.distanceTo(camera.position)
        if (distance > rule.reach) continue
        labelPosition.project(camera)
        if (labelPosition.z > 1 || Math.abs(labelPosition.x) > 1.05 || Math.abs(labelPosition.y) > 1.05) continue
        candidates.push({ name, sx: (labelPosition.x + 1) / 2 * width, sy: (1 - labelPosition.y) / 2 * h, distance, weight: rule.weight, kind: rule.kind })
      }
    }
    candidates.sort((a, b) => a.weight - b.weight || a.distance - b.distance)
    const placed: [number, number, number, number][] = []
    let used = 0
    for (const candidate of candidates) {
      if (used >= pool.length) break
      const w = Math.min(220, candidate.name.n.length * 6.6 + 14)
      const box: [number, number, number, number] = [candidate.sx - w / 2, candidate.sy - 22, candidate.sx + w / 2, candidate.sy]
      if (placed.some((p) => box[0] < p[2] && box[2] > p[0] && box[1] < p[3] && box[3] > p[1])) continue
      placed.push(box)
      const element = pool[used++]
      element.textContent = candidate.name.n
      element.dataset.kind = candidate.kind
      element.style.transform = `translate(${candidate.sx}px, ${candidate.sy}px) translate(-50%, -100%)`
      element.style.display = 'block'
    }
    for (let i = used; i < pool.length; i++) pool[i].style.display = 'none'
  }

  // --- Simulación de lluvia-escorrentía ---
  let sim: RunoffSim | null = null
  let playing = false
  let playbackSpeed = 120
  let waterTexture: THREE.DataTexture | null = null
  let waterPixels: Uint8Array | null = null
  let simTickAt = 0
  let simDebt = 0
  let style: RunoffStyle = DEFAULT_STYLE
  const PARTICLES = 10000
  const particleCell = new Int32Array(PARTICLES).fill(-1)
  const particleProgress = new Float32Array(PARTICLES)
  // Vida de cada gota (s reales): al vencer renace según el peso de las celdas activas. Sin esto todas
  // terminaban acumuladas en los ríos grandes, lejos de la vista, y las laderas quedaban vacías.
  const particleLife = new Float32Array(PARTICLES)
  const particlePositions = new Float32Array(PARTICLES * 3).fill(-1e6)
  const particleColors = new Float32Array(PARTICLES * 3)
  const particleGeometry = new THREE.BufferGeometry()
    .setAttribute('position', new THREE.BufferAttribute(particlePositions, 3))
    .setAttribute('color', new THREE.BufferAttribute(particleColors, 3))
  // Gota redonda con núcleo claro y borde azul oscuro: se distingue sobre terreno claro y oscuro.
  const dropTexture = (() => {
    const size = 64
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = size
    const ctx = canvas.getContext('2d')!
    const gradient = ctx.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
    gradient.addColorStop(0, 'rgba(255,255,255,1)')
    gradient.addColorStop(0.45, 'rgba(255,255,255,0.95)')
    gradient.addColorStop(0.62, 'rgba(10,40,95,0.95)')
    gradient.addColorStop(0.8, 'rgba(10,40,95,0.45)')
    gradient.addColorStop(1, 'rgba(10,40,95,0)')
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, size, size)
    const texture = new THREE.CanvasTexture(canvas)
    texture.colorSpace = THREE.SRGBColorSpace
    return texture
  })()
  const particleMaterial = new THREE.PointsMaterial({ vertexColors: true, map: dropTexture, size: 8, sizeAttenuation: false, transparent: true, opacity: 1, alphaTest: 0.05, depthWrite: false })
  // Las gotas se dibujan como cuadrados de pantalla: en vista oblicua el relieve cercano tapaba su mitad
  // inferior (se veían como medias lunas). Un pequeño desplazamiento de profundidad hacia la cámara lo evita
  // sin que se vean a través de las montañas.
  particleMaterial.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n  gl_Position.z -= 0.0015 * gl_Position.w;')
  }
  const particles = new THREE.Points(particleGeometry, particleMaterial)
  particles.renderOrder = 10
  particles.frustumCulled = false
  particles.visible = false
  world.add(particles)
  // Trayectorias: las primeras TRAILS partículas dejan una estela de TRAIL_POINTS posiciones a lo largo de la
  // red D8, coloreada con el caudal de la celda que recorren (como las estelas del relieve 3D).
  const TRAILS = 2400
  const TRAIL_POINTS = 9
  const trailHistory = new Float32Array(TRAILS * TRAIL_POINTS * 3).fill(-1e6)
  const trailSegments = new Float32Array(TRAILS * (TRAIL_POINTS - 1) * 6).fill(-1e6)
  const trailColors = new Float32Array(TRAILS * (TRAIL_POINTS - 1) * 6)
  const trailGeometry = new LineSegmentsGeometry()
  trailGeometry.setPositions(trailSegments)
  trailGeometry.setColors(trailColors)
  const trailMaterial = trackMaterial(new LineMaterial({ vertexColors: true, linewidth: 2.2, transparent: true, opacity: 0.85, depthWrite: false }))
  const trails = new LineSegments2(trailGeometry, trailMaterial)
  trails.frustumCulled = false
  trails.visible = false
  world.add(trails)
  const trailStart = (trailGeometry.attributes.instanceStart as THREE.InterleavedBufferAttribute).data as THREE.InstancedInterleavedBuffer
  const trailColorStart = (trailGeometry.attributes.instanceColorStart as THREE.InterleavedBufferAttribute).data as THREE.InstancedInterleavedBuffer
  // Red de drenaje D8 de la malla de simulación (celdas con área aportante ≥ umbral), coloreada con el caudal
  // de tránsito de cada tramo, como la red del relieve 3D. Dos grosores: tramos menores y cauces principales.
  const drainageMaterials = [0.75, 1.9].map((factor) => {
    const material = trackMaterial(new LineMaterial({ vertexColors: true, linewidth: 2.2 * factor, transparent: true, opacity: 0.95, depthWrite: false }))
    return { material, factor }
  })
  let drainage: { line: LineSegments2; cells: Int32Array; colors: Float32Array; colorBuffer: THREE.InstancedInterleavedBuffer }[] = []
  const DRAINAGE_BASE: [number, number, number] = [0.66, 0.78, 0.86]
  const clearDrainage = () => {
    for (const part of drainage) { world.remove(part.line); part.line.geometry.dispose() }
    drainage = []
  }
  const buildDrainage = (next: RunoffSim) => {
    clearDrainage()
    const { accumulation, downstream, cn } = next.grid
    const g = next.event.grid
    if (!accumulation) return
    const domain = SIM_DOMAINS[g.dominio ?? 'cabecera']
    const cellArea = g.cell_m * g.cell_m / 1e6
    const minor = domain.networkKm2 / cellArea
    const major = domain.majorKm2 / cellArea
    const center = (index: number): Local => {
      const row = Math.floor(index / g.columns)
      return [g.origin_local[0] + (index - row * g.columns + 0.5) * g.cell_m, g.origin_local[1] - (row + 0.5) * g.cell_m]
    }
    const tiers: number[][] = [[], []]
    for (let i = 0; i < cn.length; i++) {
      if (!cn[i] || accumulation[i] < minor || downstream[i] < 0 || !cn[downstream[i]]) continue
      tiers[accumulation[i] >= major ? 1 : 0].push(i)
    }
    tiers.forEach((list, tier) => {
      if (!list.length) return
      const positions = new Float32Array(list.length * 6)
      list.forEach((i, k) => {
        const [x1, y1] = center(i)
        const [x2, y2] = center(downstream[i])
        const z1 = height(x1, y1).z
        const z2 = height(x2, y2).z
        if (!Number.isFinite(z1) || !Number.isFinite(z2)) { positions.fill(-1e6, k * 6, k * 6 + 6); return }
        positions.set([x1, z1 - Z_REF + domain.lift, -y1, x2, z2 - Z_REF + domain.lift, -y2], k * 6)
      })
      const colors = new Float32Array(list.length * 6)
      const geometry = new LineSegmentsGeometry()
      geometry.setPositions(positions)
      geometry.setColors(colors)
      const line = new LineSegments2(geometry, drainageMaterials[tier].material)
      line.frustumCulled = false
      line.renderOrder = 2
      line.visible = style.network
      world.add(line)
      const colorBuffer = (geometry.attributes.instanceColorStart as THREE.InterleavedBufferAttribute).data as THREE.InstancedInterleavedBuffer
      drainage.push({ line, cells: Int32Array.from(list), colors, colorBuffer })
    })
  }
  const paintDrainage = () => {
    if (!sim || !drainage.length) return
    const scale = style.scale ?? { minimo: 1e-4, maximo: 1 }
    for (const part of drainage) {
      part.line.visible = style.network
      if (!style.network) continue
      for (let k = 0; k < part.cells.length; k++) {
        const level = scalePosition(sim.discharge[part.cells[k]], scale)
        const color = level < 0 ? DRAINAGE_BASE : rampColor(level, rgb)
        for (let c = 0; c < 3; c++) part.colors[k * 6 + c] = part.colors[k * 6 + 3 + c] = color[c]
      }
      part.colorBuffer.array.set(part.colors)
      part.colorBuffer.needsUpdate = true
    }
  }
  const rgb: [number, number, number] = [0, 0, 0]
  // Color de las partículas: celeste intenso en caudales bajos a azul profundo en los altos (nunca blanco,
  // para que no se confunda con el terreno claro). El borde oscuro de la textura da contraste.
  const particleColor = (q: number) => {
    const level = style.scale ? Math.max(0, Math.min(1, scalePosition(q, style.scale))) : 0.5
    rgb[0] = 0.25 + (0.04 - 0.25) * level
    rgb[1] = 0.85 + (0.36 - 0.85) * level
    rgb[2] = 1.0 + (0.92 - 1.0) * level
    return rgb
  }
  const RAIN = 2600
  const rainPositions = new Float32Array(RAIN * 6)
  const rainGeometry = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(rainPositions, 3))
  const rain = new THREE.LineSegments(rainGeometry, new THREE.LineBasicMaterial({ color: '#9fb6cc', transparent: true, opacity: 0.55, depthWrite: false }))
  rain.frustumCulled = false
  rain.visible = false
  scene.add(rain)
  let rainBox = 400
  const rainSeed = new Float32Array(RAIN * 3).map(() => Math.random())

  const cellCenter = (index: number): Local => {
    const g = sim!.event.grid
    const row = Math.floor(index / g.columns)
    const column = index - row * g.columns
    return [g.origin_local[0] + (column + 0.5) * g.cell_m, g.origin_local[1] - (row + 0.5) * g.cell_m]
  }
  const paintWater = () => {
    if (!sim || !waterPixels || !waterTexture) return
    refreshActiveCells()
    const raining = sim.time < sim.event.duration_min * 60
    const { cn } = sim.grid
    const q = sim.discharge
    const scale = style.scale ?? { minimo: 1e-4, maximo: 1 }
    for (let i = 0; i < cn.length; i++) {
      const o = i * 4
      if (!cn[i] || !style.cells) { waterPixels[o + 3] = 0; continue }
      // Rampa continua de seis colores en escala logarítmica entre el mínimo y el máximo del evento.
      const level = scalePosition(q[i], scale)
      if (level < 0) { waterPixels[o + 3] = raining ? 0.08 * 255 : 0; continue }
      rampColor(level, rgb)
      waterPixels[o] = rgb[0] * 255
      waterPixels[o + 1] = rgb[1] * 255
      waterPixels[o + 2] = rgb[2] * 255
      waterPixels[o + 3] = Math.min(1, (0.55 + 0.45 * level) * style.opacity) * 255
    }
    waterTexture.needsUpdate = true
    paintDrainage()
  }
  // Celdas activas (caudal ≥ mínimo de la escala) con peso acumulado según su caudal (escala log): las partículas
  // nacen en toda la red activa, también cuando quedan pocas celdas con agua (fase de vaciado).
  let activeCells = new Int32Array(0)
  let activeWeights = new Float32Array(0)
  let activeCount = 0
  const refreshActiveCells = () => {
    if (!sim) { activeCount = 0; return }
    const { cn } = sim.grid
    const q = sim.discharge
    if (activeCells.length !== cn.length) { activeCells = new Int32Array(cn.length); activeWeights = new Float32Array(cn.length) }
    const scale = style.scale ?? { minimo: 1e-4, maximo: 1 }
    let total = 0
    activeCount = 0
    for (let i = 0; i < cn.length; i++) {
      if (!cn[i] || !(q[i] >= scale.minimo)) continue
      // Peso creciente con el caudal: las laderas con flujo laminar reciben algunas gotas y los cauces muchas más.
      const level = Math.max(0, scalePosition(q[i], scale))
      total += 0.08 + 4 * level ** 1.5
      activeCells[activeCount] = i
      activeWeights[activeCount++] = total
    }
  }
  const spawnParticle = (p: number) => {
    if (!sim || !activeCount) { particleCell[p] = -1; particlePositions[p * 3 + 1] = -1e6; return }
    const target = Math.random() * activeWeights[activeCount - 1]
    let lo = 0, hi = activeCount - 1
    while (lo < hi) { const mid = (lo + hi) >> 1; if (activeWeights[mid] < target) lo = mid + 1; else hi = mid }
    particleCell[p] = activeCells[lo]
    particleProgress[p] = Math.random()
    particleLife[p] = 2 + Math.random() * 6
    if (p < TRAILS) trailHistory.fill(NaN, p * TRAIL_POINTS * 3, (p + 1) * TRAIL_POINTS * 3)
  }
  const moveParticles = (dtReal: number) => {
    if (!sim) return
    const { downstream, velocity, cn } = sim.grid
    const visual = Math.min(playbackSpeed, 15)
    const cell = sim.event.grid.cell_m
    for (let p = 0; p < PARTICLES; p++) {
      let i = particleCell[p]
      particleLife[p] -= dtReal
      if (i < 0 || particleLife[p] <= 0 || !(sim.discharge[i] >= (style.scale?.minimo ?? 1e-4))) { spawnParticle(p); i = particleCell[p]; if (i < 0) continue }
      const j = downstream[i]
      if (j < 0 || !cn[j]) { spawnParticle(p); continue }
      particleProgress[p] += (velocity[i] * visual * dtReal) / cell
      while (particleProgress[p] >= 1) {
        particleProgress[p] -= 1
        const next = downstream[particleCell[p]]
        if (next < 0 || !cn[next]) { spawnParticle(p); break }
        particleCell[p] = next
      }
      const a = particleCell[p]
      if (a < 0) continue
      const b = downstream[a] >= 0 ? downstream[a] : a
      const [x1, y1] = cellCenter(a)
      const [x2, y2] = cellCenter(b)
      const k = particleProgress[p]
      const x = x1 + (x2 - x1) * k
      const y = y1 + (y2 - y1) * k
      const z = height(x, y).z
      // Elevadas sobre el terreno en proporción a la celda: con celdas de 30 m la malla interpolada las ocultaba.
      const py = Number.isFinite(z) ? z - Z_REF + Math.max(1.5, cell * 0.5) : -1e6
      particlePositions[p * 3] = x
      particlePositions[p * 3 + 1] = py
      particlePositions[p * 3 + 2] = -y
      const color = particleColor(sim.discharge[a])
      particleColors[p * 3] = color[0]
      particleColors[p * 3 + 1] = color[1]
      particleColors[p * 3 + 2] = color[2]
      if (p < TRAILS && dtReal > 0) {
        const h = p * TRAIL_POINTS * 3
        const lastX = trailHistory[h + (TRAIL_POINTS - 1) * 3]
        const lastZ = trailHistory[h + (TRAIL_POINTS - 1) * 3 + 2]
        if (!Number.isFinite(lastX) || Math.hypot(lastX - x, lastZ + y) > 2.5) {
          trailHistory.copyWithin(h, h + 3, h + TRAIL_POINTS * 3)
          trailHistory[h + (TRAIL_POINTS - 1) * 3] = x
          trailHistory[h + (TRAIL_POINTS - 1) * 3 + 1] = py + 0.3
          trailHistory[h + (TRAIL_POINTS - 1) * 3 + 2] = -y
        }
        for (let k = 0; k < TRAIL_POINTS - 1; k++) {
          const s = (p * (TRAIL_POINTS - 1) + k) * 6
          const a0 = h + k * 3
          const valid = Number.isFinite(trailHistory[a0]) && Number.isFinite(trailHistory[a0 + 3])
          for (let c = 0; c < 6; c++) trailSegments[s + c] = valid ? trailHistory[a0 + c] : -1e6
          // La cola se aclara hacia el color del terreno para dar sentido de movimiento.
          const fade = 0.35 + 0.65 * (k / (TRAIL_POINTS - 2))
          for (let c = 0; c < 3; c++) { trailColors[s + c] = trailColors[s + 3 + c] = rgb[c] * fade + 0.92 * (1 - fade) }
        }
      }
    }
    particleGeometry.attributes.position.needsUpdate = true
    particleGeometry.attributes.color.needsUpdate = true
    if (trails.visible) {
      trailStart.array.set(trailSegments)
      trailStart.needsUpdate = true
      trailColorStart.array.set(trailColors)
      trailColorStart.needsUpdate = true
    }
  }
  const moveRain = (dtReal: number, focus: THREE.Vector3, distance: number) => {
    rainBox = THREE.MathUtils.clamp(distance * 0.9, 120, 3500)
    const fall = rainBox * 0.9 * dtReal
    const streak = rainBox * 0.025
    // Densidad de gotas proporcional a la intensidad del evento (efecto gráfico: 100 mm/h = todas las gotas).
    const intensity = sim ? sim.event.precipitation_mm / (sim.event.duration_min / 60) : 30
    const visible = Math.round(RAIN * THREE.MathUtils.clamp(intensity / 100, 0.12, 1))
    for (let r = 0; r < RAIN; r++) {
      if (r >= visible) { rainPositions.fill(-1e6, r * 6, r * 6 + 6); continue }
      rainSeed[r * 3 + 2] = (rainSeed[r * 3 + 2] + fall / rainBox) % 1
      const x = focus.x + (rainSeed[r * 3] - 0.5) * rainBox * 2
      const zz = focus.z + (rainSeed[r * 3 + 1] - 0.5) * rainBox * 2
      const y = focus.y + rainBox * 0.8 * (1 - rainSeed[r * 3 + 2])
      rainPositions.set([x, y, zz, x + streak * 0.08, y - streak, zz], r * 6)
    }
    rainGeometry.attributes.position.needsUpdate = true
  }

  const forward = new THREE.Vector3()
  let last = performance.now()
  let frame = 0
  let labelTick = 0
  let viewTick = 0
  const animate = () => {
    frame = requestAnimationFrame(animate)
    const now = performance.now()
    const dt = Math.min(0.1, (now - last) / 1000)
    last = now
    if (flight) {
      const k = Math.min(1, (now - flight.start) / 1100)
      const e = k < 0.5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2
      camera.position.lerpVectors(flight.from, flight.to, e)
      controls.target.lerpVectors(flight.fromTarget, flight.toTarget, e)
      if (k >= 1) flight = null
      dirty = true
    }
    if (controls.update()) dirty = true
    const ground = terrainY(camera.position.x, -camera.position.z)
    if (Number.isFinite(ground) && camera.position.y < ground + 4) { camera.position.y = ground + 4; dirty = true }
    if (sim && playing) {
      // Tiempo simulado acumulado: la velocidad elegida se respeta aunque Δt supere el tiempo de un cuadro.
      // El tope de pasos por cuadro depende del número de celdas para no bloquear el navegador.
      simDebt += playbackSpeed * dt
      const budget = Math.max(2, Math.min(80, Math.floor(2.5e6 / sim.grid.cn.length)))
      const steps = Math.min(budget, Math.floor(simDebt / sim.dt))
      simDebt = steps === budget ? 0 : simDebt - steps * sim.dt
      if (steps > 0) sim.step(steps)
      paintWater()
      dirty = true
      if (now - simTickAt > 150) { simTickAt = now; events.simTick(sim) }
    }
    if (sim) {
      moveParticles(playing ? dt : 0)
      const raining = playing && sim.time < sim.event.duration_min * 60 && style.rain
      rain.visible = raining
      if (raining) moveRain(dt, controls.target, camera.position.distanceTo(controls.target))
      if (playing) dirty = true
    }
    if (!dirty) return
    dirty = false
    const distance = camera.position.distanceTo(controls.target)
    const focus = controls.target
    const box = THREE.MathUtils.clamp(distance * 1.3, 250, 4500)
    const shadowCamera = sun.shadow.camera
    shadowCamera.left = shadowCamera.bottom = -box
    shadowCamera.right = shadowCamera.top = box
    shadowCamera.near = 10
    shadowCamera.far = 12000
    shadowCamera.updateProjectionMatrix()
    sun.target.position.copy(focus)
    sun.position.copy(focus).addScaledVector(SUN, 5000)
    renderer.render(scene, camera)
    if (++labelTick % 2 === 0 || !flight) updateLabels()
    if (++viewTick % 3 === 0 || !flight) {
      camera.getWorldDirection(forward)
      const azimuth = THREE.MathUtils.radToDeg(Math.atan2(forward.x, -forward.z))
      const metersPerPixel = (2 * distance * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))) / Math.max(1, container.clientHeight)
      events.view(azimuth, metersPerPixel)
    }
  }
  let hoverFrame = 0
  const hoverLoop = () => {
    hoverFrame = requestAnimationFrame(hoverLoop)
    if (!hover) return
    const event = hover
    hover = null
    const hit = marchTerrain(rayFrom(event))
    if (hit) {
      const point: Local = [hit.point.x, -hit.point.z]
      const sample = height(...point)
      events.cursor(point, sample.z, sample.source)
    } else events.cursor(null, NaN, null)
  }

  const applyExaggeration = () => {
    world.scale.y = exaggeration
    buildings.update(buildingHeight, exaggeration)
    if (selected) selected.mesh3.update(() => buildingHeight(selected!.index), exaggeration)
    placeTrees()
    invalidate()
  }
  applyExaggeration()
  placeCamera(VIEWS.general, false)
  resize()
  animate()
  hoverLoop()

  const disposeGroup = (group: THREE.Object3D | null) => {
    group?.traverse((object) => {
      const mesh = object as THREE.Mesh
      mesh.geometry?.dispose()
      const material = mesh.material as THREE.Material | undefined
      if (material) {
        const index = fatMaterials.indexOf(material as LineMaterial)
        if (index >= 0) fatMaterials.splice(index, 1)
        material.dispose()
      }
    })
    group?.removeFromParent()
  }

  return {
    setMode(mode) {
      uniforms.uMode.value = mode === 'realista' ? 0 : mode === 'topografico' ? 1 : 2
      invalidate()
    },
    setLayers(next) {
      Object.assign(layers, next)
      buildingMesh.visible = next.edificaciones
      if (selected) selected.mesh.visible = next.edificaciones
      trees.visible = next.arboles
      regionalMesh.visible = next.regional
      if (network) network.visible = next.red
      if (streams) streams.visible = next.cauces
      Object.values(basins).forEach((group) => { if (group) group.visible = next.cuenca })
      invalidate()
    },
    setExaggeration(value) { exaggeration = value; applyExaggeration() },
    setShadows(on) {
      sun.castShadow = on
      invalidate()
    },
    setBuildingHeights(fn) {
      buildingHeight = fn
      buildings.update(fn, exaggeration)
      if (selected) selected.mesh3.update(() => fn(selected!.index), exaggeration)
      invalidate()
    },
    setSelection(index, point) {
      if (selected) { selected.mesh.removeFromParent(); selected.mesh.geometry.dispose(); selected = null }
      marker.visible = false
      if (index !== null) {
        const mesh3 = buildingGeometry([data.buildings[index]])
        mesh3.update(() => buildingHeight(index), exaggeration)
        const mesh = new THREE.Mesh(mesh3.geometry, selectionMaterial)
        mesh.renderOrder = 2
        world.add(mesh)
        selected = { mesh, mesh3, index }
      } else if (point) {
        const y = terrainY(...point)
        marker.position.set(point[0], y + 2, -point[1])
        marker.scale.setScalar(Math.max(1.5, camera.position.distanceTo(marker.position) * 0.006))
        marker.visible = Number.isFinite(y)
      }
      invalidate()
    },
    setStreams(lines) {
      setTimeout(dimStreams)
      disposeGroup(streams)
      streams = null
      if (!lines) return invalidate()
      // Cauces IGAC drapeados sobre el terreno: cada tramo se subdivide cada ~12 m para seguir el relieve.
      const tiers: number[][] = [[], []]
      const lift = (source: string | null) => source === 'urbano' ? 1.2 : 3
      for (const { points, major } of lines) {
        const out = tiers[major ? 1 : 0]
        for (let k = 0; k < points.length - 1; k++) {
          const [x1, y1] = points[k]
          const [x2, y2] = points[k + 1]
          const n = Math.max(1, Math.ceil(Math.hypot(x2 - x1, y2 - y1) / 12))
          let prev: [number, number, number] | null = null
          for (let j = 0; j <= n; j++) {
            const x = x1 + ((x2 - x1) * j) / n
            const y = y1 + ((y2 - y1) * j) / n
            const sample = height(x, y)
            const point: [number, number, number] | null = Number.isFinite(sample.z) ? [x, sample.z - Z_REF + lift(sample.source), -y] : null
            if (prev && point) out.push(...prev, ...point)
            prev = point
          }
        }
      }
      streams = new THREE.Group()
      tiers.forEach((positions, tier) => {
        if (!positions.length) return
        const geometry = new LineSegmentsGeometry()
        geometry.setPositions(positions)
        const material = trackMaterial(new LineMaterial({ color: new THREE.Color(tier ? '#0f5fd0' : '#2f86e6').getHex(), linewidth: tier ? 3.4 : 1.8 }))
        const line = new LineSegments2(geometry, material)
        line.renderOrder = 3
        streams!.add(line)
      })
      streams.visible = layers.cauces
      world.add(streams)
      invalidate()
    },
    setNetwork(segments, areas) {
      disposeGroup(network)
      network = null
      if (!segments) return invalidate()
      const { x: ox, y: oy } = data.manifest.origin
      const positions: number[] = []
      const colors: number[] = []
      const color = new THREE.Color()
      for (let i = 0; i < segments.length / 4; i++) {
        const x1 = segments[i * 4] - ox
        const y1 = segments[i * 4 + 1] - oy
        const x2 = segments[i * 4 + 2] - ox
        const y2 = segments[i * 4 + 3] - oy
        const z1 = height(x1, y1).z
        const z2 = height(x2, y2).z
        if (!Number.isFinite(z1) || !Number.isFinite(z2)) continue
        positions.push(x1, z1 - Z_REF + 0.8, -y1, x2, z2 - Z_REF + 0.8, -y2)
        const area = areas[i] ?? 0
        const style = [...NETWORK_CLASSES].reverse().find((item) => area >= item.min) ?? NETWORK_CLASSES[0]
        color.set(style.color)
        colors.push(color.r, color.g, color.b, color.r, color.g, color.b)
      }
      const geometry = new LineSegmentsGeometry()
      geometry.setPositions(positions)
      geometry.setColors(colors)
      const material = trackMaterial(new LineMaterial({ vertexColors: true, linewidth: 2.2 }))
      network = new LineSegments2(geometry, material)
      network.visible = layers.red
      world.add(network)
      invalidate()
    },
    setBasin(rings, outlet, variant = 'local') {
      disposeGroup(basins[variant])
      basins[variant] = null
      if (!rings) return invalidate()
      const basin = new THREE.Group()
      basins[variant] = basin
      for (const ring of rings) {
        const geometry = new LineGeometry()
        geometry.setPositions(draped(ring, true, variant === 'global' ? 10 : 4, variant === 'global' ? 2.5 : 1.5))
        const material = variant === 'global'
          ? new LineMaterial({ color: 0x8e44ad, linewidth: 3, dashed: true, dashSize: 30, gapSize: 18 })
          : lineMaterial('#ff7a1a', 3.5)
        const line = new Line2(geometry, trackMaterial(material))
        if (variant === 'global') line.computeLineDistances()
        basin.add(line)
      }
      if (outlet) {
        const dot = new THREE.Mesh(new THREE.SphereGeometry(4, 16, 12), new THREE.MeshBasicMaterial({ color: '#ff7a1a' }))
        const z = height(...outlet).z
        dot.position.set(outlet[0], z - Z_REF + 3, -outlet[1])
        basin.add(dot)
      }
      basin.visible = layers.cuenca
      world.add(basin)
      invalidate()
    },
    setMeasure(points, closed) {
      disposeGroup(measure)
      measure = null
      if (!points.length) return invalidate()
      measure = new THREE.Group()
      if (points.length > 1) {
        const geometry = new LineGeometry()
        geometry.setPositions(draped(points, closed && points.length > 2, 2, 1.2))
        measure.add(new Line2(geometry, trackMaterial(lineMaterial('#ffd23f', 3))))
      }
      const dots = new THREE.BufferGeometry().setAttribute('position', new THREE.Float32BufferAttribute(points.flatMap(([x, y]) => [x, height(x, y).z - Z_REF + 1.5, -y]), 3))
      measure.add(new THREE.Points(dots, new THREE.PointsMaterial({ color: '#ffd23f', size: 9, sizeAttenuation: false, depthTest: false })))
      world.add(measure)
      invalidate()
    },
    setView2D(on) {
      if (on === mode2d) return
      mode2d = on
      controls.enableRotate = !on
      controls.maxPolarAngle = on ? 0.0001 : THREE.MathUtils.degToRad(86)
      controls.minPolarAngle = 0
      if (on) {
        const distance = camera.position.distanceTo(controls.target)
        flight = { from: camera.position.clone(), to: controls.target.clone().add(new THREE.Vector3(0, distance, 0.01)), fromTarget: controls.target.clone(), toTarget: controls.target.clone(), start: performance.now() }
      }
      invalidate()
    },
    flyTo(view) { placeCamera(VIEWS[view], true) },
    northUp() {
      const offset = camera.position.clone().sub(controls.target)
      const horizontal = Math.hypot(offset.x, offset.z)
      flight = { from: camera.position.clone(), to: controls.target.clone().add(new THREE.Vector3(0, offset.y, horizontal || 0.01)), fromTarget: controls.target.clone(), toTarget: controls.target.clone(), start: performance.now() }
      invalidate()
    },
    setSimulation(next) {
      const rebuild = next?.grid !== sim?.grid || next?.event !== sim?.event
      sim = next
      simDebt = 0
      dimStreams()
      if (!next) clearDrainage()
      else if (rebuild || !drainage.length) buildDrainage(next)
      particleCell.fill(-1)
      particlePositions.fill(-1e6)
      particleGeometry.attributes.position.needsUpdate = true
      trailHistory.fill(NaN)
      trailSegments.fill(-1e6)
      trailStart.array.set(trailSegments)
      trailStart.needsUpdate = true
      if (!next) {
        uniforms.uWaterOn.value = 0
        particles.visible = false
        trails.visible = false
        rain.visible = false
        return invalidate()
      }
      const g = next.event.grid
      if (!waterTexture || waterTexture.image.width !== g.columns || waterTexture.image.height !== g.rows) {
        waterTexture?.dispose()
        waterPixels = new Uint8Array(g.columns * g.rows * 4)
        waterTexture = new THREE.DataTexture(waterPixels, g.columns, g.rows, THREE.RGBAFormat)
        waterTexture.magFilter = THREE.LinearFilter
        waterTexture.minFilter = THREE.LinearFilter
        waterTexture.flipY = false
        waterTexture.colorSpace = THREE.SRGBColorSpace
      }
      uniforms.uWater.value = waterTexture
      uniforms.uWaterRect.value.set(g.origin_local[0], g.origin_local[1], g.columns * g.cell_m, g.rows * g.cell_m)
      uniforms.uWaterOn.value = 1
      particles.visible = style.particles
      trails.visible = style.trails
      paintWater()
      invalidate()
    },
    setRunoffStyle(next) {
      style = next
      particleMaterial.opacity = Math.min(1, 0.25 + next.opacity)
      particleMaterial.size = Math.max(6, next.width * 3.6)
      trailMaterial.opacity = next.opacity
      trailMaterial.linewidth = next.width
      for (const { material, factor } of drainageMaterials) material.linewidth = Math.max(1, next.width * factor)
      particles.visible = !!sim && next.particles
      trails.visible = !!sim && next.trails
      if (!next.rain) rain.visible = false
      paintWater()
      if (sim) moveParticles(0)
      invalidate()
    },
    capture() {
      renderer.render(scene, camera)
      return renderer.domElement.toDataURL('image/png')
    },
    setPlayback(nextPlaying, speed) {
      playing = nextPlaying
      playbackSpeed = speed
      if (!playing) rain.visible = false
      invalidate()
    },
    refreshWater() { paintWater(); if (sim) events.simTick(sim); invalidate() },
    setTool(next) {
      tool = next
      renderer.domElement.style.cursor = next === 'consulta' ? 'default' : 'crosshair'
    },
    dispose() {
      cancelAnimationFrame(frame)
      cancelAnimationFrame(hoverFrame)
      observer.disconnect()
      controls.dispose()
      disposeGroup(network); disposeGroup(basins.local); disposeGroup(basins.global); disposeGroup(measure)
      waterTexture?.dispose()
      scene.traverse((object) => {
        const mesh = object as THREE.Mesh
        mesh.geometry?.dispose()
        const material = mesh.material as THREE.Material | THREE.Material[] | undefined
        ;(Array.isArray(material) ? material : material ? [material] : []).forEach((m) => m.dispose())
      })
      data.urbanTexture.dispose(); data.regionalTexture.dispose()
      renderer.dispose()
      renderer.domElement.remove()
      pool.forEach((element) => element.remove())
    },
  }
}

function toLocalRings(basin: Basin, transform: CityData['manifest']['geo_to_local']): Local[][] {
  const rings: Local[][] = []
  const visit = (geometry: { type: string; coordinates?: unknown; geometries?: unknown[]; features?: unknown[]; geometry?: unknown }) => {
    if (!geometry) return
    if (geometry.type === 'FeatureCollection') (geometry.features as typeof geometry[]).forEach((feature) => visit(feature))
    else if (geometry.type === 'Feature') visit(geometry.geometry as typeof geometry)
    else if (geometry.type === 'Polygon') (geometry.coordinates as [number, number][][]).forEach((ring) => rings.push(ring.map(([lon, lat]) => applyAffine(transform, lon, lat))))
    else if (geometry.type === 'MultiPolygon') (geometry.coordinates as [number, number][][][]).forEach((polygon) => polygon.forEach((ring) => rings.push(ring.map(([lon, lat]) => applyAffine(transform, lon, lat)))))
  }
  visit(basin as unknown as Parameters<typeof visit>[0])
  return rings
}

/** Evento de lluvia compartido con el resto de la plataforma (mismos P, D y humedad que el panel). */
export interface SharedEvent {
  precipitation_mm: number
  duration_minutes: number
  moisture: 'dry' | 'normal' | 'wet'
  intensity_mm_h?: number
  concentration_minutes?: number
  runoff_coefficient?: number
  curve_number?: number
}

/** Estado de la simulación 3D que se envía a la exportación integral. */
export interface SimulationExport {
  precipitation_mm: number
  duration_min: number
  moisture: string
  scale_mode: 'auto' | 'fija'
  domain: SimDomain
  viewer_state: Record<string, string>
  capture?: string
}

interface Props {
  version: VersionInfo | null
  basin?: Basin | null
  event: SharedEvent
  onEventChange: (change: Partial<SharedEvent>) => void
  onSimulation: (state: SimulationExport | null) => void
  onCatchment: (catchment: Catchment) => void
  onUseCatchment: () => void
}

type SimPhase = 'sin iniciar' | 'lloviendo' | 'vaciado de la red' | 'en pausa' | 'terminado'

export default function CityView({ version, basin, event, onEventChange, onSimulation, onCatchment, onUseCatchment }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const labelHost = useRef<HTMLDivElement>(null)
  const engine = useRef<Engine | null>(null)
  const [data, setData] = useState<CityData | null>(null)
  const [loading, setLoading] = useState('Preparando')
  const [error, setError] = useState('')
  const [mode, setMode] = useState<Mode>('realista')
  const [tool, setTool] = useState<Tool>('consulta')
  const [view2d, setView2d] = useState(false)
  const [layers, setLayers] = useState<Record<LayerKey, boolean>>({ edificaciones: true, arboles: true, nombres: true, cauces: true, red: false, cuenca: true, regional: true })
  const [layersOpen, setLayersOpen] = useState(false)
  const [exaggeration, setExaggeration] = useState(1)
  const [shadows, setShadows] = useState(true)
  const [defaultHeight, setDefaultHeight] = useState(6)
  const [overrides, setOverrides] = useState<Record<number, number>>(() => {
    try { return JSON.parse(localStorage.getItem('hydropamplona-alturas') ?? '{}') } catch { return {} }
  })
  const [selection, setSelection] = useState<Selection | null>(null)
  const [cursor, setCursor] = useState<{ point: Local; z: number; source: string | null } | null>(null)
  const [heading, setHeading] = useState(0)
  const [scale, setScale] = useState(1)
  const [points, setPoints] = useState<Local[]>([])
  const [network, setNetwork] = useState<TerrainResult['scene'] | null>(null)
  const [networkState, setNetworkState] = useState('')
  const [catchment, setCatchment] = useState<Catchment | null>(null)
  const [catchmentState, setCatchmentState] = useState('')
  const [legendOpen, setLegendOpen] = useState(() => window.innerHeight >= 860)
  const [view, setView] = useState<keyof typeof VIEWS>('general')
  const [snapRadius, setSnapRadius] = useState(25)
  const [simOpen, setSimOpen] = useState(false)
  // P, D y humedad vienen del escenario principal: cambiarlos aquí cambia el escenario de toda la plataforma.
  const rainMm = event.precipitation_mm
  const duration = event.duration_minutes
  const moisture = event.moisture
  const setRainMm = (value: number) => onEventChange({ precipitation_mm: value, intensity_mm_h: Number((value / (duration / 60)).toFixed(2)) })
  const setDuration = (value: number) => onEventChange({ duration_minutes: value, intensity_mm_h: Number((rainMm / (value / 60)).toFixed(2)) })
  const intensity = rainMm / (duration / 60)
  // Cambiar la intensidad conserva la duración: P = i · D (hietograma uniforme).
  const setIntensity = (value: number) => onEventChange({ precipitation_mm: Number((value * duration / 60).toFixed(2)), intensity_mm_h: value })
  const setMoisture = (value: SharedEvent['moisture']) => onEventChange({ moisture: value })
  const [scaleMode, setScaleMode] = useState<'auto' | 'fija'>('auto')
  const [runoffScale, setRunoffScale] = useState<RunoffScale | null>(null)
  const [style, setStyle] = useState<RunoffStyle>(DEFAULT_STYLE)
  const [speed, setSpeed] = useState(120)
  const [playing, setPlaying] = useState(false)
  const [simBusy, setSimBusy] = useState('')
  const [simEvent, setSimEvent] = useState<RainEvent | null>(null)
  const [simStatus, setSimStatus] = useState<{ time: number; rain: number; outlet: number; peak: number; generated: number; exported: number; transit: number; hydrograph: [number, number][] } | null>(null)
  const simGrid = useRef<Partial<Record<SimDomain, SimGrid>>>({})
  const [domain, setDomain] = useState<SimDomain>('zona')
  const simRef = useRef<RunoffSim | null>(null)
  const [globalBasin, setGlobalBasin] = useState<{ state: string; area_km2?: number; basin?: Basin; note?: string; license?: string } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    loadCity(controller.signal, setLoading).then(setData).catch((reason) => {
      if (!controller.signal.aborted) setError((reason as Error).message)
    })
    return () => controller.abort()
  }, [])

  const height = useMemo(() => data ? makeHeight(data) : null, [data])

  useEffect(() => {
    if (!data || !host.current || !labelHost.current) return
    let instance: Engine
    try {
      instance = createEngine(host.current, labelHost.current, data, {
        cursor: (point, z, source) => setCursor(point ? { point, z, source } : null),
        pick: setSelection,
        measure: (point) => setPoints((current) => [...current, point]),
        view: (azimuth, metersPerPixel) => { setHeading(azimuth); setScale(metersPerPixel) },
        simTick: (sim) => {
          setSimStatus({
            time: sim.time, rain: sim.rainDepth, outlet: sim.discharge[sim.event.outlet_index],
            peak: sim.hydrograph.reduce((max, [, q]) => Math.max(max, q), 0),
            generated: sim.generated, exported: sim.exported, transit: sim.inTransit, hydrograph: sim.hydrograph,
          })
          if (sim.time >= sim.suggestedEnd) setPlaying(false)
        },
      })
    } catch (reason) {
      setError(`No se pudo iniciar WebGL: ${(reason as Error).message}`)
      return
    }
    engine.current = instance
    return () => { instance.dispose(); engine.current = null }
  }, [data])

  useEffect(() => { engine.current?.setMode(mode) }, [mode, data])
  useEffect(() => { engine.current?.setLayers(layers) }, [layers, data])
  useEffect(() => { engine.current?.setExaggeration(exaggeration) }, [exaggeration, data])
  useEffect(() => { engine.current?.setShadows(shadows) }, [shadows, data])
  useEffect(() => { engine.current?.setView2D(view2d) }, [view2d, data])
  useEffect(() => { engine.current?.setTool(tool); setPoints([]) }, [tool, data])
  useEffect(() => {
    localStorage.setItem('hydropamplona-alturas', JSON.stringify(overrides))
    engine.current?.setBuildingHeights((index) => overrides[index] ?? defaultHeight)
  }, [overrides, defaultHeight, data])
  useEffect(() => {
    engine.current?.setSelection(selection?.kind === 'edificacion' ? selection.building! : null, selection?.kind === 'terreno' ? selection.point : null)
  }, [selection, data])
  useEffect(() => { engine.current?.setMeasure(points, tool === 'area') }, [points, tool, data])
  useEffect(() => { engine.current?.setPlayback(playing, speed) }, [playing, speed, data])
  useEffect(() => { engine.current?.setRunoffStyle({ ...style, scale: runoffScale }) }, [style, runoffScale, data])

  // Cauces IGAC: hidrografía municipal 1:25 000 y drenaje de la cabecera 1:1000, en coordenadas locales.
  useEffect(() => {
    if (!data || !engine.current) return
    const controller = new AbortController()
    const transform = data.manifest.geo_to_local
    type Feature = { geometry: { type: string; coordinates: unknown }; properties: Record<string, unknown> }
    const toLines = (features: Feature[], majorOf: (feature: Feature) => boolean) => features.flatMap((feature) => {
      const parts = feature.geometry.type === 'LineString' ? [feature.geometry.coordinates as [number, number][]]
        : feature.geometry.type === 'MultiLineString' ? feature.geometry.coordinates as [number, number][][] : []
      return parts.map((part) => ({ points: part.map(([lon, lat]) => applyAffine(transform, lon, lat)), major: majorOf(feature) }))
    })
    Promise.all(['/data/pamplona-hidrografia.geojson', '/data/pamplona-drenaje-cabecera.geojson'].map((url) =>
      fetch(url, { signal: controller.signal }).then((response) => response.ok ? response.json() : { features: [] })))
      .then(([municipal, urban]) => engine.current?.setStreams([
        ...toLines(municipal.features, (feature) => /^(Río|Rio)\b/i.test(String(feature.properties.nombre ?? ''))),
        ...toLines(urban.features, () => false),
      ]))
      .catch(() => { if (!controller.signal.aborted) engine.current?.setStreams(null) })
    return () => controller.abort()
  }, [data])

  // Red D8 del DTM de la cabecera (API existente), al activar la capa o el modo hidrológico.
  useEffect(() => {
    if (!(layers.red || mode === 'hidrologico') || network || networkState) return
    setNetworkState('Calculando la red D8 del DTM de 4 m…')
    fetch('/api/terrain?fuente=cabecera').then(async (response) => {
      if (!response.ok) throw new Error(`El servidor respondió ${response.status}.`)
      const result = await response.json() as TerrainResult
      setNetwork(result.scene ?? null)
      setNetworkState('')
    }).catch((reason) => setNetworkState(`No se pudo calcular la red: ${(reason as Error).message}`))
  }, [layers.red, mode, network, networkState])
  useEffect(() => {
    if (mode === 'hidrologico' && !layers.red && !simRef.current) setLayers((current) => ({ ...current, red: true }))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])
  useEffect(() => {
    engine.current?.setNetwork(network?.network?.segments_m ?? null, network?.network?.area_km2 ?? [])
  }, [network, data])

  useEffect(() => {
    if (!data || !engine.current) return
    engine.current.setBasin(globalBasin?.basin ? toLocalRings(globalBasin.basin, data.manifest.geo_to_local) : null, null, 'global')
  }, [globalBasin, data])
  const shownBasin = catchment?.basin ?? basin ?? null
  useEffect(() => {
    if (!data || !engine.current) return
    if (!shownBasin) return engine.current.setBasin(null, null)
    const outlet = catchment ? applyAffine(data.manifest.geo_to_local, catchment.outlet.longitude, catchment.outlet.latitude) : null
    engine.current.setBasin(toLocalRings(shownBasin, data.manifest.geo_to_local), outlet)
  }, [shownBasin, catchment, data])

  /** D8 con ajuste de la salida a la celda de mayor acumulación; si la cuenca sale del DTM urbano,
   * se repite sobre el DEM municipal de 30 m para no truncarla. */
  async function delineate(point: Local) {
    if (!data) return
    const [longitude, latitude] = applyAffine(data.manifest.local_to_geo, ...point)
    const run = async (fuente: 'cabecera' | 'municipio', ajuste: number) => {
      const parameters = new URLSearchParams({ longitude: String(longitude), latitude: String(latitude), fuente, ajuste_m: String(ajuste) })
      const response = await fetch(`/api/terrain/catchment?${parameters}`, { method: 'POST', body: new FormData() })
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Código ${response.status}`)
      return body as Catchment
    }
    setCatchmentState(`Delimitando con D8 sobre el DTM de 4 m (ajuste al cauce en ${snapRadius} m)…`)
    setGlobalBasin(null)
    try {
      let result = await run('cabecera', snapRadius)
      if (result.touches_dem_edge) {
        setCatchmentState('La cuenca supera el DTM urbano: se repite sobre el DEM municipal de 30 m…')
        result = await run('municipio', Math.max(snapRadius, 60))
      }
      setCatchment(result)
      onCatchment(result)
      setLayers((current) => ({ ...current, cuenca: true }))
      setCatchmentState('')
    } catch (reason) { setCatchmentState(`No se pudo delimitar: ${(reason as Error).message}`) }
  }

  async function startSimulation() {
    setSimBusy(domain === 'zona' ? 'Preparando la malla D8 de la zona completa (600 × 600 celdas de 30 m)…' : 'Preparando la malla D8 de 8 m de la cabecera…')
    try {
      const grid = simGrid.current[domain] ?? await loadSimGrid(domain)
      simGrid.current[domain] = grid
      setSimBusy('Calculando el exceso SCS-CN…')
      const parameters = new URLSearchParams({ precipitacion_mm: String(rainMm), duracion_min: String(duration), humedad: moisture, dominio: domain })
      const [response, scaleForEvent] = await Promise.all([
        fetch(`/api/simulacion/lluvia?${parameters}`),
        fetchRunoffScale(rainMm, duration, moisture, scaleMode, domain),
      ])
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Código ${response.status}`)
      // La escala se fija al inicio y no cambia durante el evento.
      setRunoffScale(scaleForEvent)
      const sim = new RunoffSim(grid, body as RainEvent)
      simRef.current = sim
      setSimEvent(body as RainEvent)
      setSimStatus(null)
      engine.current?.setSimulation(sim)
      setMode('hidrologico')
      setLayers((current) => ({ ...current, red: false, regional: true }))
      if (domain === 'zona') engine.current?.flyTo('valle')
      setPlaying(true)
      setSimBusy('')
    } catch (reason) { setSimBusy(`No se pudo simular: ${(reason as Error).message}`) }
  }

  function resetSimulation() {
    setPlaying(false)
    simRef.current = null
    setSimEvent(null)
    setSimStatus(null)
    setRunoffScale(null)
    engine.current?.setSimulation(null)
    onSimulation(null)
  }

  /** Reinicia el evento al minuto 0 sin cambiar los parámetros ni la escala. */
  function restartSimulation() {
    const sim = simRef.current
    if (!sim) return
    const fresh = new RunoffSim(sim.grid, sim.event)
    simRef.current = fresh
    engine.current?.setSimulation(fresh)
    setSimStatus(null)
    setPlaying(false)
  }

  async function changeScaleMode(next: 'auto' | 'fija') {
    setScaleMode(next)
    if (!simEvent) return
    try { setRunoffScale(await fetchRunoffScale(simEvent.precipitation_mm, simEvent.duration_min, simEvent.moisture, next, simEvent.grid.dominio ?? 'cabecera')) }
    catch (reason) { setSimBusy(`No se pudo calcular la escala: ${(reason as Error).message}`) }
  }

  function seek(minutes: number) {
    let sim = simRef.current
    if (!sim) return
    if (minutes * 60 < sim.time) {
      sim = new RunoffSim(sim.grid, sim.event)
      simRef.current = sim
      engine.current?.setSimulation(sim)
    }
    const steps = Math.ceil((minutes * 60 - sim.time) / sim.dt)
    for (let done = 0; done < steps; done += 20) sim.step(Math.min(20, steps - done))
    engine.current?.refreshWater()
  }

  async function compareGlobal() {
    if (!data || !catchment) return
    setGlobalBasin({ state: 'Consultando Global Watershed (MERIT-Hydro, ~90 m)…' })
    try {
      const parameters = new URLSearchParams({ longitude: String(catchment.outlet.longitude), latitude: String(catchment.outlet.latitude) })
      const response = await fetch(`/api/terrain/catchment/global?${parameters}`)
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Código ${response.status}`)
      setGlobalBasin({ state: '', area_km2: body.area_km2, basin: body.basin, note: body.note, license: body.license })
    } catch (reason) { setGlobalBasin({ state: `Sin respuesta de Global Watershed: ${(reason as Error).message}` }) }
  }

  const simTime = simStatus?.time ?? 0
  // Fin del evento: lluvia más el vaciado de la red (percentil 99 del tiempo de viaje D8 de la malla).
  const simEndMin = simEvent ? Math.ceil(simEvent.duration_min + (simEvent.grid.drain_min ?? 75)) : 0
  const simDomain: SimDomain = simEvent?.grid.dominio ?? domain
  const phase: SimPhase = !simEvent ? 'sin iniciar' : simTime >= simEndMin * 60 ? 'terminado'
    : !playing ? 'en pausa' : simTime < simEvent.duration_min * 60 ? 'lloviendo' : 'vaciado de la red'
  // Valor de la escorrentía bajo el cursor (celda de la malla de simulación: 30 m en la zona, 8 m en la cabecera).
  const hover = useMemo(() => {
    const sim = simRef.current
    if (!cursor || !sim || !simEvent) return null
    const g = simEvent.grid
    const column = Math.floor((cursor.point[0] - g.origin_local[0]) / g.cell_m)
    const row = Math.floor((g.origin_local[1] - cursor.point[1]) / g.cell_m)
    if (column < 0 || row < 0 || column >= g.columns || row >= g.rows) return null
    const index = row * g.columns + column
    if (!sim.grid.cn[index]) return null
    return { q: sim.discharge[index], peak: sim.peak[index], cn: sim.grid.cn[index] }
  // simStatus cambia en cada tic: recalcula el valor bajo el cursor mientras corre la simulación.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cursor, simEvent, simStatus])

  useEffect(() => {
    if (!simEvent) return  // al volver a la vista no se borra el evento ya enviado a la exportación
    onSimulation({
      precipitation_mm: simEvent.precipitation_mm, duration_min: simEvent.duration_min, moisture: simEvent.moisture, scale_mode: scaleMode,
      domain: simDomain,
      viewer_state: {
        'Dominio': `${SIM_DOMAINS[simDomain].label} (${SIM_DOMAINS[simDomain].detail})`,
        'Vista': MODE_LABEL[mode], 'Perspectiva': view2d ? '2D cenital' : '3D',
        'Capas de escorrentía': [style.cells && 'celdas', style.network && 'red de drenaje', style.trails && 'trayectorias', style.particles && 'partículas', style.rain && 'lluvia'].filter(Boolean).join(', ') || 'ninguna',
        'Transparencia': `${Math.round(style.opacity * 100)} %`, 'Grosor de línea': `${style.width} px`,
        'Instante': `${(simTime / 60).toFixed(1)} min`, 'Estado': phase,
      },
    })
  // Solo se informa al cambiar el estado visible, no en cada tic.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [simEvent, scaleMode, mode, view2d, style, phase])

  function captureForReport() {
    const image = engine.current?.capture()
    if (!image || !simEvent) return
    onSimulation({
      precipitation_mm: simEvent.precipitation_mm, duration_min: simEvent.duration_min, moisture: simEvent.moisture, scale_mode: scaleMode,
      domain: simDomain,
      viewer_state: { 'Dominio': SIM_DOMAINS[simDomain].label, 'Vista': MODE_LABEL[mode], 'Instante': `${(simTime / 60).toFixed(1)} min`, 'Estado': phase }, capture: image,
    })
    setSimBusy('Captura del visor guardada para el informe PDF y el paquete ZIP.')
  }

  const geo = (point: Local) => data ? applyAffine(data.manifest.local_to_geo, ...point) : [NaN, NaN]
  const projected = (point: Local) => data ? [point[0] + data.manifest.origin.x, point[1] + data.manifest.origin.y] : [NaN, NaN]

  // Medición y perfil sobre el DTM.
  const measurement = useMemo(() => {
    if (!height || points.length < 2) return null
    let horizontal = 0
    let surface = 0
    const profile: [number, number][] = []
    for (let i = 0; i < points.length - 1; i++) {
      const [x1, y1] = points[i]
      const [x2, y2] = points[i + 1]
      const length = Math.hypot(x2 - x1, y2 - y1)
      const n = Math.max(1, Math.ceil(length / 2))
      let previous = height(x1, y1).z
      for (let k = i === 0 ? 0 : 1; k <= n; k++) {
        const z = height(x1 + ((x2 - x1) * k) / n, y1 + ((y2 - y1) * k) / n).z
        const d = horizontal + (length * k) / n
        if (k > 0 && Number.isFinite(z) && Number.isFinite(previous)) surface += Math.hypot(length / n, z - previous)
        if (Number.isFinite(z)) profile.push([d, z])
        previous = z
      }
      horizontal += length
    }
    const zs = profile.map(([, z]) => z)
    return {
      horizontal, surface, profile,
      min: Math.min(...zs), max: Math.max(...zs),
      drop: profile.length ? profile[profile.length - 1][1] - profile[0][1] : NaN,
      area: points.length > 2 ? polygonArea(points) : 0,
      perimeter: points.length > 2 ? horizontal + Math.hypot(points[0][0] - points[points.length - 1][0], points[0][1] - points[points.length - 1][1]) : horizontal,
    }
  }, [points, height])

  const scaleLength = niceLength(scale * 110)
  const selectedBuilding = selection?.kind === 'edificacion' && data ? data.buildings[selection.building!] : null
  const nearestName = useMemo(() => {
    if (!data || !selection) return null
    let best: PlaceName | null = null
    let distance = Infinity
    for (const name of data.names) {
      const d = Math.hypot(name.x - selection.point[0], name.y - selection.point[1])
      if (d < distance) { distance = d; best = name }
    }
    return best && distance < 400 ? { name: best.n, distance } : null
  }, [data, selection])

  const sourceLabel = (source: string | null) => source === 'urbano' ? 'DTM IGAC 1:1000 (TIN, 4 m)' : source === 'regional' ? 'DSM Copernicus 30 m (incluye vegetación)' : 'sin dato'

  return <section className="city-shell" aria-label="Modelo tridimensional de Pamplona">
    <div className="city-canvas" ref={host} />
    <div className="city-labels" ref={labelHost} aria-hidden="true" />
    {(!data || error) && <div className="city-loading" role="status">
      {error ? <><b>No se pudo abrir el modelo 3D</b><span>{error}</span></> : <><span className="city-spinner" /><b>Cargando la ciudad</b><span>{loading}…</span></>}
    </div>}

    <div className="city-toolbar" role="toolbar" aria-label="Herramientas del visor">
      <div className="city-segment" aria-label="Modo visual">
        {(Object.keys(MODE_LABEL) as Mode[]).map((item) => <button key={item} type="button" className={mode === item ? 'active' : ''} aria-pressed={mode === item} onClick={() => setMode(item)}>{MODE_LABEL[item]}</button>)}
      </div>
      <div className="city-segment">
        <button type="button" className={!view2d ? 'active' : ''} aria-pressed={!view2d} onClick={() => setView2d(false)} title="Vista en perspectiva"><Box size={15} />3D</button>
        <button type="button" className={view2d ? 'active' : ''} aria-pressed={view2d} onClick={() => setView2d(true)} title="Vista cenital"><SquareDashed size={15} />2D</button>
      </div>
      <div className="city-segment" aria-label="Herramienta">
        <button type="button" className={tool === 'consulta' ? 'active' : ''} aria-pressed={tool === 'consulta'} onClick={() => setTool('consulta')} title="Consultar edificaciones y terreno"><MousePointerClick size={15} /></button>
        <button type="button" className={tool === 'distancia' ? 'active' : ''} aria-pressed={tool === 'distancia'} onClick={() => setTool('distancia')} title="Medir distancia"><Ruler size={15} /></button>
        <button type="button" className={tool === 'area' ? 'active' : ''} aria-pressed={tool === 'area'} onClick={() => setTool('area')} title="Medir área"><SquareDashed size={15} /></button>
        <button type="button" className={tool === 'perfil' ? 'active' : ''} aria-pressed={tool === 'perfil'} onClick={() => setTool('perfil')} title="Perfil longitudinal o transversal"><Spline size={15} /></button>
      </div>
      <select aria-label="Vista predefinida" value={view} onChange={(event) => { const next = event.target.value as keyof typeof VIEWS; setView(next); engine.current?.flyTo(next) }}>
        {(Object.keys(VIEWS) as (keyof typeof VIEWS)[]).map((key) => <option key={key} value={key}>{VIEWS[key].label}</option>)}
      </select>
      <button type="button" className="city-icon" onClick={() => engine.current?.flyTo(view)} title="Volver a la vista seleccionada"><Crosshair size={16} /></button>
      <button type="button" className={`city-rain-button ${simOpen ? 'active' : ''}`} onClick={() => setSimOpen(!simOpen)} aria-expanded={simOpen}><CloudRain size={15} />Simular lluvia</button>
      <button type="button" className={`city-icon ${layersOpen ? 'active' : ''}`} onClick={() => setLayersOpen(!layersOpen)} aria-expanded={layersOpen} title="Capas"><Layers size={16} /></button>
      <button type="button" className="city-icon" onClick={() => host.current?.parentElement?.requestFullscreen?.()} title="Pantalla completa"><Maximize2 size={16} /></button>
    </div>

    {simOpen && <div className="city-card city-sim">
      <div className="city-card-head"><b>Simulación integrada de lluvia y escorrentía</b><button type="button" className="city-icon" onClick={() => setSimOpen(false)} aria-label="Cerrar simulación"><X size={14} /></button></div>
      <p className="city-note">Evento compartido con el escenario de la plataforma: cambiar P, D o la humedad aquí actualiza los cálculos de escorrentía, el hidrograma y las exportaciones.</p>
      <div className="nf"><div className="nf-head"><label>Área simulada</label></div>
        <div className="segmented" role="group" aria-label="Área simulada">
          {(Object.keys(SIM_DOMAINS) as SimDomain[]).map((key) => <button type="button" key={key} className={domain === key ? 'selected' : ''} aria-pressed={domain === key} onClick={() => setDomain(key)} title={SIM_DOMAINS[key].detail}>{SIM_DOMAINS[key].label}</button>)}
        </div>
        <p className="city-note">{SIM_DOMAINS[domain].detail}. {domain === 'zona' ? 'Toda la zona del gemelo, montañas incluidas: el DSM incluye vegetación y edificios, y el tránsito dura hasta drenar los cauces largos.' : 'Más detalle en el casco urbano; las laderas fuera del DTM no aportan.'}</p>
      </div>
      <NumericField id="sim-i" label="Intensidad de la lluvia i" unit="mm/h" value={Number(intensity.toFixed(2))} min={0} positive max={500} step={1} slider sliderMax={150}
        onChange={setIntensity} presets={[5, 15, 30, 60, 100].map((value) => ({ label: `${value}`, value }))}
        hint="Al cambiar i se conserva la duración D y se recalcula P = i · D. Las gotas del visor se hacen más densas con la intensidad." />
      <NumericField id="sim-p" label="Precipitación total del evento P" unit="mm" value={rainMm} min={0} positive max={500} step={1} slider sliderMax={150}
        onChange={setRainMm} presets={[10, 25, 42, 60, 100].map((value) => ({ label: `${value}`, value }))} />
      <NumericField id="sim-d" label="Duración D" unit="min" value={duration} min={5} max={1440} step={5} slider sliderMax={360}
        onChange={setDuration} presets={[15, 30, 60, 120, 180, 360].map((value) => ({ label: `${value}`, value }))} hint="Entre 5 y 1440 min." />
      <div className="nf"><div className="nf-head"><label>Humedad antecedente</label></div>
        <div className="segmented segmented-3" role="group" aria-label="Humedad antecedente">
          {(['dry', 'normal', 'wet'] as const).map((value) => <button type="button" key={value} className={moisture === value ? 'selected' : ''} aria-pressed={moisture === value} onClick={() => setMoisture(value)}>{value === 'dry' ? 'Seca · I' : value === 'normal' ? 'Normal · II' : 'Húmeda · III'}</button>)}
        </div>
      </div>
      <p className="city-note">i = P/D = {decimals.format(intensity)} mm/h, constante durante D (hietograma uniforme). Para diseño use la curva IDF de la estación representativa y el período de retorno exigido por la Resolución 0330 de 2017.</p>
      <div className="city-actions">
        <button type="button" onClick={() => void startSimulation()} disabled={!!simBusy && !simBusy.startsWith('No') && !simBusy.startsWith('Captura')}><CloudRain size={14} /> {simEvent ? 'Iniciar de nuevo' : 'Iniciar'}</button>
        {simEvent && <button type="button" onClick={() => setPlaying(!playing)} disabled={phase === 'terminado'}>{playing ? <><Pause size={14} /> Pausar</> : <><Play size={14} /> Reanudar</>}</button>}
        {simEvent && <button type="button" className="secondary" onClick={restartSimulation}><RotateCcw size={14} /> Reiniciar</button>}
        {simEvent && <button type="button" className="secondary" onClick={resetSimulation}><X size={14} /> Quitar</button>}
        <label className="city-inline">Velocidad <select value={speed} onChange={(change) => setSpeed(Number(change.target.value))}>{[30, 60, 120, 300, 600, 1200].map((value) => <option key={value} value={value}>×{value}</option>)}</select></label>
      </div>
      {simEvent && (simEvent.precipitation_mm !== rainMm || simEvent.duration_min !== duration || simEvent.moisture !== moisture) &&
        <div className="city-note city-changed">La lluvia cambió (i = {decimals.format(intensity)} mm/h, P = {decimals.format(rainMm)} mm, D = {duration} min).
          <button type="button" onClick={() => void startSimulation()}><CloudRain size={13} /> Aplicar y reiniciar la simulación</button></div>}
      {simEvent && simDomain !== domain && <p className="city-note">Eligió «{SIM_DOMAINS[domain].label}»: pulse «Iniciar de nuevo» para simular esa área.</p>}
      {simBusy && <p className="city-note">{simBusy}</p>}
      <details className="city-assumptions" open={!!simEvent}><summary>Capas y escala de color</summary>
        <div className="city-toggle-grid">
          {([['cells', 'Celdas (caudal)'], ['network', 'Red de drenaje'], ['trails', 'Trayectorias'], ['particles', 'Partículas'], ['rain', 'Lluvia']] as const).map(([key, label]) =>
            <label key={key}><input type="checkbox" checked={style[key]} onChange={(change) => setStyle({ ...style, [key]: change.target.checked })} />{label}</label>)}
        </div>
        <div className="city-field"><span>Transparencia de la escorrentía: <b>{Math.round(style.opacity * 100)} %</b></span>
          <input type="range" min={0.2} max={1} step={0.05} value={style.opacity} onChange={(change) => setStyle({ ...style, opacity: Number(change.target.value) })} /></div>
        <div className="city-field"><span>Grosor de trayectorias: <b>{style.width} px</b></span>
          <input type="range" min={1} max={6} step={0.2} value={style.width} onChange={(change) => setStyle({ ...style, width: Number(change.target.value) })} /></div>
        <div className="nf"><div className="nf-head"><label>Máximo de la escala</label></div>
          <div className="segmented" role="group" aria-label="Máximo de la escala">
            <button type="button" className={scaleMode === 'auto' ? 'selected' : ''} aria-pressed={scaleMode === 'auto'} onClick={() => void changeScaleMode('auto')}>Automático por evento</button>
            <button type="button" className={scaleMode === 'fija' ? 'selected' : ''} aria-pressed={scaleMode === 'fija'} onClick={() => void changeScaleMode('fija')}>Fijo (10 m³/s)</button>
          </div></div>
      </details>
      {simEvent && <>
        <div className="city-field"><span>t = <b>{numbers.format(simTime / 60)} min</b> de {simEndMin} · <b>{phase}</b> · {SIM_DOMAINS[simDomain].label}</span>
          <input type="range" min={0} max={simEndMin} step={1} value={Math.round(simTime / 60)} onChange={(change) => seek(Number(change.target.value))} aria-label="Instante de la simulación" />
        </div>
        <SimResults event={simEvent} status={simStatus} shared={event} phase={phase} />
        {simStatus && simStatus.hydrograph.length > 2 && <Hydrograph points={simStatus.hydrograph} duration={simEvent.duration_min} end={simEndMin} />}
        <div className="city-actions"><button type="button" className="secondary" onClick={captureForReport}>Guardar captura para el informe</button></div>
        <details className="city-assumptions"><summary>Método y supuestos</summary><p>{simEvent.method}</p><ul>{simEvent.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
          <p>Las gotas son un efecto gráfico ilustrativo. Las partículas y trayectorias siguen la red D8 a la velocidad TR-55 de cada celda (aceleradas ×{Math.min(speed, 15)} para que se vean); su color, como el de las celdas, es el caudal de tránsito de la celda. No representan profundidad ni extensión de inundación.</p></details>
      </>}
    </div>}

    {layersOpen && <div className="city-card city-layers">
      <div className="city-card-head"><b>Capas</b><button type="button" className="city-icon" onClick={() => setLayersOpen(false)} aria-label="Cerrar capas"><X size={14} /></button></div>
      {(Object.keys(LAYER_LABELS) as LayerKey[]).map((key) => <label key={key}><input type="checkbox" checked={layers[key]} onChange={(event) => setLayers({ ...layers, [key]: event.target.checked })} />{LAYER_LABELS[key]}</label>)}
      <label><input type="checkbox" checked={shadows} onChange={(event) => setShadows(event.target.checked)} /><Sun size={13} /> Sombras (sol fijo, ilustrativo)</label>
      <div className="city-field"><span>Exageración vertical del terreno</span>
        <select value={exaggeration} onChange={(event) => setExaggeration(Number(event.target.value))}>{[1, 1.5, 2, 3].map((value) => <option key={value} value={value}>{value}×</option>)}</select>
      </div>
      <div className="city-field"><span>Altura estimada por defecto: <b>{defaultHeight} m</b></span>
        <input type="range" min={3} max={15} step={0.5} value={defaultHeight} onChange={(event) => setDefaultHeight(Number(event.target.value))} />
      </div>
      <p className="city-note">La capa Constr_R del IGAC no trae alturas ni pisos: todas las alturas son supuestos de visualización.</p>
      {networkState && <p className="city-note">{networkState}</p>}
    </div>}

    <div className={`city-card city-legend ${legendOpen ? '' : 'collapsed'}`}>
      <button type="button" className="city-card-head" onClick={() => setLegendOpen(!legendOpen)} aria-expanded={legendOpen}><b>Leyenda · {MODE_LABEL[mode]}</b><span>{legendOpen ? '−' : '+'}</span></button>
      {legendOpen && data && <div className="city-legend-body">
        {mode === 'realista' && <ul>{data.manifest.classes.filter((item) => [1, 3, 5, 20, 21, 22, 23, 25, 27].includes(item.index)).map((item) => <li key={item.index}><i style={{ background: item.color }} />{item.name}</li>)}</ul>}
        {mode === 'topografico' && <><div className="city-ramp" style={{ background: `linear-gradient(90deg, ${HYPSO.join(', ')})` }} />
          <div className="city-ramp-labels"><span>{numbers.format(data.manifest.urban_terrain.min_m)} m</span><span>2800 m</span></div>
          <p>Curvas cada 5 m (gruesas cada 25 m) en la cabecera; cada 25 m en el entorno. Cotas IGAC sin datum vertical declarado.</p></>}
        {mode === 'hidrologico' && <><ul>{NETWORK_CLASSES.map((item) => <li key={item.label}><i className="line" style={{ background: item.color }} />Área drenada {item.label}</li>)}
          <li><i className="line" style={{ background: '#0f5fd0' }} />Ríos y quebradas IGAC (1:25 000; drenaje 1:1000 en la cabecera)</li><li><i style={{ background: '#1452b8' }} />Cuerpos de agua y cauces IGAC</li><li><i className="line" style={{ background: '#ff7a1a' }} />Cuenca delimitada</li></ul>
          <p>Red D8 de área contribuyente topográfica sobre el DTM acondicionado. No es un modelo hidráulico ni muestra inundación.</p>
          </>}
        {simEvent && runoffScale && <RunoffLegend scale={runoffScale} hover={hover} />}
        <ul className="city-legend-buildings"><li><i style={{ background: '#ece6dc' }} /><span>Edificación: huella IGAC real, <b>altura estimada</b> ({defaultHeight} m por defecto)</span></li>
          <li><i style={{ background: '#9fb3c2' }} /><span>Tanque (CDescrip IGAC)</span></li>
          <li><span>Alturas verificadas: <b>0</b> de {numbers.format(data.buildings.length)} · asignadas por el usuario: {Object.keys(overrides).length}</span></li></ul>
      </div>}
    </div>

    {selection && data && tool === 'consulta' && <div className="city-card city-info">
      <div className="city-card-head"><b>{selectedBuilding ? 'Edificación' : 'Punto del terreno'}</b><button type="button" className="city-icon" onClick={() => setSelection(null)} aria-label="Cerrar"><X size={14} /></button></div>
      <dl>
        {selectedBuilding && <>
          <dt>Huella</dt><dd>IGAC Constr_R · CTipo {selectedBuilding.t}{selectedBuilding.d ? ` · ${selectedBuilding.d}` : ''}</dd>
          <dt>Área de la huella</dt><dd>{decimals.format(selectedBuilding.a)} m²{selectedBuilding.a > 600 && <small>El polígono IGAC puede agrupar varias construcciones contiguas (bloque o manzana).</small>}</dd>
          <dt>Cota del terreno</dt><dd>{decimals.format(selectedBuilding.z0)} – {decimals.format(selectedBuilding.z1)} m (desnivel {decimals.format(selectedBuilding.z1 - selectedBuilding.z0)} m)</dd>
          <dt>Altura mostrada</dt><dd><span className="city-estimated">estimada, no medida</span>
            <NumericField id="altura-edificio" label="Altura asignada" unit="m" compact value={overrides[selection.building!] ?? defaultHeight} min={1} max={80} step={0.5}
              onChange={(value) => setOverrides({ ...overrides, [selection.building!]: value })} hint="Entre 1 y 80 m (≈ 3 m por piso)." />
            {overrides[selection.building!] !== undefined && <button type="button" className="city-link" onClick={() => { const next = { ...overrides }; delete next[selection.building!]; setOverrides(next) }}>usar la altura por defecto</button>}
          </dd>
        </>}
        {!selectedBuilding && <><dt>Elevación</dt><dd>{Number.isFinite(selection.z) ? `${decimals.format(selection.z)} m` : 'sin dato'} <small>{sourceLabel(selection.source)}</small></dd></>}
        <dt>EPSG:9377</dt><dd>E {numbers.format(projected(selection.point)[0])} · N {numbers.format(projected(selection.point)[1])}</dd>
        <dt>WGS84</dt><dd>{geo(selection.point)[1].toFixed(6)}°, {geo(selection.point)[0].toFixed(6)}°</dd>
        {nearestName && <><dt>Referencia</dt><dd>{nearestName.name} ({numbers.format(nearestName.distance)} m)</dd></>}
      </dl>
      <div className="city-actions">
        <button type="button" onClick={() => void delineate(selection.point)}>Delimitar cuenca aquí</button>
        {catchment && <button type="button" onClick={onUseCatchment}>Usar en escorrentía</button>}
        {catchment && <button type="button" className="secondary" onClick={() => void compareGlobal()}>Comparar con Global Watershed</button>}
      </div>
      <label className="city-inline">Ajuste de la salida al cauce: <select value={snapRadius} onChange={(event) => setSnapRadius(Number(event.target.value))}>{[0, 10, 25, 50, 100].map((value) => <option key={value} value={value}>{value ? `${value} m` : 'sin ajuste'}</option>)}</select></label>
      {catchmentState && <p className="city-note">{catchmentState}</p>}
      {catchment && <CatchmentSummary catchment={catchment} />}
      {globalBasin && <p className="city-note">{globalBasin.state || <>Global Watershed: <b>{decimals.format(globalBasin.area_km2 ?? NaN)} km²</b> (línea morada discontinua) frente a {decimals.format(catchment?.area_km2 ?? NaN)} km² locales ({decimals.format((((catchment?.area_km2 ?? 0) - (globalBasin.area_km2 ?? 0)) / (globalBasin.area_km2 || 1)) * 100)} %). {(catchment?.area_km2 ?? 0) < 0.2 * (globalBasin.area_km2 ?? 0) ? 'Global Watershed desplaza la salida al río MERIT más cercano, por eso su cuenca es mucho mayor. ' : ''}{globalBasin.note} {globalBasin.license}</>}</p>}
    </div>}

    {tool !== 'consulta' && <div className="city-card city-measure">
      <div className="city-card-head"><b>{tool === 'distancia' ? 'Distancia' : tool === 'area' ? 'Área' : 'Perfil del terreno'}</b>
        <button type="button" className="city-icon" onClick={() => setPoints([])} title="Borrar"><Trash2 size={14} /></button></div>
      {!measurement && <p className="city-note">Haga clic sobre el terreno para {tool === 'area' ? 'trazar el polígono' : tool === 'perfil' ? 'trazar la línea del perfil (longitudinal a lo largo del cauce o transversal a través del valle)' : 'agregar vértices'}.</p>}
      {measurement && <>
        <dl>
          {tool === 'area' ? <><dt>Área planimétrica</dt><dd>{measurement.area >= 10000 ? `${decimals.format(measurement.area / 10000)} ha` : `${numbers.format(measurement.area)} m²`}</dd>
            <dt>Perímetro</dt><dd>{formatLength(measurement.perimeter)}</dd></>
            : <><dt>Distancia horizontal</dt><dd>{formatLength(measurement.horizontal)}</dd>
              <dt>Sobre el terreno</dt><dd>{formatLength(measurement.surface)}</dd>
              <dt>Desnivel</dt><dd>{decimals.format(measurement.drop)} m · pendiente media {decimals.format((measurement.drop / measurement.horizontal) * 100)} %</dd></>}
        </dl>
        {tool === 'perfil' && <Profile profile={measurement.profile} min={measurement.min} max={measurement.max} />}
        <p className="city-note">Cotas del DTM IGAC (4 m) o, fuera de la cabecera, del DSM Copernicus de 30 m.</p>
      </>}
    </div>}

    <button type="button" className="city-compass" onClick={() => engine.current?.northUp()} title="Orientar al norte" aria-label="Orientar al norte">
      <span style={{ transform: `rotate(${-heading}deg)` }}><b>N</b><i /></span>
    </button>

    <footer className="city-status">
      <div className="city-scale"><i style={{ width: `${scaleLength / scale}px` }} /><span>{formatLength(scaleLength)}</span></div>
      <div className="city-cursor">{cursor ? <>E {numbers.format(projected(cursor.point)[0])} · N {numbers.format(projected(cursor.point)[1])} <span>·</span> {geo(cursor.point)[1].toFixed(5)}°, {geo(cursor.point)[0].toFixed(5)}° <span>·</span> <b>{Number.isFinite(cursor.z) ? `${decimals.format(cursor.z)} m` : 'sin dato'}</b> <small>{sourceLabel(cursor.source)}</small></> : 'Mueva el cursor sobre el terreno para ver coordenadas y elevación'}</div>
      <div className="city-version" title={version ? `Motor científico: ${version.motor_cientifico.estado}` : undefined}>
        v{version?.version ?? '—'} · {version?.commit ? version.commit.slice(0, 7) : 'commit no informado'} · {version?.built_at?.slice(0, 10) ?? '—'} · {version?.platform ?? '—'}
      </div>
      <details className="city-credits"><summary>Fuentes</summary><div>{data?.manifest.credits.map((credit) => <p key={credit}>{credit}</p>)}
        <p>Vértice local (0, 0) = EPSG:9377 E {data?.manifest.origin.x} N {data?.manifest.origin.y}. Error máximo del ajuste lon/lat → local: {data ? decimals.format(data.manifest.geo_fit_max_error_m) : '—'} m.</p></div></details>
    </footer>
  </section>
}

function Profile({ profile, min, max }: { profile: [number, number][]; min: number; max: number }) {
  if (profile.length < 2) return null
  const width = 300
  const h = 120
  const total = profile[profile.length - 1][0] || 1
  const pad = Math.max(1, (max - min) * 0.1)
  const y = (z: number) => h - ((z - (min - pad)) / (max - min + 2 * pad)) * h
  const path = profile.map(([d, z], index) => `${index ? 'L' : 'M'}${((d / total) * width).toFixed(1)},${y(z).toFixed(1)}`).join('')
  return <figure className="city-profile">
    <svg viewBox={`0 0 ${width} ${h}`} role="img" aria-label={`Perfil de ${formatLength(total)}, cotas entre ${numbers.format(min)} y ${numbers.format(max)} m`}>
      <path d={`${path}L${width},${h}L0,${h}Z`} className="fill" />
      <path d={path} className="stroke" />
    </svg>
    <figcaption><span>{numbers.format(max)} m</span><span>{numbers.format(min)} m</span><span>0 – {formatLength(total)}</span></figcaption>
  </figure>
}

function CatchmentSummary({ catchment }: { catchment: Catchment }) {
  const m = catchment.morphometry
  const area = catchment.area_km2 >= 1 ? `${decimals.format(catchment.area_km2)} km²` : catchment.area_km2 >= 0.01 ? `${decimals.format(catchment.area_km2 * 100)} ha` : `${numbers.format(catchment.area_km2 * 1e6)} m²`
  const source = catchment.dem.source === 'cabecera' ? 'DTM IGAC 4 m' : catchment.dem.source === 'municipio' ? 'DEM Copernicus 30 m' : 'DEM cargado'
  return <div className="city-catchment">
    <p><b>Cuenca D8 · {source}: {area}</b> · salida desplazada {numbers.format(catchment.outlet.snap_distance_m)} m{catchment.touches_dem_edge ? ' · toca el borde del DEM: área incompleta' : ''}</p>
    {m && <dl>
      <dt>Perímetro</dt><dd>{decimals.format(m.perimetro_km)} km</dd>
      <dt>Long. máx. de flujo</dt><dd>{decimals.format(m.longitud_maxima_flujo_km)} km</dd>
      <dt>Cotas</dt><dd>{numbers.format(m.cota_minima_m)} – {numbers.format(m.cota_maxima_m)} m (media {numbers.format(m.cota_media_m)})</dd>
      <dt>Pendiente media</dt><dd>cuenca {decimals.format(m.pendiente_media_cuenca_pct)} % · cauce {m.pendiente_media_cauce_pct != null ? decimals.format(m.pendiente_media_cauce_pct) : '—'} %</dd>
      <dt>Gravelius Kc</dt><dd>{m.coeficiente_compacidad_gravelius != null ? m.coeficiente_compacidad_gravelius.toFixed(2) : '—'} · Horton Kf {m.factor_forma_horton != null ? m.factor_forma_horton.toFixed(2) : '—'}</dd>
    </dl>}
    {catchment.area_km2 < 0.01 && <p className="city-note">Cuenca muy pequeña: aumente el ajuste al cauce o haga clic sobre la red D8 (modo Hidrológico).</p>}
  </div>
}

function Hydrograph({ points, duration, end }: { points: [number, number][]; duration: number; end: number }) {
  const width = 300
  const h = 90
  const tMax = Math.max(end, duration, points[points.length - 1][0])
  const qMax = Math.max(0.01, ...points.map(([, q]) => q))
  const step = Math.max(1, Math.floor(points.length / 300))
  const path = points.filter((_, index) => index % step === 0).map(([t, q], index) => `${index ? 'L' : 'M'}${((t / tMax) * width).toFixed(1)},${(h - (q / qMax) * (h - 6)).toFixed(1)}`).join('')
  return <figure className="city-profile">
    <svg viewBox={`0 0 ${width} ${h}`} role="img" aria-label={`Hidrograma en la salida, pico ${qMax.toFixed(2)} m³/s`}>
      <rect x={0} y={0} width={(duration / tMax) * width} height={h} fill="#9fb6cc33" />
      <path d={path} className="stroke" />
    </svg>
    <figcaption><span>Hidrograma en la salida · máx. {qMax.toFixed(2)} m³/s</span><span>0 – {Math.round(tMax)} min</span></figcaption>
  </figure>
}

type SimStatus = { time: number; rain: number; outlet: number; peak: number; generated: number; exported: number; transit: number; hydrograph: [number, number][] }

/** Resultados en tiempo real del evento: cada valor sale del estado del modelo, no de una animación. */
function SimResults({ event, status, shared, phase }: { event: RainEvent; status: SimStatus | null; shared: SharedEvent; phase: SimPhase }) {
  const area_m2 = event.summary.area_km2 * 1e6
  const rainSoFar = status?.rain ?? 0
  const depth = status ? (status.generated / area_m2) * 1000 : 0
  const rows: [string, string][] = [
    ['Intensidad i', `${decimals.format(event.precipitation_mm / (event.duration_min / 60))} mm/h`],
    ['Precipitación acumulada P', `${decimals.format(rainSoFar)} de ${decimals.format(event.precipitation_mm)} mm`],
    ['Tiempo / duración', `${decimals.format((status?.time ?? 0) / 60)} min / ${numbers.format(event.duration_min)} min`],
    ['Área simulada', `${decimals.format(event.summary.area_km2)} km² (malla D8 de 8 m)`],
    ['CN medio de la malla', `${decimals.format(event.summary.mean_cn)} (coberturas, suelo C)`],
    ['C del evento (Q/P)', rainSoFar > 0 ? (depth / rainSoFar).toFixed(3) : '—'],
    ['Tc del escenario', shared.concentration_minutes ? `${decimals.format(shared.concentration_minutes)} min (panel)` : '—'],
    ['Lámina escurrida acumulada', `${decimals.format(depth)} mm`],
    ['Pérdidas acumuladas', `${decimals.format(Math.max(0, rainSoFar - depth))} mm`],
    ['Volumen de escorrentía', `${numbers.format(status?.generated ?? 0)} m³ (final ${numbers.format(event.summary.runoff_volume_m3)} m³)`],
    ['Caudal instantáneo en la salida', `${formatDischarge(status?.outlet ?? 0)} m³/s`],
    ['Caudal pico en la salida', `${formatDischarge(status?.peak ?? 0)} m³/s`],
    ['Balance', status ? `generado ${numbers.format(status.generated)} = salido ${numbers.format(status.exported)} + en tránsito ${numbers.format(status.transit)} m³` : '—'],
    ['Método', 'SCS-CN por celda + depósitos lineales en D8'],
    ['Estado', phase],
  ]
  if (shared.runoff_coefficient != null && shared.curve_number != null) {
    rows.splice(6, 0, ['C y CN del panel (métodos agregados)', `C = ${shared.runoff_coefficient.toFixed(2)} · CN = ${decimals.format(shared.curve_number)}`])
  }
  return <dl className="city-sim-results">{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}

function RunoffLegend({ scale, hover }: { scale: RunoffScale; hover: { q: number; peak: number; cn: number } | null }) {
  const position = hover ? scalePosition(hover.q, scale) : -1
  const cls = hover ? classOf(hover.q, scale) : null
  return <div className="runoff-legend">
    <p><b>Caudal de tránsito por celda</b> <small>(m³/s · modelo conceptual de depósitos lineales)</small></p>
    <div className="city-ramp runoff-ramp" style={{ background: cssGradient() }}>
      {position >= 0 && <i className="runoff-marker" style={{ left: `${position * 100}%` }} aria-hidden="true" />}
    </div>
    <div className="city-ramp-labels"><span>{formatDischarge(scale.minimo)}</span><span>escala logarítmica</span><span>{formatDischarge(scale.maximo)}</span></div>
    <ul className="runoff-classes">{scale.clases.map((item) => <li key={item.clase}><i style={{ background: item.color }} />{item.clase}<span>{formatDischarge(item.desde)} – {formatDischarge(item.hasta)}</span></li>)}</ul>
    <p className="runoff-hover">{hover ? <>Bajo el cursor: <b>{formatDischarge(hover.q)} m³/s</b> · pico {formatDischarge(hover.peak)} m³/s · {cls ? cls.clase : 'bajo el mínimo'} · CN {hover.cn}</> : 'Pase el cursor sobre el terreno para leer el caudal de la celda.'}</p>
    <p>Máximo {scale.modo === 'auto' ? 'automático por evento' : 'fijo'}: {scale.criterio_maximo}. La escala no cambia mientras corre el evento. No es profundidad ni mancha de inundación.</p>
  </div>
}
