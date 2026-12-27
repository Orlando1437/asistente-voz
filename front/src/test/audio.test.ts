import { describe, expect, it } from 'vitest'
import fuente from '../../public/captura-worklet.js?raw'
import { crearDetector } from '@/lib/audio/silencio'

type Salida = { pcm?: ArrayBuffer; rms?: number; fin?: boolean }
type Procesador = {
  port: { onmessage: (e: { data: string }) => void }
  process: (entradas: Float32Array[][]) => boolean
}

/** Ejecuta el mismo archivo que carga el navegador, con un AudioWorkletGlobalScope de mentira. */
function cargar(frecuencia: number) {
  const salidas: Salida[] = []
  let Clase!: new () => Procesador
  class Base {
    port = { onmessage: null, postMessage: (m: Salida) => void salidas.push(m) }
  }
  new Function('AudioWorkletProcessor', 'registerProcessor', 'sampleRate', fuente)(
    Base,
    (_nombre: string, c: new () => Procesador) => (Clase = c),
    frecuencia,
  )
  return { procesador: new Clase(), salidas }
}

function pasar(frecuencia: number, hz: number, segundos: number, bloque = 128, canales = 1) {
  const { procesador, salidas } = cargar(frecuencia)
  const total = Math.round(frecuencia * segundos)
  for (let i = 0; i < total; i += bloque) {
    const trozo = new Float32Array(Math.min(bloque, total - i)).map(
      (_, j) => 0.5 * Math.sin((2 * Math.PI * hz * (i + j)) / frecuencia),
    )
    procesador.process([Array.from({ length: canales }, () => trozo)])
  }
  procesador.port.onmessage({ data: 'fin' })
  const trozos = salidas.filter((s) => s.pcm)
  const pcm = trozos.flatMap((s) => Array.from(new Int16Array(s.pcm!)))
  return { pcm, trozos, salidas }
}

const rms = (pcm: number[]) => Math.sqrt(pcm.reduce((s, v) => s + (v / 32768) ** 2, 0) / pcm.length)

describe('captura a 16 kHz PCM16 mono', () => {
  it.each([48000, 44100, 16000])('desde %i Hz entrega trozos de 100 ms y conserva la voz', (frecuencia) => {
    const { pcm, trozos, salidas } = pasar(frecuencia, 440, 1)
    expect(Math.abs(pcm.length - 16000)).toBeLessThan(40)
    expect(new Int16Array(trozos[0].pcm!)).toHaveLength(1600)
    expect(salidas.at(-1)).toEqual({ fin: true })
    expect(rms(pcm.slice(200, -200))).toBeCloseTo(0.5 / Math.SQRT2, 2)
    // Cruces por cero: la frecuencia sigue siendo 440 Hz.
    const cruces = pcm.filter((v, i) => i > 0 && v >= 0 && pcm[i - 1] < 0).length
    expect(Math.abs(cruces - 440)).toBeLessThanOrEqual(2)
  })

  it('atenúa lo que está sobre 8 kHz para que no se doble sobre la voz', () => {
    expect(rms(pasar(48000, 12000, 0.5).pcm.slice(200))).toBeLessThan(0.01)
  })

  it('el resultado no depende del tamaño de los bloques y mezcla estéreo a mono', () => {
    const a = pasar(44100, 300, 0.3, 128).pcm
    const b = pasar(44100, 300, 0.3, 977, 2).pcm
    expect(b).toEqual(a)
  })

  it('recorta sin desbordar', () => {
    const { procesador, salidas } = cargar(16000)
    procesador.process([[new Float32Array(1600).fill(3)]])
    procesador.process([[new Float32Array(1600).fill(-3)]])
    const valores = salidas.map((s) => new Int16Array(s.pcm!)[0])
    expect(valores).toEqual([32767, -32768])
  })
})

describe('detección de silencio', () => {
  const alimentar = (d: ReturnType<typeof crearDetector>, veces: number, nivel: number) =>
    Array.from({ length: veces }, () => d.alimentar(nivel, 100))

  it('termina a los 800 ms de silencio, no antes', () => {
    const d = crearDetector()
    expect(alimentar(d, 20, 0.001)).not.toContain('fin')
    expect(alimentar(d, 3, 0.1)[0]).toBe('voz')
    expect(alimentar(d, 7, 0.001)).not.toContain('fin')
    expect(d.alimentar(0.001, 100)).toBe('fin')
  })

  it('una pausa corta no corta la frase', () => {
    const d = crearDetector()
    alimentar(d, 3, 0.1)
    alimentar(d, 6, 0.001)
    alimentar(d, 1, 0.1)
    expect(alimentar(d, 7, 0.001)).not.toContain('fin')
  })

  it('sube el umbral con ruido de fondo', () => {
    const d = crearDetector()
    alimentar(d, 30, 0.012)
    expect(d.alimentar(0.025, 100)).toBe('espera')
    expect(d.alimentar(0.2, 100)).toBe('voz')
  })

  it('para interrumpir pide voz sostenida', () => {
    const d = crearDetector({ umbral: 0.06, sostenidoMs: 300 })
    expect(alimentar(d, 2, 0.2)).toEqual(['espera', 'espera'])
    expect(d.alimentar(0.2, 100)).toBe('voz')
  })
})
