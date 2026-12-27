import { useEffect, useState, useSyncExternalStore } from 'react'
import { crearAsistente, type Asistente } from '@/lib/asistente'

export function useAsistente() {
  const [asistente] = useState(crearAsistente)
  useEffect(() => asistente.montar(), [asistente])
  const estado = useSyncExternalStore(asistente.suscribir, asistente.estado)
  return { asistente, estado }
}

/** Nivel del micrófono (cambia 10 veces por segundo: solo lo lee el medidor). */
export function useNivel(asistente: Asistente) {
  return useSyncExternalStore(asistente.suscribirNivel, asistente.nivel)
}
