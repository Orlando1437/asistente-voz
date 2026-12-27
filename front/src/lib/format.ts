const segundos = new Intl.NumberFormat('es-PE', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const entero = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 0 })

/** 180 → "180 ms"; 1800 → "1,8 s". Decimal con coma, como se lee en español. */
export function duracion(ms: number | null | undefined): string | null {
  if (typeof ms !== 'number' || !Number.isFinite(ms) || ms < 0) return null
  if (ms < 1000) return `${entero.format(ms)} ms`
  return `${segundos.format(ms / 1000).replace('.', ',')} s`
}

export function fecha(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const hoy = new Date()
  const mismoDia = d.toDateString() === hoy.toDateString()
  return new Intl.DateTimeFormat(
    'es-PE',
    mismoDia ? { hour: '2-digit', minute: '2-digit' } : { day: 'numeric', month: 'short' },
  ).format(d)
}

const HERRAMIENTAS: Record<string, string> = {
  consultar_pronostico: 'el pronóstico de ventas',
  consultar_ventas: 'los datos de ventas',
}

export function nombreHerramienta(nombre: string): string {
  return HERRAMIENTAS[nombre] ?? nombre.replace(/_/g, ' ')
}
