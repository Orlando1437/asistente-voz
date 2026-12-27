// AudioWorklet del micrófono: mezcla a mono, baja a 16 kHz (filtro sinc con ventana,
// para que los agudos no se "doblen" sobre la voz) y entrega trozos PCM16 de 100 ms.
const DESTINO = 16000
const MUESTRAS_POR_TROZO = DESTINO / 10
const CRUCES = 16

class Remuestreador {
  constructor(origen, destino) {
    this.paso = origen / destino
    this.corte = Math.min(1, destino / origen) * 0.92
    this.radio = this.paso === 1 ? 0 : Math.ceil(CRUCES / this.corte)
    this.buffer = new Float32Array(this.radio)
    this.posicion = this.radio
  }

  procesar(entrada) {
    const junto = new Float32Array(this.buffer.length + entrada.length)
    junto.set(this.buffer)
    junto.set(entrada, this.buffer.length)
    const salida = []
    const { radio, corte, paso } = this
    let t = this.posicion
    while (t + radio < junto.length) {
      if (radio === 0) {
        salida.push(junto[t])
      } else {
        const centro = Math.floor(t)
        let suma = 0
        let peso = 0
        for (let i = centro - radio + 1; i <= centro + radio; i++) {
          const d = i - t
          if (Math.abs(d) >= radio) continue
          const x = Math.PI * corte * d
          const h = (x === 0 ? 1 : Math.sin(x) / x) * (0.5 + 0.5 * Math.cos((Math.PI * d) / radio))
          suma += junto[i] * h
          peso += h
        }
        salida.push(suma / peso)
      }
      t += paso
    }
    const sobrante = Math.min(junto.length, Math.max(0, Math.floor(t) - radio))
    this.buffer = junto.slice(sobrante)
    this.posicion = t - sobrante
    return salida
  }
}

class CapturaVoz extends AudioWorkletProcessor {
  constructor() {
    super()
    this.remuestreador = new Remuestreador(sampleRate, DESTINO)
    this.trozo = new Int16Array(MUESTRAS_POR_TROZO)
    this.llenas = 0
    this.energia = 0
    this.activo = true
    this.port.onmessage = (evento) => {
      if (evento.data !== 'fin') return
      this.emitir()
      this.activo = false
      this.port.postMessage({ fin: true })
    }
  }

  emitir() {
    if (!this.llenas) return
    const pcm = this.trozo.slice(0, this.llenas).buffer
    const rms = Math.sqrt(this.energia / this.llenas)
    this.port.postMessage({ pcm, rms }, [pcm])
    this.llenas = 0
    this.energia = 0
  }

  process(entradas) {
    if (!this.activo) return false
    const canales = entradas[0]
    if (!canales || !canales.length) return true
    let mono = canales[0]
    if (canales.length > 1) {
      mono = new Float32Array(mono.length)
      for (const canal of canales) for (let i = 0; i < mono.length; i++) mono[i] += canal[i] / canales.length
    }
    for (const muestra of this.remuestreador.procesar(mono)) {
      const v = Math.max(-1, Math.min(1, muestra))
      this.trozo[this.llenas++] = v < 0 ? v * 0x8000 : v * 0x7fff
      this.energia += v * v
      if (this.llenas === MUESTRAS_POR_TROZO) this.emitir()
    }
    return true
  }
}

registerProcessor('captura-voz', CapturaVoz)
