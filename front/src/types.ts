// Tipos exactos de docs/contrato-api.md (v1).

export type EstadoComponente = 'ok' | 'caido' | (string & {})

export type Salud = {
  status: 'ok' | 'degradado'
  componentes: {
    stt: EstadoComponente
    tts: EstadoComponente
    ollama: EstadoComponente
    pronostico: EstadoComponente
    datos: EstadoComponente
  }
}

export type ResumenConversacion = { id: number; titulo: string; creado_en: string; turnos: number }

export type Herramienta = {
  nombre: string
  argumentos: Record<string, unknown>
  ms: number
  ok: boolean
  resumen: string
}

export type Metricas = {
  stt_ms: number | null
  llm_primer_token_ms: number | null
  primer_audio_ms: number | null
  total_ms: number | null
  segundos_audio: number | null
}

export type Origen = 'voz' | 'texto'

export type Turno = {
  id: number
  texto_usuario: string
  origen: Origen
  texto_respuesta: string
  herramientas: Herramienta[]
  metricas: Metricas
  creado_en: string
}

export type ConversacionDetalle = { id: number; titulo: string; creado_en: string; turnos: Turno[] }

export type MensajeCliente =
  | { tipo: 'inicio'; conversacion_id: number | null }
  | { tipo: 'fin_audio' }
  | { tipo: 'texto'; texto: string }
  | { tipo: 'cancelar' }

export type CodigoError =
  | 'AUDIO_SIN_VOZ'
  | 'AUDIO_MUY_LARGO'
  | 'MENSAJE_INVALIDO'
  | 'OLLAMA_NO_DISPONIBLE'
  | 'ERROR_INTERNO'

export type MensajeServidor =
  | { tipo: 'listo'; conversacion_id: number }
  | { tipo: 'transcripcion'; texto: string; ms: number }
  | { tipo: 'herramienta'; nombre: string; argumentos: Record<string, unknown> }
  | { tipo: 'herramienta_fin'; nombre: string; ms: number; ok: boolean; resumen: string }
  | { tipo: 'frase'; indice: number; texto: string }
  | { tipo: 'respuesta'; texto: string; turno_id: number; metricas: Metricas }
  | { tipo: 'cancelado' }
  | { tipo: 'error'; code: CodigoError; detail: string }
