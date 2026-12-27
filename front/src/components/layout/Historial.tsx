import { useState } from 'react'
import { PlusIcon, Trash2Icon } from 'lucide-react'
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { comoApiError, type ApiError } from '@/lib/api'
import { fecha } from '@/lib/format'
import type { ResumenConversacion as Conversacion } from '@/types'

type Props = {
  items: Conversacion[]
  cargando: boolean
  error: ApiError | null
  activaId: number | null
  alNueva: () => void
  alAbrir: (id: number) => void
  alQuitar: (id: number) => Promise<void>
  alReintentar: () => void
}

export function Historial(props: Props) {
  const { items, cargando, error, activaId, alNueva, alAbrir, alQuitar, alReintentar } = props
  const [porQuitar, setPorQuitar] = useState<Conversacion | null>(null)
  const [quitando, setQuitando] = useState(false)
  const [fallo, setFallo] = useState<ApiError | null>(null)

  const nombre = (c: Conversacion | null) => c?.titulo || 'Sin título'

  const confirmar = async () => {
    if (!porQuitar) return
    setQuitando(true)
    setFallo(null)
    try {
      await alQuitar(porQuitar.id)
      setPorQuitar(null)
    } catch (e) {
      setFallo(comoApiError(e))
    } finally {
      setQuitando(false)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="p-3">
        <Button className="h-10 w-full justify-start gap-2 px-3 pointer-coarse:h-11" onClick={alNueva}>
          <PlusIcon aria-hidden="true" />
          Nueva conversación
        </Button>
      </div>
      <nav aria-label="Historial de conversaciones" className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pb-3">
        <h2 className="px-2 pt-1 pb-2 text-xs font-medium text-muted-foreground">Historial</h2>
        {error && (
          <div role="alert" className="mx-2 mb-2 text-sm">
            <p className="font-medium text-destructive">{error.titulo}</p>
            <p className="text-muted-foreground">{error.detalle}</p>
            <Button variant="outline" size="sm" className="mt-2 pointer-coarse:h-11" onClick={alReintentar}>
              Reintentar
            </Button>
          </div>
        )}
        {cargando ? (
          <div className="space-y-2 px-2" role="status" aria-label="Cargando historial">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : !items.length && !error ? (
          <p className="px-2 text-sm text-muted-foreground">
            Aquí aparecerán tus conversaciones.
          </p>
        ) : (
          <ul className="space-y-0.5">
            {items.map((c) => (
              <li
                key={c.id}
                className="group flex items-center gap-1 rounded-lg has-[[aria-current]]:bg-sidebar-accent [@media(hover:hover)]:hover:bg-sidebar-accent"
              >
                <button
                  type="button"
                  className="min-w-0 flex-1 rounded-lg px-2 py-2 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/50 active:bg-sidebar-accent"
                  aria-current={c.id === activaId ? 'page' : undefined}
                  onClick={() => alAbrir(c.id)}
                  title={c.titulo}
                >
                  <span className="block truncate text-sm">{nombre(c)}</span>
                  <span className="block text-xs text-muted-foreground">
                    {fecha(c.creado_en)} · {c.turnos} {c.turnos === 1 ? 'turno' : 'turnos'}
                  </span>
                </button>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="mr-1 shrink-0 text-muted-foreground pointer-coarse:size-10 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover:opacity-100 [@media(hover:hover)]:focus-visible:opacity-100"
                  onClick={() => {
                    setFallo(null)
                    setPorQuitar(c)
                  }}
                  aria-label={`Quitar del historial: ${nombre(c)}`}
                  title="Quitar del historial"
                >
                  <Trash2Icon aria-hidden="true" />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </nav>

      <AlertDialog open={porQuitar !== null} onOpenChange={(abierto) => !abierto && setPorQuitar(null)}>
        <AlertDialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
          <AlertDialogHeader>
            <AlertDialogTitle>¿Quitar esta conversación?</AlertDialogTitle>
            <AlertDialogDescription className="[overflow-wrap:anywhere]">
              «{nombre(porQuitar)}» dejará de aparecer en tu historial.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {fallo && (
            <p role="alert" className="min-w-0 text-sm text-destructive [overflow-wrap:anywhere]">
              {fallo.titulo}: {fallo.detalle}
            </p>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel className="pointer-coarse:h-11">Cancelar</AlertDialogCancel>
            <Button
              variant="destructive"
              className="pointer-coarse:h-11"
              disabled={quitando}
              onClick={confirmar}
            >
              {quitando ? 'Quitando…' : 'Quitar'}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
