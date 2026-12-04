import { useEffect, useState } from 'react'
import { GitCommitHorizontal } from 'lucide-react'

export interface VersionInfo {
  aplicacion: string
  version: string
  commit: string | null
  built_at: string | null
  platform: string
  motor_cientifico: { estado: string; modulos: Record<string, { descripcion: string; disponible: boolean }>; hidraulica_2d: boolean }
}

export function useVersion() {
  const [version, setVersion] = useState<VersionInfo | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/version', { signal: controller.signal }).then((response) => response.ok ? response.json() : null)
      .then((value) => value && setVersion(value)).catch(() => {})
    return () => controller.abort()
  }, [])
  return version
}

/** Indicador de versión: commit, fecha de compilación, plataforma y estado del motor científico. */
export function VersionBadge({ version }: { version: VersionInfo | null }) {
  if (!version) return null
  const modules = Object.entries(version.motor_cientifico.modulos)
    .map(([name, item]) => `${item.disponible ? '✓' : '✗'} ${name}: ${item.descripcion}`).join('\n')
  const title = [
    `${version.aplicacion} ${version.version}`,
    `Commit: ${version.commit ?? 'no informado'}`,
    `Compilación: ${version.built_at ?? 'no informada'}`,
    `Plataforma: ${version.platform}`,
    `Motor científico: ${version.motor_cientifico.estado}`,
    modules,
  ].join('\n')
  return <span className="version-badge" title={title} aria-label={title.replace(/\n/g, '. ')}>
    <GitCommitHorizontal size={14} />v{version.version} · {version.commit ? version.commit.slice(0, 7) : 'local'} · {version.platform}
  </span>
}
