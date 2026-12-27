import { useEffect, useState, type FormEvent } from 'react'
import { CircleAlertIcon, InfoIcon, SendHorizontalIcon, SquareIcon, XIcon } from 'lucide-react'
import { BotonMicrofono } from '@/components/voz/BotonMicrofono'
import { Button } from '@/components/ui/button'
import { Spinner } from '@/components/ui/spinner'
import { Switch } from '@/components/ui/switch'
import type { Asistente, Estado } from '@/lib/asistente'
import { cn } from '@/lib/utils'

/** Máximo de una pregunta escrita. El contrato no fija uno. */
const MAX_TEXTO = 500

function textoDeFase({ fase, herramienta, manosLibres, conexion, segundosRestantes }: Estado) {
  if (conexion !== 'conectado') return conexion === 'conectando' ? 'Conectando…' : 'Reconectando…'
  if (segundosRestantes !== null && fase === 'escuchando') return `Escuchando: quedan ${segundosRestantes} s`
  switch (fase) {
    case 'preparando':
      return 'Preparando el micrófono…'
    case 'escuchando':
      return manosLibres ? 'Escuchando: habla cuando quieras' : 'Escuchando: suelta para enviar'
    case 'transcribiendo':
      return 'Transcribiendo…'
    case 'pensando':
      return 'Pensando…'
    case 'consultando':
      return `Consultando ${herramienta ?? 'otro sistema'}…`
    case 'hablando':
      return manosLibres ? 'Hablando: puedes interrumpirme' : 'Hablando: usa el micrófono para interrumpir'
    default:
      return null
  }
}

export function Panel({ asistente, estado }: { asistente: Asistente; estado: Estado }) {
  const [texto, setTexto] = useState('')
  const { aviso, fase, conexion } = estado
  const estadoActual = textoDeFase(estado)
  const enCurso = estado.turnos.at(-1)?.estado === 'en_curso'
  const puedeDetener = enCurso || fase === 'hablando'
  const ocupado = conexion !== 'conectado' || ['preparando', 'transcribiendo', 'pensando', 'consultando'].includes(fase)

  // Escape detiene la respuesta, salvo que haya un cuadro de diálogo abierto (ahí cierra el cuadro).
  useEffect(() => {
    if (!puedeDetener) return
    const alPresionar = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || document.querySelector('[role="dialog"], [role="alertdialog"]')) return
      asistente.detener()
    }
    window.addEventListener('keydown', alPresionar)
    return () => window.removeEventListener('keydown', alPresionar)
  }, [asistente, puedeDetener])

  const enviar = (e: FormEvent) => {
    e.preventDefault()
    if (asistente.enviarTexto(texto)) setTexto('')
  }

  return (
    <div className="shrink-0 border-t bg-background pr-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pl-3">
      <div className="mx-auto flex w-full max-w-2xl flex-col items-center gap-2 pt-2">
        {aviso && (
          <div
            role={aviso.tono === 'error' ? 'alert' : 'status'}
            className={cn(
              'aparece flex w-full items-start gap-2 rounded-lg border py-1 pr-1 pl-3 text-sm',
              aviso.tono === 'error' ? 'border-destructive/40 text-destructive' : 'bg-muted',
            )}
          >
            {aviso.tono === 'error' ? (
              <CircleAlertIcon aria-hidden="true" className="mt-1.5 size-4 shrink-0" />
            ) : (
              <InfoIcon aria-hidden="true" className="mt-1.5 size-4 shrink-0" />
            )}
            <p className="max-h-24 min-w-0 flex-1 overflow-y-auto py-1 [overflow-wrap:anywhere]">
              <span className="font-medium">{aviso.titulo}.</span>{' '}
              <span className="text-foreground">{aviso.detalle}</span>
            </p>
            <Button
              variant="ghost"
              size="icon-sm"
              className="shrink-0 text-muted-foreground pointer-coarse:size-10"
              aria-label="Cerrar aviso"
              onClick={asistente.descartarAviso}
            >
              <XIcon aria-hidden="true" />
            </Button>
          </div>
        )}

        <p role="status" aria-live="polite" className="flex min-h-5 items-center gap-2 text-center text-sm font-medium">
          {estadoActual ? (
            <span key={estadoActual.replace(/\d+/g, '')} className="aparece flex items-center gap-2 tabular-nums">
              {ocupado && <Spinner aria-hidden="true" role="presentation" aria-label={undefined} />}
              {estadoActual}
            </span>
          ) : (
            <span className="font-normal text-muted-foreground">
              Mantén presionado el micrófono
              <span className="pointer-coarse:hidden"> o la barra espaciadora</span>
            </span>
          )}
        </p>

        {/* Apaisado en teléfono: controles y texto en una fila para dejar sitio a la conversación. */}
        <div className="flex w-full flex-col gap-2 short:sm:flex-row short:sm:items-center short:sm:gap-3">
        <div className="grid w-full grid-cols-[1fr_auto_1fr] items-center gap-3 py-1 short:sm:w-auto short:sm:grid-cols-[auto_auto_auto]">
          <label className="flex min-h-11 cursor-pointer items-center gap-2 justify-self-start text-sm select-none">
            <Switch checked={estado.manosLibres} onCheckedChange={asistente.fijarManosLibres} />
            <span className="leading-tight">Manos libres</span>
          </label>
          <BotonMicrofono asistente={asistente} estado={estado} />
          <div className="justify-self-end">
            {puedeDetener && (
              <Button variant="outline" className="aparece h-11 gap-2 px-4" onClick={asistente.detener} title="Detener (Esc)">
                <SquareIcon aria-hidden="true" className="fill-current" />
                Detener
              </Button>
            )}
          </div>
        </div>

        <form onSubmit={enviar} className="flex w-full items-center gap-2 short:sm:min-w-0 short:sm:flex-1">
          <input
            type="text"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            maxLength={MAX_TEXTO}
            enterKeyHint="send"
            autoComplete="off"
            aria-label="Escribe tu pregunta"
            placeholder="O escribe tu pregunta"
            className="h-11 min-w-0 flex-1 rounded-lg border border-input bg-transparent px-3 text-sm caret-primary outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 dark:bg-input/30"
          />
          <Button
            type="submit"
            size="icon-lg"
            className="size-11"
            disabled={!texto.trim() || conexion !== 'conectado'}
            aria-label="Enviar pregunta"
          >
            <SendHorizontalIcon aria-hidden="true" />
          </Button>
        </form>
        </div>
      </div>
    </div>
  )
}
