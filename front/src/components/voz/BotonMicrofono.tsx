import { useEffect, useRef, type PointerEvent } from 'react'
import { AudioLinesIcon, MicIcon, SquareIcon } from 'lucide-react'
import { useNivel } from '@/hooks/useAsistente'
import type { Asistente, Estado } from '@/lib/asistente'
import { cn } from '@/lib/utils'

/** Un campo, botón u otro control con foco se queda con la barra espaciadora. */
function esControl(destino: EventTarget | null) {
  return destino instanceof Element && destino.closest('input, textarea, select, button, a, [role="switch"], [role="dialog"], [role="alertdialog"]') !== null
}

function useBarraEspaciadora(asistente: Asistente) {
  useEffect(() => {
    let presionada = false
    const abajo = (e: KeyboardEvent) => {
      if (e.code !== 'Space' || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return
      const boton = e.target instanceof Element && e.target.closest('[data-microfono]')
      if (!boton && esControl(e.target)) return
      e.preventDefault()
      const { manosLibres } = asistente.estado()
      if (manosLibres) return asistente.detener()
      presionada = true
      asistente.pulsar()
    }
    const arriba = (e: KeyboardEvent) => {
      if (e.code !== 'Space' || !presionada) return
      e.preventDefault()
      presionada = false
      asistente.soltar()
    }
    // Si la ventana pierde el foco, el `keyup` no llega: se suelta solo.
    const soltarTodo = () => {
      presionada = false
      asistente.soltar()
    }
    window.addEventListener('keydown', abajo)
    window.addEventListener('keyup', arriba)
    window.addEventListener('blur', soltarTodo)
    return () => {
      window.removeEventListener('keydown', abajo)
      window.removeEventListener('keyup', arriba)
      window.removeEventListener('blur', soltarTodo)
    }
  }, [asistente])
}

/** Halo que crece con la voz. Con «reducir movimiento» solo cambia de intensidad. */
function Nivel({ asistente }: { asistente: Asistente }) {
  const nivel = useNivel(asistente)
  const v = Math.min(1, Math.sqrt(nivel) * 2.2)
  return (
    <span
      aria-hidden="true"
      data-testid="nivel"
      data-nivel={v.toFixed(2)}
      className="pointer-events-none absolute inset-0 rounded-full bg-primary transition-[transform,opacity] duration-100 ease-linear motion-reduce:!transform-none"
      style={{ transform: `scale(${1 + v * 0.45})`, opacity: 0.16 + v * 0.22 }}
    />
  )
}

export function BotonMicrofono({ asistente, estado }: { asistente: Asistente; estado: Estado }) {
  const { manosLibres, fase } = estado
  const porPuntero = useRef(false)
  useBarraEspaciadora(asistente)

  const grabando = !manosLibres && (fase === 'escuchando' || fase === 'preparando')
  const nombre = manosLibres
    ? 'Apagar manos libres'
    : grabando
      ? 'Grabando: suelta para enviar'
      : 'Mantén presionado para hablar'

  const bajar = (e: PointerEvent<HTMLButtonElement>) => {
    if (manosLibres || e.button !== 0) return
    porPuntero.current = true
    // El dedo puede salirse del botón sin cortar la grabación.
    e.currentTarget.setPointerCapture?.(e.pointerId)
    asistente.pulsar()
  }

  return (
    <span className="relative inline-grid size-20 shrink-0 place-items-center short:size-16">
      {fase === 'escuchando' && <Nivel asistente={asistente} />}
      <button
        type="button"
        data-microfono
        aria-label={nombre}
        disabled={estado.cargando}
        className={cn(
          'relative grid size-20 touch-none place-items-center rounded-full bg-primary text-primary-foreground shadow-lg shadow-primary/25 outline-none short:size-16',
          'transition-[scale,opacity,background-color] duration-150 ease-out [-webkit-touch-callout:none] focus-visible:ring-3 focus-visible:ring-ring focus-visible:ring-offset-3 focus-visible:ring-offset-background active:scale-[0.96] disabled:opacity-50 motion-reduce:active:scale-100',
          grabando && 'scale-[1.04] motion-reduce:scale-100',
          estado.conexion !== 'conectado' && 'bg-muted text-muted-foreground shadow-none',
        )}
        onPointerDown={bajar}
        onPointerUp={() => asistente.soltar()}
        onPointerCancel={() => asistente.soltar()}
        onContextMenu={(e) => e.preventDefault()}
        onClick={(e) => {
          if (manosLibres) return asistente.fijarManosLibres(false)
          // Teclado (Intro) y lectores de pantalla no «mantienen»: un clic empieza y otro envía.
          if (e.detail === 0 && !porPuntero.current) {
            if (grabando) asistente.soltar()
            else asistente.pulsar()
          }
          porPuntero.current = false
        }}
      >
        {manosLibres ? (
          <AudioLinesIcon aria-hidden="true" className="size-8" />
        ) : grabando ? (
          <SquareIcon aria-hidden="true" className="size-7 fill-current" />
        ) : (
          <MicIcon aria-hidden="true" className="size-8" />
        )}
      </button>
    </span>
  )
}
