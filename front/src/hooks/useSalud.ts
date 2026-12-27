import { useEffect, useState } from 'react'
import { api } from '@/lib/api'
import type { Salud } from '@/types'

export function avisosDeSalud(salud: Salud): string[] {
  const falla = (c: keyof Salud['componentes']) => salud.componentes?.[c] !== undefined && salud.componentes[c] !== 'ok'
  const avisos: string[] = []
  if (falla('stt')) avisos.push('No puedo entender la voz por ahora; escribe tu pregunta.')
  if (falla('tts')) avisos.push('Las respuestas llegarán sin voz por ahora.')
  if (falla('ollama')) avisos.push('El modelo de lenguaje no responde: enciende Ollama.')
  if (falla('pronostico') && falla('datos')) avisos.push('No puedo consultar ventas ni pronósticos por ahora.')
  else if (falla('pronostico')) avisos.push('El pronóstico de ventas no está disponible; el resto funciona.')
  else if (falla('datos')) avisos.push('La consulta de ventas no está disponible; el resto funciona.')
  if (!avisos.length && salud.status !== 'ok') avisos.push('El servicio funciona con limitaciones.')
  return avisos
}

/** Consulta `/health` cada 30 s y cada vez que cambia la conexión. */
export function useSalud(conexion: string): string | null {
  const [aviso, setAviso] = useState<string | null>(null)

  useEffect(() => {
    const control = new AbortController()
    const consultar = () =>
      api.salud(control.signal).then(
        (salud) => !control.signal.aborted && setAviso(avisosDeSalud(salud).join(' ') || null),
        // La API caída ya la anuncia el estado de la conexión.
        () => !control.signal.aborted && setAviso(null),
      )
    void consultar()
    const cada = setInterval(consultar, 30_000)
    return () => {
      control.abort()
      clearInterval(cada)
    }
  }, [conexion])

  return aviso
}
