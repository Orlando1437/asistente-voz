import { Button } from '@/components/ui/button'

const EJEMPLOS = [
  '¿Cuánto venderemos de teclados en las próximas cuatro semanas?',
  '¿Cuál fue el producto más vendido el mes pasado?',
  '¿Qué tienda vendió más este año?',
]

export function Portada({ alElegir, deshabilitado }: { alElegir: (t: string) => void; deshabilitado: boolean }) {
  return (
    <div className="my-auto py-6 short:py-2">
      <h2 className="text-2xl font-semibold tracking-tight text-balance">Pregunta con tu voz</h2>
      <p className="mt-2 max-w-prose text-muted-foreground text-pretty">
        Te respondo hablando sobre las ventas y el pronóstico de la tienda. El audio se procesa en tu computadora.
      </p>
      <h3 className="mt-6 text-sm font-medium short:mt-3">Para empezar</h3>
      <ul className="mt-2 flex flex-col items-start gap-2">
        {EJEMPLOS.map((e) => (
          <li key={e} className="max-w-full">
            <Button
              variant="outline"
              className="h-auto min-h-11 justify-start py-2 text-left font-normal whitespace-normal"
              disabled={deshabilitado}
              onClick={() => alElegir(e)}
            >
              {e}
            </Button>
          </li>
        ))}
      </ul>
    </div>
  )
}
