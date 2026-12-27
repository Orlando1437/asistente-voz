import type { ConversacionDetalle, ResumenConversacion, Salud } from '@/types'

export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8008').replace(/\/+$/, '')
export const WS_URL = `${API_URL.replace(/^http/, 'ws')}/ws/conversacion`

/** Error de la API con el formato RFC 9457 (title + detail + code). */
export class ApiError extends Error {
  readonly titulo: string
  readonly detalle: string
  readonly codigo: string | null

  constructor(titulo: string, detalle: string, codigo: string | null = null) {
    super(`${titulo}: ${detalle}`)
    this.name = 'ApiError'
    this.titulo = titulo
    this.detalle = detalle
    this.codigo = codigo
  }
}

export function comoApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  return new ApiError('Algo salió mal', error instanceof Error ? error.message : String(error))
}

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  let respuesta: Response
  try {
    respuesta = await fetch(`${API_URL}${ruta}`, {
      ...init,
      headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
    })
  } catch {
    throw new ApiError('Sin conexión con el servidor', `Comprueba que la API esté encendida en ${API_URL}.`)
  }
  const cuerpo = (await respuesta.json().catch(() => null)) as Record<string, unknown> | null
  const texto = (valor: unknown) => (typeof valor === 'string' && valor ? valor : null)
  if (!respuesta.ok) {
    throw new ApiError(
      texto(cuerpo?.title) ?? `Error ${respuesta.status}`,
      texto(cuerpo?.detail) ?? 'El servidor no pudo completar la solicitud.',
      texto(cuerpo?.code),
    )
  }
  if (cuerpo === null) {
    // PATCH puede responder sin cuerpo; las lecturas no.
    if (init?.method === 'PATCH') return undefined as T
    throw new ApiError('Respuesta no válida', 'El servidor respondió con un formato inesperado.')
  }
  return cuerpo as T
}

export const api = {
  salud: (signal?: AbortSignal) => pedir<Salud>('/health', { signal }),
  conversaciones: (signal?: AbortSignal) =>
    pedir<ResumenConversacion[]>('/api/conversaciones?limite=20', { signal }),
  conversacion: (id: number) => pedir<ConversacionDetalle>(`/api/conversaciones/${id}`),
  anular: (id: number) =>
    pedir<unknown>(`/api/conversaciones/${id}/estado`, {
      method: 'PATCH',
      body: JSON.stringify({ estado: 'ANULADA' }),
    }),
}
