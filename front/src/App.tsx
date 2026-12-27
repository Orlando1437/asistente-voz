import { useLayoutEffect, useRef, useState } from 'react'
import { CircleAlertIcon, MenuIcon, TriangleAlertIcon, WifiOffIcon } from 'lucide-react'
import { Historial } from '@/components/layout/Historial'
import { ThemeToggle } from '@/components/layout/ThemeToggle'
import { Panel } from '@/components/voz/Panel'
import { Portada } from '@/components/voz/Portada'
import { Turnos } from '@/components/voz/Turnos'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import { Skeleton } from '@/components/ui/skeleton'
import { useAsistente } from '@/hooks/useAsistente'
import { useHistorial } from '@/hooks/useHistorial'
import { useSalud } from '@/hooks/useSalud'
import { API_URL } from '@/lib/api'

export default function App() {
  const { asistente, estado } = useAsistente()
  const historial = useHistorial(`${estado.revision}:${estado.conexion === 'conectado'}`)
  const salud = useSalud(estado.conexion)
  const [menu, setMenu] = useState(false)
  const zona = useRef<HTMLDivElement>(null)
  const pegado = useRef(true)
  const cantidad = useRef(0)

  // Sigue la respuesta salvo que la persona haya subido; una pregunta nueva vuelve abajo.
  useLayoutEffect(() => {
    const el = zona.current
    if (!el) return
    if (estado.turnos.length > cantidad.current) pegado.current = true
    cantidad.current = estado.turnos.length
    if (pegado.current) el.scrollTop = estado.turnos.length ? el.scrollHeight : 0
  }, [estado.turnos, estado.aviso, estado.fase])

  const titulo = historial.items.find((c) => c.id === estado.conversacionId)?.titulo

  const barra = (
    <Historial
      items={historial.items}
      cargando={historial.cargando}
      error={historial.error}
      activaId={estado.conversacionId}
      alReintentar={() => void historial.refrescar()}
      alNueva={() => {
        setMenu(false)
        asistente.nueva()
      }}
      alAbrir={(id) => {
        setMenu(false)
        void asistente.abrir(id)
      }}
      alQuitar={async (id) => {
        await historial.anular(id)
        if (id === estado.conversacionId) asistente.nueva()
      }}
    />
  )

  return (
    <div className="flex h-dvh overflow-hidden pr-[env(safe-area-inset-right)] pl-[env(safe-area-inset-left)]">
      <aside className="hidden w-72 shrink-0 flex-col border-r bg-sidebar md:flex">
        <p className="px-4 pt-4 pb-1 font-semibold">Asistente de voz</p>
        {barra}
      </aside>

      <Sheet open={menu} onOpenChange={setMenu}>
        <SheetContent side="left" className="gap-0 bg-sidebar pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]">
          <SheetHeader className="pt-[calc(1rem+env(safe-area-inset-top))]">
            <SheetTitle>Asistente de voz</SheetTitle>
            <SheetDescription className="sr-only">Historial de conversaciones</SheetDescription>
          </SheetHeader>
          {barra}
        </SheetContent>
      </Sheet>

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center gap-2 border-b px-3 pt-[env(safe-area-inset-top)] sm:px-4">
          <Button
            variant="ghost"
            size="icon-lg"
            className="md:hidden pointer-coarse:size-11"
            onClick={() => setMenu(true)}
            aria-label="Abrir el historial"
          >
            <MenuIcon aria-hidden="true" />
          </Button>
          <h1 className="min-w-0 flex-1 truncate py-3.5 text-sm font-medium short:py-2" title={titulo}>
            {titulo ?? 'Nueva conversación'}
          </h1>
          <ThemeToggle />
        </header>

        {estado.conexion === 'reconectando' ? (
          <p role="alert" className="flex shrink-0 items-start gap-2 bg-aviso-fondo px-4 py-2 text-sm text-aviso">
            <WifiOffIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            <span className="min-w-0 [overflow-wrap:anywhere]">
              No hay conexión con {API_URL}. Comprueba que el servicio esté encendido; reintento solo.
            </span>
          </p>
        ) : (
          salud && (
            <p role="status" className="flex shrink-0 items-start gap-2 bg-aviso-fondo px-4 py-2 text-sm text-aviso">
              <TriangleAlertIcon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              {salud}
            </p>
          )
        )}

        <div
          ref={zona}
          className="min-h-0 flex-1 overflow-y-auto overscroll-contain"
          onScroll={(e) => {
            const el = e.currentTarget
            pegado.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
          }}
        >
          <div className="mx-auto flex min-h-full w-full max-w-2xl flex-col px-3 sm:px-4">
            {estado.cargando ? (
              <div className="space-y-4 py-4" role="status" aria-label="Cargando conversación">
                <Skeleton className="ml-auto h-10 w-2/3 rounded-2xl" />
                <Skeleton className="h-9 w-1/2" />
                <Skeleton className="h-16 w-4/5 rounded-2xl" />
              </div>
            ) : estado.errorCarga ? (
              <div className="py-4">
                <Alert variant="destructive">
                  <CircleAlertIcon aria-hidden="true" />
                  <AlertTitle>{estado.errorCarga.error.titulo}</AlertTitle>
                  <AlertDescription className="[overflow-wrap:anywhere]">
                    {estado.errorCarga.error.detalle}
                  </AlertDescription>
                </Alert>
                <Button
                  variant="outline"
                  className="mt-3 pointer-coarse:h-11"
                  onClick={() => void asistente.abrir(estado.errorCarga!.id)}
                >
                  Reintentar
                </Button>
              </div>
            ) : estado.turnos.length ? (
              <Turnos turnos={estado.turnos} />
            ) : (
              <Portada
                alElegir={(t) => asistente.enviarTexto(t)}
                deshabilitado={estado.conexion !== 'conectado'}
              />
            )}
          </div>
        </div>

        {/* La voz ya lee la respuesta; esto avisa al lector de pantalla cuando no hay audio. */}
        <p aria-live="polite" className="sr-only">
          {estado.turnos.at(-1)?.estado === 'completo' && estado.revision > 0 ? 'Respuesta lista' : ''}
        </p>
        <Panel asistente={asistente} estado={estado} />
      </main>
    </div>
  )
}
