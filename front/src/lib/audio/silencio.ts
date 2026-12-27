/** Detección de voz por energía (RMS de cada trozo) con umbral adaptado al ruido de fondo. */
export type EventoVoz = 'espera' | 'voz' | 'habla' | 'fin'

export const SILENCIO_MS = 800
export const UMBRAL_MINIMO = 0.015

export function crearDetector({ silencioMs = SILENCIO_MS, umbral = UMBRAL_MINIMO, sostenidoMs = 100 } = {}) {
  let ruido = 0
  let conVoz = 0
  let callado = 0
  let hablando = false

  return {
    /** `voz`: acaba de empezar a hablar. `fin`: lleva `silencioMs` callado después de hablar. */
    alimentar(rms: number, ms: number): EventoVoz {
      const corte = Math.max(umbral, Math.min(ruido * 3, 0.12))
      const suena = rms >= corte
      if (!hablando) {
        if (!suena) {
          conVoz = 0
          ruido = ruido ? ruido * 0.9 + rms * 0.1 : rms
          return 'espera'
        }
        conVoz += ms
        if (conVoz < sostenidoMs) return 'espera'
        hablando = true
        callado = 0
        return 'voz'
      }
      callado = suena ? 0 : callado + ms
      if (callado < silencioMs) return 'habla'
      hablando = false
      conVoz = 0
      return 'fin'
    },
    reiniciar() {
      conVoz = 0
      callado = 0
      hablando = false
    },
  }
}
