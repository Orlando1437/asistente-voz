/** Servidor WebSocket, micrófono, Web Audio y REST simulados. */
import { act } from '@testing-library/react'
import { vi } from 'vitest'
import type { MensajeServidor, Salud } from '@/types'

export class SocketFalso {
  static todos: SocketFalso[] = []
  static get ultimo() {
    return SocketFalso.todos.at(-1)!
  }
  readyState = 0
  binaryType = 'blob'
  enviado: (string | ArrayBuffer)[] = []
  onopen: (() => void) | null = null
  onclose: (() => void) | null = null
  onerror: (() => void) | null = null
  onmessage: ((e: { data: unknown }) => void) | null = null
  url: string
  constructor(url: string) {
    this.url = url
    SocketFalso.todos.push(this)
  }
  send(dato: string | ArrayBuffer) {
    this.enviado.push(dato)
  }
  close() {
    this.readyState = 3
  }
  /** Mensajes JSON enviados por la pantalla. */
  get mensajes() {
    return this.enviado.filter((d): d is string => typeof d === 'string').map((d) => JSON.parse(d))
  }
  get audios() {
    return this.enviado.filter((d): d is ArrayBuffer => typeof d !== 'string')
  }
  /** Abre y contesta `listo`. */
  async conectar(conversacionId = 12) {
    await act(async () => {
      this.readyState = 1
      this.onopen?.()
      this.onmessage?.({ data: JSON.stringify({ tipo: 'listo', conversacion_id: conversacionId }) })
    })
  }
  async recibir(...mensajes: (MensajeServidor | ArrayBuffer)[]) {
    await act(async () => {
      for (const m of mensajes) this.onmessage?.({ data: m instanceof ArrayBuffer ? m : JSON.stringify(m) })
    })
  }
  async cortar() {
    await act(async () => {
      this.readyState = 3
      this.onclose?.()
    })
  }
}

export class FuenteFalsa {
  static todas: FuenteFalsa[] = []
  buffer: { duration: number } | null = null
  onended: (() => void) | null = null
  inicio: number | null = null
  detenida = false
  connect() {}
  disconnect() {}
  start(cuando: number) {
    this.inicio = cuando
    FuenteFalsa.todas.push(this)
  }
  stop() {
    this.detenida = true
  }
}

class ContextoFalso {
  state = 'running'
  currentTime = 0
  destination = {}
  audioWorklet = { addModule: vi.fn(async () => {}) }
  resume = async () => {}
  decodeAudioData = async () => ({ duration: 2 })
  createBufferSource = () => new FuenteFalsa()
  createMediaStreamSource = () => ({ connect() {}, disconnect() {} })
}

export class WorkletFalso {
  static ultimo: WorkletFalso
  port = {
    onmessage: null as ((e: { data: unknown }) => void) | null,
    postMessage: (dato: unknown) => {
      if (dato === 'fin') queueMicrotask(() => this.port.onmessage?.({ data: { fin: true } }))
    },
  }
  constructor() {
    WorkletFalso.ultimo = this
  }
  disconnect() {}
}

/** El micrófono entrega `veces` trozos de 100 ms con esa energía. */
export async function hablar(veces: number, rms = 0.2) {
  await act(async () => {
    for (let i = 0; i < veces; i++) {
      WorkletFalso.ultimo.port.onmessage?.({ data: { pcm: new ArrayBuffer(3200), rms } })
    }
  })
}

export const pistas = { detenidas: 0 }
export const getUserMedia = vi.fn()

export const SALUD_OK: Salud = {
  status: 'ok',
  componentes: { stt: 'ok', tts: 'ok', ollama: 'ok', pronostico: 'ok', datos: 'ok' },
}

export function instalar(rest: { salud?: Salud; conversaciones?: unknown; detalle?: unknown } = {}) {
  SocketFalso.todos = []
  FuenteFalsa.todas = []
  pistas.detenidas = 0
  getUserMedia.mockReset().mockImplementation(async () => ({
    getTracks: () => [{ stop: () => void pistas.detenidas++ }],
  }))
  vi.stubGlobal('WebSocket', SocketFalso)
  vi.stubGlobal('AudioContext', ContextoFalso)
  vi.stubGlobal('AudioWorkletNode', WorkletFalso)
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia } })
  const fetchFalso = vi.fn(async (url: string, init?: RequestInit) => {
    const cuerpo = url.includes('/health')
      ? (rest.salud ?? SALUD_OK)
      : init?.method === 'PATCH'
        ? {}
        : /conversaciones\/\d+$/.test(url)
          ? rest.detalle
          : (rest.conversaciones ?? [])
    return new Response(JSON.stringify(cuerpo), { status: 200 })
  })
  vi.stubGlobal('fetch', fetchFalso)
  return fetchFalso
}
