/** Micrófono → AudioWorklet → trozos PCM16 de 16 kHz. */
export type Trozo = { pcm: ArrayBuffer; rms: number }

export type Captura = {
  /** Entrega lo que quede en el worklet y apaga el micrófono. */
  terminar: () => Promise<void>
  /** Apaga el micrófono sin entregar nada más. */
  cerrar: () => void
}

export class ErrorMicrofono extends Error {
  readonly titulo: string
  readonly ayuda: string
  constructor(titulo: string, ayuda: string) {
    super(titulo)
    this.titulo = titulo
    this.ayuda = ayuda
  }
}

function comoErrorMicrofono(error: unknown): ErrorMicrofono {
  if (error instanceof ErrorMicrofono) return error
  const nombre = error instanceof Error || error instanceof DOMException ? error.name : ''
  if (nombre === 'NotAllowedError' || nombre === 'SecurityError') {
    return new ErrorMicrofono(
      'El micrófono está bloqueado',
      'Toca el icono que está a la izquierda de la dirección, permite el micrófono y vuelve a intentarlo. Mientras tanto puedes escribir.',
    )
  }
  if (nombre === 'NotFoundError' || nombre === 'OverconstrainedError') {
    return new ErrorMicrofono(
      'No encontré ningún micrófono',
      'Conecta uno o revísalo en los ajustes de sonido del sistema. Mientras tanto puedes escribir.',
    )
  }
  return new ErrorMicrofono(
    'No pude abrir el micrófono',
    'Puede que otra aplicación lo esté usando. Ciérrala y vuelve a intentarlo, o escribe tu pregunta.',
  )
}

let contexto: AudioContext | null = null
let modulo: Promise<void> | null = null

export async function abrirMicrofono(alTrozo: (trozo: Trozo) => void): Promise<Captura> {
  if (!navigator.mediaDevices?.getUserMedia || typeof AudioWorkletNode === 'undefined') {
    throw new ErrorMicrofono(
      'Aquí no se puede usar el micrófono',
      'El navegador solo lo permite en http://localhost o en una página segura (https). Puedes escribir tu pregunta.',
    )
  }
  let flujo: MediaStream | null = null
  try {
    flujo = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    })
    if (!contexto || contexto.state === 'closed') {
      contexto = new AudioContext()
      modulo = null
    }
    const ctx = contexto
    await ctx.resume()
    modulo ??= ctx.audioWorklet.addModule('/captura-worklet.js').catch((e: unknown) => {
      modulo = null
      throw e
    })
    await modulo

    const fuente = ctx.createMediaStreamSource(flujo)
    const nodo = new AudioWorkletNode(ctx, 'captura-voz', { numberOfOutputs: 0 })
    const pistas = flujo
    let alVaciar: (() => void) | null = null
    let cerrado = false
    const cerrar = () => {
      if (cerrado) return
      cerrado = true
      nodo.port.onmessage = null
      fuente.disconnect()
      nodo.disconnect()
      pistas.getTracks().forEach((p) => p.stop())
    }
    nodo.port.onmessage = ({ data }: MessageEvent<Trozo | { fin: true }>) => {
      if ('fin' in data) alVaciar?.()
      else alTrozo(data)
    }
    fuente.connect(nodo)

    return {
      cerrar,
      terminar: () =>
        new Promise<void>((resolver) => {
          if (cerrado) return resolver()
          const listo = () => {
            clearTimeout(limite)
            cerrar()
            resolver()
          }
          const limite = setTimeout(listo, 250)
          alVaciar = listo
          nodo.port.postMessage('fin')
        }),
    }
  } catch (error) {
    flujo?.getTracks().forEach((p) => p.stop())
    throw comoErrorMicrofono(error)
  }
}
