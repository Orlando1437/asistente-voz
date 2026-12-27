"""Las dos herramientas del modelo. Ambas son de solo consulta."""
import logging
from dataclasses import dataclass
from datetime import date, timedelta

from app.clients.datos import DatosClient
from app.clients.pronostico import PronosticoClient
from app.exceptions.herramientas import HerramientaError
from app.utils.hablado import _MESES, redondear, redondear_montos
from app.utils.limpieza import limpiar
from app.utils.nombres import buscar, mencionado

logger = logging.getLogger(__name__)

DEFINICIONES = [
    {"type": "function", "function": {
        "name": "consultar_pronostico",
        "description": "Pronóstico de ventas FUTURAS en unidades. Sin producto, categoría ni tienda da el total "
                       "y los productos que más se venderán.",
        "parameters": {"type": "object", "properties": {
            "producto": {"type": "string", "description": "Nombre de un producto, ej. 'Teclado K5'"},
            "categoria": {"type": "string", "description": "Categoría, ej. 'Laptops'"},
            "tienda": {"type": "string", "description": "Tienda, ej. 'Miraflores' o 'online'"},
            "semanas": {"type": "integer", "description": "Semanas hacia adelante, de 1 a 12. Un mes son 4."},
        }},
    }},
    {"type": "function", "function": {
        "name": "consultar_ventas",
        "description": "Ventas PASADAS y datos registrados (2025 y 2026): montos en soles, clientes, vendedores, "
                       "márgenes, rankings.",
        "parameters": {"type": "object", "properties": {
            "pregunta": {"type": "string", "description": "Pregunta completa en español"},
        }, "required": ["pregunta"]},
    }},
]


@dataclass
class Resultado:
    ok: bool
    para_modelo: str
    resumen: str


def _fallo(mensaje: str, resumen: str | None = None) -> Resultado:
    return Resultado(False, f"ERROR: {mensaje} No des ninguna cifra sobre esto.", (resumen or mensaje)[:200])


def _fecha(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} de {_MESES[d.month - 1]} de {d.year}"


def _anterior(fila: dict) -> str:
    antes, variacion = fila.get("mismo_periodo_anio_pasado"), fila.get("variacion")
    if antes is None or variacion is None:
        return ""
    sentido = "más" if variacion >= 0 else "menos"
    return f" En las mismas semanas del año pasado fueron {antes} ({abs(round(variacion * 100))} % {sentido} ahora)."


class Herramientas:
    """Se crea una por conversación: recuerda la conversación abierta en asistente-datos-ia."""

    def __init__(self, pronostico: PronosticoClient, datos: DatosClient):
        self.pronostico = pronostico
        self.datos = datos
        self._conversacion_datos: int | None = None
        # Lo dicho en la conversación; lo pone el servicio antes de cada turno (None = no se filtra).
        self.dicho: str | None = None

    def depurar(self, nombre: str, argumentos: dict) -> dict:
        """Quita los argumentos vacíos y los filtros que el modelo agregó sin que nadie los nombrara."""
        if nombre != "consultar_pronostico":
            return argumentos
        vacios = ("", "none", "null", "nil", "undefined", "n/a", "todas", "todos", "cualquiera")
        limpios = {k: v for k, v in argumentos.items()
                   if v is not None and str(v).lower().strip("<>[]()- ") not in vacios}
        if self.dicho is not None:
            for filtro in ("tienda", "categoria"):
                if filtro in limpios and not mencionado(str(limpios[filtro]), self.dicho):
                    del limpios[filtro]
        return limpios

    async def ejecutar(self, nombre: str, argumentos: dict) -> Resultado:
        if not isinstance(argumentos, dict):
            return _fallo("Argumentos inválidos.")
        try:
            if nombre == "consultar_pronostico":
                return await self._pronostico(argumentos)
            if nombre == "consultar_ventas":
                return await self._ventas(argumentos)
            return _fallo(f"No existe la herramienta {nombre[:50]}. Solo puedes consultar.")
        except HerramientaError as e:
            return _fallo(str(e))
        except Exception:
            logger.exception("Falló la herramienta %s", nombre)
            return _fallo("La consulta falló por un error inesperado.")

    async def _ventas(self, argumentos: dict) -> Resultado:
        pregunta = " ".join(str(argumentos.get("pregunta") or "").split())[:1000]
        if len(pregunta) < 3:
            return _fallo("Falta la pregunta.")
        if self._conversacion_datos is None:
            self._conversacion_datos = await self.datos.crear_conversacion()
        texto = limpiar(await self.datos.preguntar(self._conversacion_datos, pregunta)).replace("*", "").strip()
        primera = " ".join(texto.split())
        return Resultado(True, f"Respuesta del sistema de ventas:\n{redondear_montos(texto[:1500])}",
                         primera if len(primera) <= 160 else primera[:157] + "…")

    async def _pronostico(self, argumentos: dict) -> Resultado:
        argumentos = self.depurar("consultar_pronostico", argumentos)

        def texto(nombre: str) -> str | None:
            return str(argumentos.get(nombre) or "").strip()[:80] or None

        try:
            semanas = min(12, max(1, int(argumentos.get("semanas") or 4)))
        except (TypeError, ValueError, OverflowError):
            semanas = 4
        producto, categoria, tienda = texto("producto"), texto("categoria"), texto("tienda")
        catalogo = await self.pronostico.catalogo()

        fila_tienda = None
        if tienda:
            tiendas = {t["nombre"]: t for t in catalogo["tiendas"]}
            # "Lima" o "la tienda de Arequipa": también vale la ciudad si es única.
            hallados = buscar(tienda, list(tiendas)) or [
                t["nombre"] for t in catalogo["tiendas"] if buscar(tienda, [t["ciudad"]])]
            if len(hallados) != 1:
                lista = ", ".join(hallados or tiendas)
                return _fallo(f"No hay una sola tienda que sea «{tienda}». Tiendas posibles: {lista}.",
                              f"Tienda «{tienda}» no identificada")
            fila_tienda = tiendas[hallados[0]]

        fila_producto = None
        if producto:
            productos = {p["nombre"]: p for p in catalogo["productos"]}
            hallados = buscar(producto, list(productos))
            if not hallados and (como_categoria := buscar(producto, catalogo["categorias"])):
                categoria, producto = como_categoria[0], None
            elif not hallados:
                return _fallo(f"No existe ningún producto llamado «{producto}» en el catálogo.",
                              f"Producto «{producto}» no encontrado")
            elif len(hallados) > 1:
                lista = ", ".join(hallados)
                return Resultado(True, f"Hay varios productos parecidos a «{producto}»: {lista}. "
                                       "Pregunta a la persona cuál de ellos quiere.", f"Varios parecidos: {lista}"[:200])
            else:
                fila_producto = productos[hallados[0]]
                if not fila_producto.get("vigente", True):
                    nombre = fila_producto["nombre"]
                    return _fallo(f"{nombre} está descontinuado y no tiene pronóstico.", f"{nombre}: descontinuado")

        nombre_categoria = None
        if categoria and not fila_producto:
            hallados = buscar(categoria, catalogo["categorias"])
            if len(hallados) != 1:
                return _fallo(f"No existe la categoría «{categoria}». Categorías: {', '.join(catalogo['categorias'])}.",
                              f"Categoría «{categoria}» no encontrada")
            nombre_categoria = hallados[0]

        tienda_id = fila_tienda["id"] if fila_tienda else None
        donde = f"en {fila_tienda['nombre']}" if fila_tienda else "en todas las tiendas"
        primero = await self.pronostico.resumen("categoria", tienda_id=tienda_id)
        inicio = date.fromisoformat(primero["desde"])
        hasta = (inicio + timedelta(days=7 * semanas - 1)).isoformat()
        periodo = (f"próximas {semanas} semanas, del {_fecha(primero['desde'])} al {_fecha(hasta)}"
                   if semanas > 1 else f"la semana del {_fecha(primero['desde'])} al {_fecha(hasta)}")
        encabezado = f"Pronóstico {donde}, {periodo}."

        async def filas(agrupar: str, **filtros) -> list[dict]:
            datos = await self.pronostico.resumen(agrupar, hasta=hasta, tienda_id=tienda_id, **filtros)
            return datos["filas"]

        def cifra(fila: dict) -> str:
            return (f"unas {redondear(fila['p50'])} unidades "
                    f"(entre {redondear(fila['p10'])} y {redondear(fila['p90'])})")

        if fila_producto:
            nombre = fila_producto["nombre"]
            encontrada = next((f for f in await filas("producto", categoria=fila_producto["categoria"])
                               if f["id"] == fila_producto["id"]), None)
            if not encontrada:
                return _fallo(f"No hay pronóstico para {nombre}.")
            return Resultado(True, f"{encabezado}\n{nombre}: {cifra(encontrada)}.{_anterior(encontrada)}",
                             f"{nombre}: {round(encontrada['p50'])} unidades en {semanas} semanas")

        categorias = await filas("categoria")
        if nombre_categoria:
            encontrada = next((f for f in categorias if f["nombre"] == nombre_categoria), None)
            if not encontrada:
                return _fallo(f"No hay pronóstico para {nombre_categoria}.")
            mejores = await filas("producto", categoria=nombre_categoria, limite=3)
            detalle = ", ".join(f"{f['nombre']} {redondear(f['p50'])}" for f in mejores)
            return Resultado(
                True, f"{encabezado}\nCategoría {nombre_categoria}: {cifra(encontrada)}.{_anterior(encontrada)}\n"
                      f"Productos que más se venderán en la categoría: {detalle}.",
                f"{nombre_categoria}: {round(encontrada['p50'])} unidades en {semanas} semanas")

        total = round(sum(f["p50"] for f in categorias))
        lineas = [encabezado, f"Total: unas {redondear(total)} unidades."]
        antes = sum(f.get("mismo_periodo_anio_pasado") or 0 for f in categorias)
        if antes:
            lineas.append(_anterior({"mismo_periodo_anio_pasado": antes, "variacion": total / antes - 1}).strip())
        lineas.append("Por categoría: " + ", ".join(f"{f['nombre']} {redondear(f['p50'])}" for f in categorias) + ".")
        lineas.append("Productos que más se venderán: " + ", ".join(
            f"{f['nombre']} {redondear(f['p50'])}" for f in await filas("producto", limite=5)) + ".")
        if not fila_tienda:
            lineas.append("Por tienda: " + ", ".join(
                f"{f['nombre']} {redondear(f['p50'])}" for f in await filas("tienda")) + ".")
        return Resultado(True, "\n".join(lineas), f"Total {donde}: {total} unidades en {semanas} semanas")
