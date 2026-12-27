import { useCallback, useEffect, useState } from 'react'
import { api, comoApiError, type ApiError } from '@/lib/api'
import type { ResumenConversacion } from '@/types'

/** Se vuelve a pedir cuando cambia `clave` (turno nuevo, reconexión). */
export function useHistorial(clave: string) {
  const [items, setItems] = useState<ResumenConversacion[]>([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<ApiError | null>(null)

  const refrescar = useCallback(
    (signal?: AbortSignal) =>
      api.conversaciones(signal).then(
        (lista) => {
          if (signal?.aborted) return
          // Cada conexión abre una conversación: las que no tienen turnos no le sirven a nadie.
          setItems(lista.filter((c) => c.turnos > 0))
          setError(null)
          setCargando(false)
        },
        (e: unknown) => {
          if (signal?.aborted) return
          setError(comoApiError(e))
          setCargando(false)
        },
      ),
    [],
  )

  useEffect(() => {
    const control = new AbortController()
    void refrescar(control.signal)
    return () => control.abort()
  }, [clave, refrescar])

  const anular = useCallback(async (id: number) => {
    await api.anular(id)
    setItems((previos) => previos.filter((c) => c.id !== id))
  }, [])

  return { items, cargando, error, refrescar, anular }
}
