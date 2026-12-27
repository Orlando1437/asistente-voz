/** Cola de WAV (uno por frase) programada sobre el reloj de Web Audio: sin cortes entre frases. */
export function crearReproductor(alCambiar: (sonando: boolean) => void) {
  let contexto: AudioContext | null = null
  const fuentes = new Set<AudioBufferSourceNode>()
  let generacion = 0
  let fin = 0
  let pendientes = 0
  let cola: Promise<unknown> = Promise.resolve()

  const obtener = () => {
    if (!contexto || contexto.state === 'closed') contexto = new AudioContext()
    return contexto
  }
  const avisar = () => alCambiar(pendientes > 0 || fuentes.size > 0)

  return {
    /** Llamar desde un gesto del usuario: los navegadores no dejan sonar audio sin él. */
    desbloquear() {
      if (typeof AudioContext === 'undefined') return
      void obtener().resume()
    },
    encolar(wav: ArrayBuffer) {
      if (typeof AudioContext === 'undefined') return
      const mia = generacion
      pendientes++
      avisar()
      cola = cola.then(async () => {
        if (mia !== generacion) return
        try {
          const ctx = obtener()
          const buffer = await ctx.decodeAudioData(wav)
          if (mia !== generacion) return
          const fuente = ctx.createBufferSource()
          fuente.buffer = buffer
          fuente.connect(ctx.destination)
          const inicio = Math.max(ctx.currentTime, fin)
          fin = inicio + buffer.duration
          fuentes.add(fuente)
          fuente.onended = () => {
            fuentes.delete(fuente)
            avisar()
          }
          fuente.start(inicio)
        } catch {
          // Un WAV dañado no debe frenar las frases siguientes: el texto ya está en pantalla.
        } finally {
          if (mia === generacion) {
            pendientes--
            avisar()
          }
        }
      })
    },
    detener() {
      generacion++
      pendientes = 0
      fin = 0
      for (const fuente of fuentes) {
        fuente.onended = null
        fuente.stop()
      }
      fuentes.clear()
      cola = Promise.resolve()
      avisar()
    },
  }
}
