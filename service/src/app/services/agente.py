"""El agente: ciclo de "tool calling" en streaming.

Genera eventos ("primer_token"), ("texto", trozo), ("herramienta", {...}) y ("herramienta_fin", {...}).
No sabe nada de audio, WebSocket ni base de datos.
"""
import re
import time
from collections.abc import AsyncIterator
from datetime import date

from app.clients.ollama import OllamaClient
from app.services.herramientas import DEFINICIONES, Herramientas
from app.services.prompts import LIMITE_ALCANZADO, SIN_DATO, SISTEMA, USA_LA_HERRAMIENTA
from app.utils.cifras import sin_respaldo
from app.utils.hablado import _MESES
from app.utils.limpieza import limpiar


# Preguntas que solo se pueden contestar consultando: el modelo pequeño a veces responde "de memoria".
# "No existe / no tenemos ese producto" dicho sin consultar: el modelo no sabe de memoria qué se vende.
NIEGA_PRODUCTO = re.compile(r"no (existe|tenemos|vendemos|manejamos|est[aá] en|figura|aparece)|no .{0,30}cat[aá]logo",
                            re.IGNORECASE)
REVISA_EL_CATALOGO = ("(Recordatorio del sistema) No sabes de memoria qué productos existen. Llama a "
                      "consultar_pronostico con el nombre del producto tal como lo dije antes de responder.")
PIDE_DATOS = re.compile(r"vender|vendi|vendemos|vender[aá]|pron[oó]stic|cu[aá]nt[oa]s?\b|producto|unidades", re.IGNORECASE)


def armar_sistema(catalogo: dict | None, hoy: date | None = None) -> str:
    hoy = hoy or date.today()
    categorias = tiendas = "no disponibles ahora"
    if catalogo:
        categorias = ", ".join(catalogo["categorias"])
        tiendas = ", ".join(t["nombre"] for t in catalogo["tiendas"])
    return SISTEMA.format(hoy=f"{hoy.day} de {_MESES[hoy.month - 1]} de {hoy.year}",
                          categorias=categorias, tiendas=tiendas)


async def responder(pregunta: str, historial: list[tuple[str, str, list[dict]]], ollama: OllamaClient,
                    herramientas: Herramientas, sistema: str, max_pasos: int) -> AsyncIterator[tuple]:
    """historial: (pregunta, respuesta, herramientas usadas) de los turnos anteriores."""
    mensajes: list[dict] = [{"role": "system", "content": sistema}]
    fuentes = [pregunta]  # de dónde puede salir una cifra legítima
    for anterior, respuesta, usadas in historial:
        mensajes.append({"role": "user", "content": anterior})
        # Con sus consultas: si el modelo solo ve respuestas con cifras, aprende a contestar sin consultar.
        if usadas:
            mensajes.append({"role": "assistant", "content": "", "tool_calls": [
                {"function": {"name": u["nombre"], "arguments": u["argumentos"]}} for u in usadas]})
            mensajes += [{"role": "tool", "tool_name": u["nombre"], "content": u["resumen"]} for u in usadas]
        mensajes.append({"role": "assistant", "content": respuesta})
        fuentes += [anterior, respuesta] + [u["resumen"] for u in usadas]
    mensajes.append({"role": "user", "content": pregunta})

    pasos = 0
    primero = True
    insistido = False
    # max_pasos rondas con herramientas, un recordatorio y una última sin ellas: el ciclo siempre termina.
    for ronda in range(max_pasos + 2):
        ofrecidas = DEFINICIONES if pasos < max_pasos and ronda <= max_pasos else None
        contenido, llamadas = "", []
        async for trozo in ollama.chat(mensajes, ofrecidas):
            if primero:
                primero = False
                yield ("primer_token",)
            llamadas += trozo["llamadas"]
            if trozo["contenido"]:
                texto = limpiar(trozo["contenido"])
                contenido += texto
                if pasos:  # ya consultó: se habla mientras genera
                    yield "texto", texto
        if not llamadas or ofrecidas is None:
            if not pasos:
                # Sin consultar nada, se revisa la respuesta entera antes de decirla.
                inventadas = sin_respaldo(contenido, fuentes)
                niega = PIDE_DATOS.search(pregunta) and NIEGA_PRODUCTO.search(contenido)
                if not insistido and ofrecidas is not None and (inventadas or PIDE_DATOS.search(pregunta)):
                    insistido = True
                    mensajes += [{"role": "assistant", "content": contenido},
                                 {"role": "user", "content": REVISA_EL_CATALOGO if niega else USA_LA_HERRAMIENTA}]
                    continue
                # Si insiste en negar sin haber consultado, puede que Whisper entendiera mal el nombre:
                # mejor pedir que lo repita que afirmar algo que no revisó.
                yield "texto", SIN_DATO if (inventadas or niega) else contenido
            return
        if pasos and contenido:
            yield "texto", "\n"  # no pegar lo dicho antes de consultar con la respuesta
        mensajes.append({
            "role": "assistant",
            "content": contenido,
            "tool_calls": [{"function": {"name": c["nombre"], "arguments": c["argumentos"]}} for c in llamadas],
        })
        for llamada in llamadas:
            nombre = llamada["nombre"][:50]
            argumentos = llamada["argumentos"] if isinstance(llamada["argumentos"], dict) else {}
            argumentos = herramientas.depurar(nombre, limpiar(argumentos))
            if pasos >= max_pasos:
                mensajes.append({"role": "tool", "tool_name": nombre, "content": LIMITE_ALCANZADO})
                continue
            pasos += 1
            yield "herramienta", {"nombre": nombre, "argumentos": argumentos}
            t0 = time.monotonic()
            resultado = await herramientas.ejecutar(nombre, argumentos)
            yield "herramienta_fin", limpiar({
                "nombre": nombre, "argumentos": argumentos, "ms": round((time.monotonic() - t0) * 1000),
                "ok": resultado.ok, "resumen": resultado.resumen,
            })
            mensajes.append({"role": "tool", "tool_name": nombre, "content": resultado.para_modelo})
