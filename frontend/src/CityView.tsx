import { useEffect, useMemo, useRef, useState } from 'react'
import * as THREE from 'three'
import { MapControls } from 'three/examples/jsm/controls/MapControls.js'
import { Line2 } from 'three/examples/jsm/lines/Line2.js'
import { LineGeometry } from 'three/examples/jsm/lines/LineGeometry.js'
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js'
import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js'
import { LineSegmentsGeometry } from 'three/examples/jsm/lines/LineSegmentsGeometry.js'
import {
  Box, Crosshair, Footprints, Layers, Maximize2, Mountain, MousePointerClick, Ruler, Spline, SquareDashed, Sun, Trash2, X,
} from 'lucide-react'
import {
  applyAffine, buildingGeometry, formatLength, loadCity, makeHeight, niceLength, polygonArea, terrainGeometry, Z_REF,
  type BuildingMesh, type CityData, type PlaceName,
} from './city3d'
import type { Catchment } from './SpatialAnalysis'
import type { Basin, TerrainResult } from './types'
import type { VersionInfo } from './version'

type Mode = 'realista' | 'topografico' | 'hidrologico'
type Tool = 'consulta' | 'distancia' | 'area' | 'perfil'
type LayerKey = 'edificaciones' | 'arboles' | 'nombres' | 'red' | 'cuenca' | 'regional'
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
  setNetwork: (segments: number[] | null, areas: number[]) => void
  setBasin: (rings: Local[][] | null, outlet: Local | null) => void
  setMeasure: (points: Local[], closed: boolean) => void
  setView2D: (on: boolean) => void
  setWalk: (on: boolean) => void
  flyTo: (view: keyof typeof VIEWS) => void
  northUp: () => void
  setTool: (tool: Tool) => void
  dispose: () => void
}

const LAYER_LABELS: Record<LayerKey, string> = {
  edificaciones: 'Edificaciones (IGAC, altura estimada)',
  arboles: 'Arbolado (IGAC, símbolos)',
  nombres: 'Nombres geográficos (IGAC)',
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
  const local = { uInterval: { value: interval } }
  material.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, uniforms, local)
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uZRef;\nvarying float vElev;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvElev = position.y + uZRef;')
    const stops = HYPSO.map((hex) => `vec3(${new THREE.Color(hex).toArray().map((v) => v.toFixed(4)).join(', ')})`)
    const ramp = stops.slice(1).map((stop, index) => `if (s <= ${index + 1}.0) return mix(${stops[index]}, ${stop}, s - ${index}.0);`).join('\n  ')
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', `#include <common>
uniform int uMode;
uniform float uMin;
uniform float uMax;
uniform float uInterval;
varying float vElev;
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
  let basin: THREE.Group | null = null
  let measure: THREE.Group | null = null
  const layers: Record<LayerKey, boolean> = { edificaciones: true, arboles: true, nombres: true, red: false, cuenca: true, regional: true }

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
  let walking = false
  let tool: Tool = 'consulta'
  const keys = new Set<string>()
  let yaw = 0
  let pitch = 0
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
    if (walking) renderer.domElement.setPointerCapture(event.pointerId)
  }
  const onPointerMove = (event: PointerEvent) => {
    if (walking && downAt && event.buttons) {
      yaw -= event.movementX * 0.003
      pitch = THREE.MathUtils.clamp(pitch - event.movementY * 0.003, -1.2, 1.2)
      invalidate()
      return
    }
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
  const onKey = (event: KeyboardEvent) => {
    if (!walking || (event.target as HTMLElement)?.closest('input, select, textarea')) return
    if (event.type === 'keydown') keys.add(event.key.toLowerCase())
    else keys.delete(event.key.toLowerCase())
    invalidate()
  }
  let hover: PointerEvent | null = null
  renderer.domElement.addEventListener('pointerdown', onPointerDown)
  renderer.domElement.addEventListener('pointermove', onPointerMove)
  renderer.domElement.addEventListener('pointerup', onPointerUp)
  renderer.domElement.addEventListener('pointerleave', onLeave)
  window.addEventListener('keydown', onKey)
  window.addEventListener('keyup', onKey)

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
        if (distance > (walking ? Math.min(rule.reach, 140) : rule.reach)) continue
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
    if (walking) {
      const speed = (keys.has('shift') ? 12 : 3.5) * dt
      forward.set(-Math.sin(yaw), 0, -Math.cos(yaw))
      const right = new THREE.Vector3(-forward.z, 0, forward.x)
      if (keys.has('w') || keys.has('arrowup')) camera.position.addScaledVector(forward, speed)
      if (keys.has('s') || keys.has('arrowdown')) camera.position.addScaledVector(forward, -speed)
      if (keys.has('d') || keys.has('arrowright')) camera.position.addScaledVector(right, speed)
      if (keys.has('a') || keys.has('arrowleft')) camera.position.addScaledVector(right, -speed)
      const ground = terrainY(camera.position.x, -camera.position.z)
      if (Number.isFinite(ground)) camera.position.y = ground + 1.7
      camera.rotation.set(pitch, yaw, 0)
      if (keys.size) dirty = true
    } else {
      if (controls.update()) dirty = true
      const ground = terrainY(camera.position.x, -camera.position.z)
      if (Number.isFinite(ground) && camera.position.y < ground + 4) { camera.position.y = ground + 4; dirty = true }
    }
    if (!dirty) return
    dirty = false
    const distance = walking ? 300 : camera.position.distanceTo(controls.target)
    const focus = walking ? camera.position : controls.target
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
      if (basin) basin.visible = next.cuenca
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
    setBasin(rings, outlet) {
      disposeGroup(basin)
      basin = null
      if (!rings) return invalidate()
      basin = new THREE.Group()
      for (const ring of rings) {
        const geometry = new LineGeometry()
        geometry.setPositions(draped(ring, true, 4, 1.5))
        basin.add(new Line2(geometry, trackMaterial(lineMaterial('#ff7a1a', 3.5))))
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
    setWalk(on) {
      if (on === walking) return
      walking = on
      controls.enabled = !on
      keys.clear()
      if (on) {
        const target = controls.target.clone()
        const direction = target.clone().sub(camera.position).setY(0).normalize()
        yaw = Math.atan2(-direction.x, -direction.z)
        pitch = 0
        camera.position.set(target.x, target.y + 1.7, target.z)
        camera.near = 0.3
      } else {
        camera.near = 0.5
        camera.getWorldDirection(forward)
        const target = camera.position.clone().addScaledVector(forward.setY(0).normalize(), 60)
        target.y = terrainY(target.x, -target.z)
        controls.target.copy(target)
        camera.position.add(new THREE.Vector3(0, 120, 0)).addScaledVector(forward, -120)
        controls.update()
      }
      camera.updateProjectionMatrix()
      invalidate()
    },
    flyTo(view) { if (!walking) placeCamera(VIEWS[view], true) },
    northUp() {
      if (walking) { yaw = 0; return invalidate() }
      const offset = camera.position.clone().sub(controls.target)
      const horizontal = Math.hypot(offset.x, offset.z)
      flight = { from: camera.position.clone(), to: controls.target.clone().add(new THREE.Vector3(0, offset.y, horizontal || 0.01)), fromTarget: controls.target.clone(), toTarget: controls.target.clone(), start: performance.now() }
      invalidate()
    },
    setTool(next) {
      tool = next
      renderer.domElement.style.cursor = next === 'consulta' ? 'default' : 'crosshair'
    },
    dispose() {
      cancelAnimationFrame(frame)
      cancelAnimationFrame(hoverFrame)
      observer.disconnect()
      window.removeEventListener('keydown', onKey)
      window.removeEventListener('keyup', onKey)
      controls.dispose()
      disposeGroup(network); disposeGroup(basin); disposeGroup(measure)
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

interface Props {
  version: VersionInfo | null
  basin?: Basin | null
  onCatchment: (catchment: Catchment) => void
  onUseCatchment: () => void
}

export default function CityView({ version, basin, onCatchment, onUseCatchment }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const labelHost = useRef<HTMLDivElement>(null)
  const engine = useRef<Engine | null>(null)
  const [data, setData] = useState<CityData | null>(null)
  const [loading, setLoading] = useState('Preparando')
  const [error, setError] = useState('')
  const [mode, setMode] = useState<Mode>('realista')
  const [tool, setTool] = useState<Tool>('consulta')
  const [view2d, setView2d] = useState(false)
  const [walk, setWalk] = useState(false)
  const [layers, setLayers] = useState<Record<LayerKey, boolean>>({ edificaciones: true, arboles: true, nombres: true, red: false, cuenca: true, regional: true })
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
  useEffect(() => { engine.current?.setWalk(walk) }, [walk, data])
  useEffect(() => { engine.current?.setTool(tool); setPoints([]) }, [tool, data])
  useEffect(() => {
    localStorage.setItem('hydropamplona-alturas', JSON.stringify(overrides))
    engine.current?.setBuildingHeights((index) => overrides[index] ?? defaultHeight)
  }, [overrides, defaultHeight, data])
  useEffect(() => {
    engine.current?.setSelection(selection?.kind === 'edificacion' ? selection.building! : null, selection?.kind === 'terreno' ? selection.point : null)
  }, [selection, data])
  useEffect(() => { engine.current?.setMeasure(points, tool === 'area') }, [points, tool, data])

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
    if (mode === 'hidrologico' && !layers.red) setLayers((current) => ({ ...current, red: true }))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode])
  useEffect(() => {
    engine.current?.setNetwork(network?.network?.segments_m ?? null, network?.network?.area_km2 ?? [])
  }, [network, data])

  const shownBasin = catchment?.basin ?? basin ?? null
  useEffect(() => {
    if (!data || !engine.current) return
    if (!shownBasin) return engine.current.setBasin(null, null)
    const outlet = catchment ? applyAffine(data.manifest.geo_to_local, catchment.outlet.longitude, catchment.outlet.latitude) : null
    engine.current.setBasin(toLocalRings(shownBasin, data.manifest.geo_to_local), outlet)
  }, [shownBasin, catchment, data])

  async function delineate(point: Local) {
    if (!data) return
    const [longitude, latitude] = applyAffine(data.manifest.local_to_geo, ...point)
    setCatchmentState('Delimitando la cuenca con D8 sobre el DTM de 4 m…')
    try {
      const parameters = new URLSearchParams({ longitude: String(longitude), latitude: String(latitude), fuente: 'cabecera' })
      const response = await fetch(`/api/terrain/catchment?${parameters}`, { method: 'POST', body: new FormData() })
      const body = await response.json()
      if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : `Código ${response.status}`)
      setCatchment(body as Catchment)
      onCatchment(body as Catchment)
      setLayers((current) => ({ ...current, cuenca: true }))
      setCatchmentState('')
    } catch (reason) { setCatchmentState(`No se pudo delimitar: ${(reason as Error).message}`) }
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
        <button type="button" className={view2d ? 'active' : ''} aria-pressed={view2d} onClick={() => { setWalk(false); setView2d(true) }} title="Vista cenital"><SquareDashed size={15} />2D</button>
      </div>
      <div className="city-segment">
        <button type="button" className={!walk ? 'active' : ''} aria-pressed={!walk} onClick={() => setWalk(false)} title="Navegación aérea"><Mountain size={15} />Aérea</button>
        <button type="button" className={walk ? 'active' : ''} aria-pressed={walk} onClick={() => { setView2d(false); setWalk(true) }} title="Recorrido a nivel de calle (W A S D, arrastre para mirar)"><Footprints size={15} />Peatón</button>
      </div>
      <div className="city-segment" aria-label="Herramienta">
        <button type="button" className={tool === 'consulta' ? 'active' : ''} aria-pressed={tool === 'consulta'} onClick={() => setTool('consulta')} title="Consultar edificaciones y terreno"><MousePointerClick size={15} /></button>
        <button type="button" className={tool === 'distancia' ? 'active' : ''} aria-pressed={tool === 'distancia'} onClick={() => setTool('distancia')} title="Medir distancia"><Ruler size={15} /></button>
        <button type="button" className={tool === 'area' ? 'active' : ''} aria-pressed={tool === 'area'} onClick={() => setTool('area')} title="Medir área"><SquareDashed size={15} /></button>
        <button type="button" className={tool === 'perfil' ? 'active' : ''} aria-pressed={tool === 'perfil'} onClick={() => setTool('perfil')} title="Perfil longitudinal o transversal"><Spline size={15} /></button>
      </div>
      <select aria-label="Vista predefinida" value={view} onChange={(event) => { const next = event.target.value as keyof typeof VIEWS; setView(next); setWalk(false); engine.current?.flyTo(next) }}>
        {(Object.keys(VIEWS) as (keyof typeof VIEWS)[]).map((key) => <option key={key} value={key}>{VIEWS[key].label}</option>)}
      </select>
      <button type="button" className="city-icon" onClick={() => engine.current?.flyTo(view)} title="Volver a la vista seleccionada"><Crosshair size={16} /></button>
      <button type="button" className={`city-icon ${layersOpen ? 'active' : ''}`} onClick={() => setLayersOpen(!layersOpen)} aria-expanded={layersOpen} title="Capas"><Layers size={16} /></button>
      <button type="button" className="city-icon" onClick={() => host.current?.parentElement?.requestFullscreen?.()} title="Pantalla completa"><Maximize2 size={16} /></button>
    </div>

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
          <li><i style={{ background: '#1452b8' }} />Cuerpos de agua y cauces IGAC</li><li><i className="line" style={{ background: '#ff7a1a' }} />Cuenca delimitada</li></ul>
          <p>Red D8 de área contribuyente topográfica sobre el DTM acondicionado. No es un modelo hidráulico ni muestra inundación.</p></>}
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
            <input type="number" min={1} max={80} step={0.5} value={overrides[selection.building!] ?? defaultHeight} onChange={(event) => {
              const value = Number(event.target.value)
              if (Number.isFinite(value) && value > 0) setOverrides({ ...overrides, [selection.building!]: value })
            }} aria-label="Altura asignada" /> m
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
      </div>
      {catchmentState && <p className="city-note">{catchmentState}</p>}
      {catchment && <p className="city-note">Cuenca D8 sobre el DTM de 4 m: {catchment.area_km2 >= 0.01 ? `${decimals.format(catchment.area_km2 * 100)} ha` : `${numbers.format(catchment.area_km2 * 1e6)} m²`} · salida ajustada {numbers.format(catchment.outlet.snap_distance_m)} m{catchment.touches_dem_edge ? ' · toca el borde del DTM: área incompleta' : ''}.{catchment.area_km2 < 0.01 ? ' Para una cuenca de mayor tamaño, haga clic sobre la red D8 (modo Hidrológico).' : ''}</p>}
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
    {walk && <div className="city-walk-hint">Peatón: W A S D o flechas para caminar · Mayús para correr · arrastre para mirar · ojo a 1,7 m</div>}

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
