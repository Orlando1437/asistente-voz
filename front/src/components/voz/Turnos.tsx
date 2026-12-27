import { CheckIcon, MicIcon, TriangleAlertIcon } from 'lucide-react'
import { Spinner } from '@/components/ui/spinner'
import type { HerramientaEnTurno, TurnoEnPantalla } from '@/lib/asistente'
import { duracion, nombreHerramienta } from '@/lib/format'

function Chip({ herramienta: h, detenido }: { herramienta: HerramientaEnTurno; detenido: boolean }) {
  const nombre = nombreHerramienta(h.nombre)
  const tiempo = duracion(h.ms)
  return (
    <li className="aparece flex max-w-full items-start gap-2 rounded-lg border bg-card px-3 py-1.5 text-xs">
      {h.ok === undefined ? (
        detenido ? (
          <TriangleAlertIcon aria-hidden="true" className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
        ) : (
          <Spinner className="mt-0.5 size-3.5 shrink-0" aria-label="Consultando" />
        )
      ) : h.ok ? (
        <CheckIcon aria-label="Consulta correcta" className="mt-0.5 size-3.5 shrink-0 text-exito" />
      ) : (
        <TriangleAlertIcon aria-label="La consulta falló" className="mt-0.5 size-3.5 shrink-0 text-aviso" />
      )}
      <span className="min-w-0 [overflow-wrap:anywhere]">
        <span className="font-medium">{nombre.charAt(0).toUpperCase() + nombre.slice(1)}</span>
        {h.resumen && <span className="text-muted-foreground"> · {h.resumen}</span>}
        {tiempo && <span className="whitespace-nowrap text-muted-foreground tabular-nums"> · {tiempo}</span>}
      </span>
    </li>
  )
}

function Turno({ turno }: { turno: TurnoEnPantalla }) {
  const respuesta = turno.respuesta ?? turno.frases.filter(Boolean).join(' ')
  const primera = duracion(turno.metricas?.primer_audio_ms)
  const total = duracion(turno.metricas?.total_ms)
  const detenido = turno.estado === 'detenido' || turno.estado === 'error'

  return (
    <li className="space-y-2">
      {turno.usuario !== '' && (
        <div className="aparece ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-primary px-4 py-2 text-primary-foreground">
          {turno.usuario === null ? (
            <p className="opacity-80">Transcribiendo…</p>
          ) : (
            <p className="flex items-start gap-1.5">
              {turno.origen === 'voz' && (
                <MicIcon aria-label="Dicho por voz:" className="mt-[0.3rem] size-3.5 shrink-0 opacity-80" />
              )}
              <span className="min-w-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{turno.usuario}</span>
            </p>
          )}
        </div>
      )}
      {turno.herramientas.length > 0 && (
        <ul className="flex flex-col items-start gap-1.5" aria-label="Consultas realizadas">
          {turno.herramientas.map((h, i) => (
            <Chip key={i} herramienta={h} detenido={detenido} />
          ))}
        </ul>
      )}
      {respuesta && (
        <div className="aparece w-fit max-w-[92%] rounded-2xl rounded-bl-md bg-muted px-4 py-2 sm:max-w-[85%]">
          <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{respuesta}</p>
        </div>
      )}
      {(detenido || primera || total) && (
        <p className="text-xs text-muted-foreground tabular-nums">
          {turno.estado === 'detenido' && 'Respuesta detenida'}
          {turno.estado === 'error' && 'No se completó la respuesta'}
          {!detenido && (
            <>
              {primera && `Primera palabra en ${primera}`}
              {primera && total && ' · '}
              {total && `total ${total}`}
            </>
          )}
        </p>
      )}
    </li>
  )
}

export function Turnos({ turnos }: { turnos: TurnoEnPantalla[] }) {
  return (
    <ol className="flex flex-col gap-6 py-4" aria-label="Conversación">
      {turnos.map((t) => (
        <Turno key={t.clave} turno={t} />
      ))}
    </ol>
  )
}
