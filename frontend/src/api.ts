export async function api<T>(path: string, payload?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method: payload === undefined ? 'GET' : 'POST',
    body: payload instanceof FormData ? payload : payload === undefined ? undefined : JSON.stringify(payload),
    headers: payload === undefined || payload instanceof FormData ? {} : { 'Content-Type': 'application/json' },
    signal,
  })
  if (!response.ok) {
    let message = `El servidor respondió con el código ${response.status}.`
    try {
      const { detail } = await response.json()
      if (typeof detail === 'string') message = detail
      if (Array.isArray(detail)) message = detail.map((error) => error.msg).join('. ')
    } catch {
      // Keep the HTTP status when the response does not contain JSON.
    }
    throw new Error(message)
  }
  return response.json() as Promise<T>
}

export async function download(path: string, filename: string, payload?: unknown) {
  const response = await fetch(path, {
    method: payload === undefined ? 'GET' : 'POST',
    body: payload instanceof FormData ? payload : payload === undefined ? undefined : JSON.stringify(payload),
    headers: payload === undefined || payload instanceof FormData ? {} : { 'Content-Type': 'application/json' },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'El servidor no pudo generar el archivo.')
  }
  saveLocal(await response.blob(), filename)
}

export function saveLocal(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const format = (value: number | null | undefined, digits = 1) =>
  typeof value === 'number' && Number.isFinite(value)
    ? new Intl.NumberFormat('es-CO', { maximumFractionDigits: digits }).format(value)
    : '—'
