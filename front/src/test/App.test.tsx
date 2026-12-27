import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '@/App'
import { FuenteFalsa, getUserMedia, hablar, instalar, pistas, SocketFalso } from './simulados'

const METRICAS = { stt_ms: 420, llm_primer_token_ms: 600, primer_audio_ms: 1800, total_ms: 4200, segundos_audio: 2 }

async function abrirPantalla() {
  render(<App />)
  await SocketFalso.ultimo.conectar()
  return SocketFalso.ultimo
}

const boton = () => screen.getByRole('button', { name: /Mantén presionado para hablar|Grabando|Apagar manos libres/ })
const estadoVisible = () => screen.getAllByRole('status').map((e) => e.textContent).join(' | ')

async function presionar() {
  await act(async () => void fireEvent.pointerDown(boton(), { button: 0, pointerId: 1 }))
}
async function soltar() {
  await act(async () => void fireEvent.pointerUp(boton(), { pointerId: 1 }))
}

describe('turno por voz', () => {
  beforeEach(() => void instalar())

  it('abre la conversación con `inicio` como primer mensaje', async () => {
    const ws = await abrirPantalla()
    expect(ws.url).toBe('ws://localhost:8008/ws/conversacion')
    expect(ws.binaryType).toBe('arraybuffer')
    expect(ws.mensajes[0]).toEqual({ tipo: 'inicio', conversacion_id: null })
  })

  it('graba mientras se mantiene, muestra cada estado y reproduce las frases sin huecos', async () => {
    const ws = await abrirPantalla()
    await presionar()
    expect(estadoVisible()).toContain('Escuchando')
    await hablar(8)
    expect(screen.getByTestId('nivel').dataset.nivel).not.toBe('0.00')
    expect(ws.audios).toHaveLength(8)
    await soltar()
    await waitFor(() => expect(ws.mensajes.at(-1)).toEqual({ tipo: 'fin_audio' }))
    expect(pistas.detenidas).toBe(1)
    expect(estadoVisible()).toContain('Transcribiendo')

    await ws.recibir({ tipo: 'transcripcion', texto: '¿cuánto venderemos?', ms: 420 })
    expect(screen.getByText('¿cuánto venderemos?')).toBeTruthy()
    expect(estadoVisible()).toContain('Pensando')

    await ws.recibir({ tipo: 'herramienta', nombre: 'consultar_pronostico', argumentos: { semanas: 4 } })
    expect(estadoVisible()).toContain('Consultando el pronóstico de ventas')
    await ws.recibir({ tipo: 'herramienta_fin', nombre: 'consultar_pronostico', ms: 180, ok: true, resumen: 'Teclado K5: 2944 unidades' })
    expect(screen.getByRole('list', { name: 'Consultas realizadas' }).textContent).toContain('2944 unidades · 180 ms')

    await ws.recibir({ tipo: 'frase', indice: 0, texto: 'Unas 2944 unidades.' }, new ArrayBuffer(8))
    await ws.recibir({ tipo: 'frase', indice: 1, texto: 'En cuatro semanas.' }, new ArrayBuffer(8))
    await waitFor(() => expect(FuenteFalsa.todas).toHaveLength(2))
    expect(FuenteFalsa.todas.map((f) => f.inicio)).toEqual([0, 2])
    expect(estadoVisible()).toContain('Hablando')
    expect(screen.getByText('Unas 2944 unidades. En cuatro semanas.')).toBeTruthy()

    await ws.recibir({ tipo: 'respuesta', texto: 'Unas 2944 unidades en cuatro semanas.', turno_id: 40, metricas: METRICAS })
    expect(screen.getByText('Unas 2944 unidades en cuatro semanas.')).toBeTruthy()
    expect(screen.getByText(/Primera palabra en 1,8 s · total 4,2 s/)).toBeTruthy()
    await act(async () => FuenteFalsa.todas.forEach((f) => f.onended?.()))
    expect(estadoVisible()).toContain('Mantén presionado')
  })

  it('un toque muy corto no envía nada', async () => {
    const ws = await abrirPantalla()
    await presionar()
    await hablar(1)
    await soltar()
    await screen.findByText(/Fue muy corto/)
    expect(ws.audios).toHaveLength(0)
    expect(ws.mensajes).toHaveLength(1)
  })

  it('la barra espaciadora también graba, pero no dentro del campo de texto', async () => {
    const ws = await abrirPantalla()
    fireEvent.keyDown(screen.getByRole('textbox'), { code: 'Space' })
    expect(getUserMedia).not.toHaveBeenCalled()
    await act(async () => void fireEvent.keyDown(document.body, { code: 'Space' }))
    await hablar(5)
    await act(async () => void fireEvent.keyUp(document.body, { code: 'Space' }))
    await waitFor(() => expect(ws.mensajes.at(-1)).toEqual({ tipo: 'fin_audio' }))
  })

  it('avisa al acercarse a 30 s y envía solo al llegar', async () => {
    const ws = await abrirPantalla()
    await presionar()
    await hablar(260)
    expect(estadoVisible()).toContain('quedan 4 s')
    await hablar(60)
    await waitFor(() => expect(ws.mensajes.at(-1)).toEqual({ tipo: 'fin_audio' }))
    expect(ws.audios).toHaveLength(300)
    expect(screen.getByText(/límite de 30 segundos/)).toBeTruthy()
  })

  it('AUDIO_SIN_VOZ quita la burbuja y pide repetir', async () => {
    const ws = await abrirPantalla()
    await presionar()
    await hablar(5)
    await soltar()
    await waitFor(() => expect(ws.mensajes.at(-1)).toEqual({ tipo: 'fin_audio' }))
    await ws.recibir({ tipo: 'transcripcion', texto: '', ms: 100 }, { tipo: 'error', code: 'AUDIO_SIN_VOZ', detail: '' })
    expect(screen.getByText(/No te escuché, intenta de nuevo/)).toBeTruthy()
    expect(screen.queryByRole('list', { name: 'Conversación' })).toBeNull()
  })

  it.each([
    ['NotAllowedError', 'El micrófono está bloqueado'],
    ['NotFoundError', 'No encontré ningún micrófono'],
    ['NotReadableError', 'No pude abrir el micrófono'],
  ])('explica el fallo del micrófono: %s', async (nombre, titulo) => {
    await abrirPantalla()
    getUserMedia.mockRejectedValue(new DOMException('', nombre))
    await presionar()
    expect((await screen.findByRole('alert')).textContent).toContain(titulo)
  })
})

describe('interrupción', () => {
  beforeEach(() => void instalar())

  async function hastaHablando() {
    const ws = await abrirPantalla()
    await userEvent.type(screen.getByRole('textbox'), 'hola{Enter}')
    await ws.recibir({ tipo: 'frase', indice: 0, texto: 'Primera frase.' }, new ArrayBuffer(8))
    await waitFor(() => expect(FuenteFalsa.todas).toHaveLength(1))
    return ws
  }

  it('«Detener» manda `cancelar`, corta el audio e ignora lo que quedaba del turno', async () => {
    const ws = await hastaHablando()
    await userEvent.click(screen.getByRole('button', { name: 'Detener' }))
    expect(ws.mensajes.at(-1)).toEqual({ tipo: 'cancelar' })
    expect(FuenteFalsa.todas[0].detenida).toBe(true)
    expect(screen.queryByRole('button', { name: 'Detener' })).toBeNull()
    await ws.recibir({ tipo: 'frase', indice: 1, texto: 'Frase tardía.' }, new ArrayBuffer(8), { tipo: 'cancelado' })
    expect(screen.queryByText(/Frase tardía/)).toBeNull()
    expect(FuenteFalsa.todas).toHaveLength(1)
    expect(screen.getByText('Respuesta detenida')).toBeTruthy()

    await userEvent.type(screen.getByRole('textbox'), 'otra{Enter}')
    await ws.recibir({ tipo: 'frase', indice: 0, texto: 'Turno nuevo.' })
    expect(screen.getByText('Turno nuevo.')).toBeTruthy()
  })

  it('Escape también detiene', async () => {
    const ws = await hastaHablando()
    await userEvent.keyboard('{Escape}')
    expect(ws.mensajes.at(-1)).toEqual({ tipo: 'cancelar' })
    expect(FuenteFalsa.todas[0].detenida).toBe(true)
  })

  it('volver a hablar interrumpe antes de enviar el audio nuevo', async () => {
    const ws = await hastaHablando()
    await presionar()
    expect(FuenteFalsa.todas[0].detenida).toBe(true)
    await hablar(4)
    const i = ws.enviado.findIndex((d) => typeof d === 'string' && d.includes('cancelar'))
    expect(i).toBeGreaterThan(-1)
    expect(i).toBeLessThan(ws.enviado.findIndex((d) => typeof d !== 'string'))
  })

  it('en manos libres, hablar encima corta la respuesta', async () => {
    const ws = await abrirPantalla()
    await userEvent.click(screen.getByRole('switch', { name: 'Manos libres' }))
    await userEvent.type(screen.getByRole('textbox'), 'hola{Enter}')
    await ws.recibir({ tipo: 'frase', indice: 0, texto: 'Respuesta larga.' }, new ArrayBuffer(8))
    await waitFor(() => expect(FuenteFalsa.todas).toHaveLength(1))
    await hablar(2, 0.3)
    expect(FuenteFalsa.todas[0].detenida).toBe(false)
    await hablar(1, 0.3)
    expect(FuenteFalsa.todas[0].detenida).toBe(true)
    expect(ws.mensajes.at(-1)).toEqual({ tipo: 'cancelar' })
    expect(ws.audios.length).toBeGreaterThanOrEqual(3)
  })
})

describe('manos libres', () => {
  beforeEach(() => void instalar())

  it('envía al detectar 800 ms de silencio y vuelve a escuchar', async () => {
    const ws = await abrirPantalla()
    await userEvent.click(screen.getByRole('switch', { name: 'Manos libres' }))
    await hablar(10, 0.002)
    expect(ws.audios).toHaveLength(0)
    await hablar(6, 0.2)
    await hablar(7, 0.002)
    expect(ws.mensajes.at(-1)).not.toEqual({ tipo: 'fin_audio' })
    await hablar(1, 0.002)
    expect(ws.mensajes.at(-1)).toEqual({ tipo: 'fin_audio' })
    await ws.recibir(
      { tipo: 'transcripcion', texto: 'hola', ms: 1 },
      { tipo: 'respuesta', texto: 'Hola.', turno_id: 1, metricas: METRICAS },
    )
    expect(estadoVisible()).toContain('habla cuando quieras')
    expect(pistas.detenidas).toBe(0)
    await userEvent.click(screen.getByRole('switch', { name: 'Manos libres' }))
    expect(pistas.detenidas).toBe(1)
  })
})

describe('texto, errores y conexión', () => {
  it('pregunta escrita: envía `texto` y muestra la respuesta', async () => {
    instalar()
    const ws = await abrirPantalla()
    await userEvent.type(screen.getByRole('textbox'), '  ventas de hoy  {Enter}')
    expect(ws.mensajes.at(-1)).toEqual({ tipo: 'texto', texto: 'ventas de hoy' })
    await ws.recibir({ tipo: 'error', code: 'OLLAMA_NO_DISPONIBLE', detail: '' })
    expect(screen.getByRole('alert').textContent).toContain('El modelo de lenguaje no responde')
    expect(screen.getByText('No se completó la respuesta')).toBeTruthy()
  })

  it('reintenta con la misma conversación cuando se corta', async () => {
    instalar()
    const ws = await abrirPantalla()
    vi.useFakeTimers()
    await ws.cortar()
    expect(screen.getByRole('alert').textContent).toContain('No hay conexión')
    await act(async () => void vi.advanceTimersByTime(1000))
    vi.useRealTimers()
    expect(SocketFalso.todos).toHaveLength(2)
    await SocketFalso.ultimo.conectar()
    expect(SocketFalso.ultimo.mensajes[0]).toEqual({ tipo: 'inicio', conversacion_id: 12 })
    expect(screen.queryByText(/No hay conexión/)).toBeNull()
  })

  it('avisa con suavidad si una herramienta está caída', async () => {
    instalar({
      salud: { status: 'degradado', componentes: { stt: 'ok', tts: 'ok', ollama: 'ok', pronostico: 'caido', datos: 'ok' } },
    })
    await abrirPantalla()
    expect(await screen.findByText(/pronóstico de ventas no está disponible/)).toBeTruthy()
  })

  it('retoma una conversación del historial y permite quitarla', async () => {
    const fetchFalso = instalar({
      conversaciones: [
        { id: 7, titulo: 'Teclados', creado_en: '2026-12-01T10:00:00Z', turnos: 1 },
        { id: 12, titulo: 'Vacía', creado_en: '2026-12-01T10:00:00Z', turnos: 0 },
      ],
      detalle: {
        id: 7,
        titulo: 'Teclados',
        creado_en: '2026-12-01T10:00:00Z',
        turnos: [
          { id: 3, texto_usuario: '¿Y teclados?', origen: 'voz', texto_respuesta: 'Bien.', herramientas: [], metricas: METRICAS, creado_en: '2026-12-01T10:00:00Z' },
        ],
      },
    })
    await abrirPantalla()
    const lista = screen.getByRole('navigation', { name: 'Historial de conversaciones' })
    expect(within(lista).queryByText('Vacía')).toBeNull()
    await userEvent.click(await within(lista).findByRole('button', { name: /^Teclados/ }))
    await screen.findByText('¿Y teclados?')
    await SocketFalso.ultimo.conectar(7)
    expect(SocketFalso.ultimo.mensajes[0]).toEqual({ tipo: 'inicio', conversacion_id: 7 })

    await userEvent.click(within(lista).getByRole('button', { name: 'Quitar del historial: Teclados' }))
    await userEvent.click(screen.getByRole('button', { name: 'Quitar' }))
    await waitFor(() => expect(screen.queryByText('¿Y teclados?')).toBeNull())
    const patch = fetchFalso.mock.calls.find(([, i]) => i?.method === 'PATCH')!
    expect(patch[0]).toContain('/api/conversaciones/7/estado')
    expect(patch[1]?.body).toBe('{"estado":"ANULADA"}')
  })
})
