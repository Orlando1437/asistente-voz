/** Estado de la conversación por voz: WebSocket, micrófono, reproducción e interrupciones. */
import { api, comoApiError, WS_URL, type ApiError } from '@/lib/api'
import { abrirMicrofono, ErrorMicrofono, type Captura, type Trozo } from '@/lib/audio/captura'
import { crearReproductor } from '@/lib/audio/reproductor'
import { crearDetector } from '@/lib/audio/silencio'
import { nombreHerramienta } from '@/lib/format'
import type { Herramienta, MensajeCliente, MensajeServidor, Metricas, Origen, Turno } from '@/types'

export const MAX_SEGUNDOS = 30
const AVISO_SEGUNDOS = 25
/** Audio que se retiene antes de enviar: descarta toques accidentales y conserva el inicio de la frase. */
const TROZOS_RETENIDOS = 3
const MS_POR_TROZO = 100
const ESPERA_REINTENTO = [1000, 2000, 4000, 8000, 15000]

export type HerramientaEnTurno = Omit<Herramienta, 'ms' | 'ok' | 'resumen'> & {
  ms?: number
  ok?: boolean
  resumen?: string
}

export type TurnoEnPantalla = {
  clave: string
  origen: Origen
  /** `null` mientras se transcribe. */
  usuario: string | null
  frases: string[]
  respuesta: string | null
  herramientas: HerramientaEnTurno[]
  metricas: Metricas | null
  estado: 'en_curso' | 'completo' | 'detenido' | 'error'
}

export type Aviso = { titulo: string; detalle: string; tono: 'info' | 'error' }

export type Fase =
  | 'inactivo'
  | 'preparando'
  | 'escuchando'
  | 'transcribiendo'
  | 'pensando'
  | 'consultando'
  | 'hablando'

export type Estado = {
  conexion: 'conectando' | 'conectado' | 'reconectando'
  conversacionId: number | null
  turnos: TurnoEnPantalla[]
  fase: Fase
  herramienta: string | null
  manosLibres: boolean
  microfonoAbierto: boolean
  segundosRestantes: number | null
  aviso: Aviso | null
  cargando: boolean
  errorCarga: { error: ApiError; id: number } | null
  /** Sube cada vez que el historial del servidor puede haber cambiado. */
  revision: number
}

const INICIAL: Estado = {
  conexion: 'conectando',
  conversacionId: null,
  turnos: [],
  fase: 'inactivo',
  herramienta: null,
  manosLibres: false,
  microfonoAbierto: false,
  segundosRestantes: null,
  aviso: null,
  cargando: false,
  errorCarga: null,
  revision: 0,
}

const ERRORES: Record<string, Aviso> = {
  AUDIO_SIN_VOZ: { titulo: 'No te escuché, intenta de nuevo', detalle: 'Habla cerca del micrófono.', tono: 'info' },
  AUDIO_MUY_LARGO: {
    titulo: 'La pregunta fue muy larga',
    detalle: `Cada turno admite hasta ${MAX_SEGUNDOS} segundos. Dila en menos palabras.`,
    tono: 'error',
  },
  OLLAMA_NO_DISPONIBLE: {
    titulo: 'El modelo de lenguaje no responde',
    detalle: 'Comprueba que Ollama esté encendido y vuelve a preguntar.',
    tono: 'error',
  },
  MENSAJE_INVALIDO: {
    titulo: 'El servidor no entendió el mensaje',
    detalle: 'Recarga la página y vuelve a intentarlo.',
    tono: 'error',
  },
  ERROR_INTERNO: { titulo: 'Algo falló en el servidor', detalle: 'Vuelve a preguntar.', tono: 'error' },
}

function deHistorial(t: Turno): TurnoEnPantalla {
  return {
    clave: `t${t.id}`,
    origen: t.origen,
    usuario: t.texto_usuario,
    frases: [],
    respuesta: t.texto_respuesta,
    herramientas: t.herramientas ?? [],
    metricas: t.metricas ?? null,
    estado: 'completo',
  }
}

export function crearAsistente() {
  let estado = INICIAL
  const oyentes = new Set<() => void>()
  const oyentesNivel = new Set<() => void>()
  let nivel = 0

  let socket: WebSocket | null = null
  let reintento: ReturnType<typeof setTimeout> | undefined
  let intentos = 0
  let destruido = false

  /** Turno que el servidor todavía está respondiendo. */
  let enCurso: string | null = null
  let descartando = false
  let finDescarte: ReturnType<typeof setTimeout> | undefined
  let sonando = false
  let contador = 0

  // Escucha
  let captura: Captura | null = null
  let apertura = 0
  let modo: 'boton' | 'libre' | null = null
  /** `true` mientras el audio del micrófono pertenece a una pregunta. */
  let grabando = false
  let retenidos: ArrayBuffer[] = []
  let enviados = 0
  const detector = crearDetector()
  const interrupcion = crearDetector({ umbral: 0.06, sostenidoMs: 300 })

  const cambiar = (parcial: Partial<Estado>) => {
    estado = { ...estado, ...parcial }
    oyentes.forEach((f) => f())
  }
  const ponerNivel = (valor: number) => {
    nivel = valor
    oyentesNivel.forEach((f) => f())
  }
  const cambiarTurno = (clave: string | null, f: (t: TurnoEnPantalla) => TurnoEnPantalla) => {
    if (clave === null) return
    cambiar({ turnos: estado.turnos.map((t) => (t.clave === clave ? f(t) : t)) })
  }

  /** Fase cuando no hay nada que responder ni que sonar. */
  const reposo = (): Fase => (estado.manosLibres && captura ? 'escuchando' : 'inactivo')

  const reproductor = crearReproductor((activo) => {
    sonando = activo
    if (activo) {
      if (!grabando && estado.fase !== 'hablando') cambiar({ fase: 'hablando' })
    } else if (estado.fase === 'hablando') {
      interrupcion.reiniciar()
      detector.reiniciar()
      retenidos = []
      cambiar({ fase: enCurso ? 'pensando' : reposo() })
    }
  })

  const abierto = () => socket?.readyState === 1
  const enviar = (mensaje: MensajeCliente) => {
    if (abierto()) socket!.send(JSON.stringify(mensaje))
  }

  const terminarDescarte = () => {
    descartando = false
    clearTimeout(finDescarte)
  }

  /** Corta el audio al instante y pide al servidor que deje de responder. */
  const interrumpir = () => {
    const clave = enCurso
    const habiaAudio = sonando
    enCurso = null
    if (clave) {
      enviar({ tipo: 'cancelar' })
      descartando = true
      clearTimeout(finDescarte)
      finDescarte = setTimeout(terminarDescarte, 5000)
      cambiarTurno(clave, (t) => ({ ...t, estado: 'detenido', usuario: t.usuario ?? '' }))
    } else if (habiaAudio) {
      const ultimo = estado.turnos.at(-1)
      cambiarTurno(ultimo?.clave ?? null, (t) => ({ ...t, estado: 'detenido' }))
    }
    reproductor.detener()
    cambiar({ herramienta: null })
  }

  const nuevoTurno = (origen: Origen, usuario: string | null) => {
    const clave = `n${++contador}`
    enCurso = clave
    cambiar({
      turnos: [
        ...estado.turnos,
        { clave, origen, usuario, frases: [], respuesta: null, herramientas: [], metricas: null, estado: 'en_curso' },
      ],
    })
  }

  const cerrarMicrofono = () => {
    apertura++
    captura?.cerrar()
    captura = null
    modo = null
    grabando = false
    retenidos = []
    enviados = 0
    ponerNivel(0)
  }

  /** Abandona lo que se estaba grabando; el servidor tira el audio con `cancelar`. */
  const descartarAudio = () => {
    if (enviados) enviar({ tipo: 'cancelar' })
    grabando = false
    enviados = 0
    retenidos = []
  }

  const enviarTrozo = (pcm: ArrayBuffer) => {
    if (!abierto() || enviados >= (MAX_SEGUNDOS * 1000) / MS_POR_TROZO) return
    socket!.send(pcm)
    enviados++
    const segundos = (enviados * MS_POR_TROZO) / 1000
    if (segundos >= AVISO_SEGUNDOS) {
      const quedan = Math.ceil(MAX_SEGUNDOS - segundos)
      if (quedan !== estado.segundosRestantes) cambiar({ segundosRestantes: quedan })
    }
    if (segundos >= MAX_SEGUNDOS) {
      cambiar({
        aviso: {
          titulo: `Llegaste al límite de ${MAX_SEGUNDOS} segundos`,
          detalle: 'Envié lo que alcancé a escuchar.',
          tono: 'info',
        },
      })
      void finalizarPregunta()
    }
  }

  const finalizarPregunta = async () => {
    if (!grabando) return
    const mia = apertura
    if (modo === 'boton') {
      // El worklet todavía tiene el último pedazo: se envía antes de `fin_audio`.
      await captura?.terminar()
      if (mia !== apertura || !grabando) return
    }
    grabando = false
    const habia = enviados
    enviados = 0
    retenidos = []
    ponerNivel(0)
    if (modo === 'boton') cerrarMicrofono()
    cambiar({ segundosRestantes: null, microfonoAbierto: captura !== null })
    if (!habia) {
      cambiar({
        fase: reposo(),
        aviso: { titulo: 'Fue muy corto', detalle: 'Mantén presionado mientras hablas y suelta al terminar.', tono: 'info' },
      })
      return
    }
    enviar({ tipo: 'fin_audio' })
    nuevoTurno('voz', null)
    cambiar({ fase: 'transcribiendo' })
  }

  const alTrozo = ({ pcm, rms }: Trozo) => {
    if (modo === 'boton') {
      if (!grabando) return
      ponerNivel(rms)
      if (enviados) enviarTrozo(pcm)
      else {
        retenidos.push(pcm)
        if (retenidos.length >= TROZOS_RETENIDOS) retenidos.splice(0).forEach(enviarTrozo)
      }
      return
    }
    if (modo !== 'libre') return
    if (estado.fase === 'hablando') {
      retenidos = [...retenidos, pcm].slice(-TROZOS_RETENIDOS - 1)
      if (interrupcion.alimentar(rms, MS_POR_TROZO) !== 'voz') return
      const previo = retenidos
      interrumpir()
      grabando = true
      detector.reiniciar()
      detector.alimentar(1, MS_POR_TROZO)
      cambiar({ fase: 'escuchando', aviso: null })
      previo.forEach(enviarTrozo)
      return
    }
    if (estado.fase !== 'escuchando') return
    ponerNivel(rms)
    const evento = detector.alimentar(rms, MS_POR_TROZO)
    if (!grabando) {
      retenidos = [...retenidos, pcm].slice(-TROZOS_RETENIDOS)
      if (evento !== 'voz') return
      if (!abierto()) return
      grabando = true
      cambiar({ aviso: null })
      retenidos.splice(0).forEach(enviarTrozo)
      return
    }
    enviarTrozo(pcm)
    if (evento === 'fin') void finalizarPregunta()
  }

  const escuchar = async (nuevoModo: 'boton' | 'libre') => {
    const mia = ++apertura
    modo = nuevoModo
    cambiar({ fase: 'preparando', aviso: null })
    try {
      const nueva = await abrirMicrofono((trozo) => {
        if (mia === apertura) alTrozo(trozo)
      })
      if (mia !== apertura) return nueva.cerrar()
      captura = nueva
      grabando = nuevoModo === 'boton'
      enviados = 0
      retenidos = []
      detector.reiniciar()
      cambiar({ fase: 'escuchando', microfonoAbierto: true })
    } catch (error) {
      if (mia !== apertura) return
      modo = null
      const e = error instanceof ErrorMicrofono ? error : null
      cambiar({
        fase: 'inactivo',
        manosLibres: false,
        microfonoAbierto: false,
        aviso: {
          titulo: e?.titulo ?? 'No pude abrir el micrófono',
          detalle: e?.ayuda ?? 'Vuelve a intentarlo o escribe tu pregunta.',
          tono: 'error',
        },
      })
    }
  }

  const apagarEscucha = () => {
    descartarAudio()
    cerrarMicrofono()
    cambiar({ microfonoAbierto: false, segundosRestantes: null })
    if (estado.fase === 'escuchando' || estado.fase === 'preparando') cambiar({ fase: enCurso ? 'pensando' : 'inactivo' })
  }

  const sinConexion = () =>
    cambiar({
      aviso: { titulo: 'Sin conexión con el asistente', detalle: 'Estoy reintentando; espera un momento.', tono: 'error' },
    })

  const finTurno = () => {
    enCurso = null
    cambiar({ herramienta: null })
    if (!sonando) cambiar({ fase: grabando ? 'escuchando' : reposo() })
  }

  const alMensaje = (m: MensajeServidor) => {
    if (descartando) {
      // Todo lo que llegue hasta `cancelado` es del turno que se interrumpió.
      if (m.tipo === 'cancelado' || m.tipo === 'respuesta') terminarDescarte()
      return
    }
    switch (m.tipo) {
      case 'listo':
        intentos = 0
        cambiar({ conexion: 'conectado', conversacionId: m.conversacion_id })
        break
      case 'transcripcion':
        if (!enCurso) break
        if (!m.texto.trim()) {
          cambiar({ turnos: estado.turnos.filter((t) => t.clave !== enCurso) })
          enCurso = null
          cambiar({ fase: reposo(), aviso: ERRORES.AUDIO_SIN_VOZ })
          break
        }
        cambiarTurno(enCurso, (t) => ({ ...t, usuario: m.texto }))
        cambiar({ fase: 'pensando' })
        break
      case 'herramienta':
        if (!enCurso) break
        cambiarTurno(enCurso, (t) => ({
          ...t,
          herramientas: [...t.herramientas, { nombre: m.nombre, argumentos: m.argumentos }],
        }))
        cambiar({ herramienta: nombreHerramienta(m.nombre) })
        if (!sonando) cambiar({ fase: 'consultando' })
        break
      case 'herramienta_fin': {
        if (!enCurso) break
        cambiarTurno(enCurso, (t) => {
          const i = t.herramientas.findIndex((h) => h.nombre === m.nombre && h.ok === undefined)
          if (i === -1) return t
          const herramientas = [...t.herramientas]
          herramientas[i] = { ...herramientas[i], ms: m.ms, ok: m.ok, resumen: m.resumen }
          return { ...t, herramientas }
        })
        cambiar({ herramienta: null })
        if (!sonando) cambiar({ fase: 'pensando' })
        break
      }
      case 'frase':
        cambiarTurno(enCurso, (t) => {
          const frases = [...t.frases]
          frases[m.indice] = m.texto
          return { ...t, frases }
        })
        break
      case 'respuesta':
        if (!enCurso) break
        cambiarTurno(enCurso, (t) => ({ ...t, respuesta: m.texto, metricas: m.metricas, estado: 'completo' }))
        finTurno()
        cambiar({ revision: estado.revision + 1 })
        break
      case 'cancelado':
        break
      case 'error': {
        const aviso = ERRORES[m.code] ?? { titulo: 'Algo salió mal', detalle: m.detail, tono: 'error' as const }
        if (m.code === 'AUDIO_SIN_VOZ' || m.code === 'AUDIO_MUY_LARGO') {
          // No hubo pregunta: se quita la burbuja que esperaba la transcripción.
          cambiar({ turnos: estado.turnos.filter((t) => !(t.clave === enCurso && t.usuario === null)) })
        } else {
          cambiarTurno(enCurso, (t) => ({ ...t, estado: 'error', usuario: t.usuario ?? '' }))
        }
        cambiar({ aviso })
        finTurno()
        break
      }
    }
  }

  const cortarTurno = () => {
    terminarDescarte()
    if (enCurso) {
      cambiarTurno(enCurso, (t) => ({ ...t, estado: 'error', usuario: t.usuario ?? '' }))
      enCurso = null
    }
    reproductor.detener()
    grabando = false
    enviados = 0
    retenidos = []
    if (modo === 'boton') cerrarMicrofono()
    cambiar({ herramienta: null, segundosRestantes: null, microfonoAbierto: captura !== null, fase: reposo() })
  }

  const soltarSocket = () => {
    clearTimeout(reintento)
    if (!socket) return
    socket.onopen = socket.onmessage = socket.onclose = socket.onerror = null
    socket.close()
    socket = null
  }

  const conectar = () => {
    soltarSocket()
    if (destruido) return
    const ws = new WebSocket(WS_URL)
    ws.binaryType = 'arraybuffer'
    socket = ws
    ws.onopen = () => enviar({ tipo: 'inicio', conversacion_id: estado.conversacionId })
    ws.onmessage = ({ data }: MessageEvent<string | ArrayBuffer>) => {
      if (typeof data !== 'string') {
        if (!descartando && enCurso) reproductor.encolar(data)
        return
      }
      let mensaje: MensajeServidor
      try {
        mensaje = JSON.parse(data) as MensajeServidor
      } catch {
        return
      }
      alMensaje(mensaje)
    }
    ws.onclose = () => {
      socket = null
      const perdido = enCurso !== null
      cortarTurno()
      cambiar({
        conexion: 'reconectando',
        ...(perdido
          ? { aviso: { titulo: 'Se perdió la conexión', detalle: 'Repite la pregunta cuando vuelva.', tono: 'error' as const } }
          : {}),
      })
      reintento = setTimeout(conectar, ESPERA_REINTENTO[Math.min(intentos++, ESPERA_REINTENTO.length - 1)])
    }
  }

  /** Cambiar de conversación abre una conexión nueva: `inicio` es siempre el primer mensaje. */
  const reiniciarCon = (conversacionId: number | null, turnos: TurnoEnPantalla[]) => {
    interrumpir()
    apagarEscucha()
    terminarDescarte()
    intentos = 0
    cambiar({
      conversacionId,
      turnos,
      manosLibres: false,
      aviso: null,
      cargando: false,
      errorCarga: null,
      fase: 'inactivo',
      conexion: 'conectando',
    })
    conectar()
  }

  let carga = 0

  return {
    suscribir(f: () => void) {
      oyentes.add(f)
      return () => oyentes.delete(f)
    },
    estado: () => estado,
    suscribirNivel(f: () => void) {
      oyentesNivel.add(f)
      return () => oyentesNivel.delete(f)
    },
    nivel: () => nivel,

    montar() {
      destruido = false
      conectar()
      return () => {
        destruido = true
        cerrarMicrofono()
        reproductor.detener()
        soltarSocket()
      }
    },

    /** Botón o barra espaciadora presionados. */
    pulsar() {
      if (estado.manosLibres || grabando || modo === 'boton' || estado.cargando) return
      reproductor.desbloquear()
      if (!abierto()) return sinConexion()
      interrumpir()
      void escuchar('boton')
    },
    soltar() {
      if (modo !== 'boton') return
      // Se soltó antes de que el micrófono abriera: no hay nada que enviar.
      if (!grabando) {
        cerrarMicrofono()
        cambiar({
          fase: 'inactivo',
          microfonoAbierto: false,
          aviso: { titulo: 'Fue muy corto', detalle: 'Mantén presionado mientras hablas y suelta al terminar.', tono: 'info' },
        })
        return
      }
      void finalizarPregunta()
    },
    fijarManosLibres(activo: boolean) {
      reproductor.desbloquear()
      apagarEscucha()
      cambiar({ manosLibres: activo, aviso: null })
      if (!activo) return
      if (!abierto()) {
        cambiar({ manosLibres: false })
        return sinConexion()
      }
      interrumpir()
      void escuchar('libre')
    },
    detener() {
      if (grabando) descartarAudio()
      if (modo === 'boton') cerrarMicrofono()
      interrumpir()
      detector.reiniciar()
      cambiar({ fase: reposo(), microfonoAbierto: captura !== null, segundosRestantes: null })
    },
    enviarTexto(texto: string): boolean {
      const limpio = texto.trim()
      if (!limpio || estado.cargando) return false
      reproductor.desbloquear()
      if (!abierto() || estado.conexion !== 'conectado') {
        sinConexion()
        return false
      }
      if (modo === 'boton') apagarEscucha()
      else if (grabando) descartarAudio()
      interrumpir()
      enviar({ tipo: 'texto', texto: limpio })
      nuevoTurno('texto', limpio)
      cambiar({ fase: 'pensando', aviso: null })
      return true
    },
    descartarAviso: () => cambiar({ aviso: null }),
    nueva() {
      carga++
      reiniciarCon(null, [])
    },
    async abrir(id: number) {
      const mia = ++carga
      interrumpir()
      apagarEscucha()
      cambiar({ cargando: true, errorCarga: null, manosLibres: false, aviso: null, fase: 'inactivo' })
      try {
        const detalle = await api.conversacion(id)
        if (mia !== carga) return
        reiniciarCon(detalle.id, detalle.turnos.map(deHistorial))
      } catch (error) {
        if (mia !== carga) return
        cambiar({ cargando: false, errorCarga: { error: comoApiError(error), id } })
      }
    },
  }
}

export type Asistente = ReturnType<typeof crearAsistente>
