"""Conversaciones: guardarlas y atender un turno (voz o texto) enviando audio frase por frase."""
import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.clients.ollama import OllamaClient
from app.clients.pronostico import PronosticoClient
from app.clients.stt import SttWhisper
from app.clients.tts import TtsPiper
from app.core import config
from app.exceptions.base import AppException
from app.exceptions.conversaciones import ConversacionNotFoundException
from app.exceptions.herramientas import HerramientaError
from app.models.conversacion import Conversacion
from app.models.turno import Turno
from app.services import agente
from app.services.herramientas import Herramientas
from app.services.prompts import DEMORA, SIN_RESPUESTA
from app.utils.frases import CortadorFrases
from app.utils.hablado import hablar
from app.utils.limpieza import limpiar

logger = logging.getLogger(__name__)

TITULO_INICIAL = "Nueva conversación"
INTERRUMPIDA = "(respuesta interrumpida)"


# --- REST ---------------------------------------------------------------------------------------

def listar(db: Session, limite: int) -> list[dict]:
    total = select(func.count(Turno.id)).where(Turno.id_conversacion == Conversacion.id).scalar_subquery()
    filas = db.execute(
        # Las abiertas sin ninguna pregunta (una pestaña recién abierta) no aparecen en el historial.
        select(Conversacion, total).where(Conversacion.estado == "ACTIVA", total > 0)
        .order_by(Conversacion.id.desc()).limit(limite)
    ).all()
    return [{"id": c.id, "titulo": c.titulo, "creado_en": c.creado_en, "turnos": n} for c, n in filas]


def obtener(db: Session, id_conversacion: int) -> Conversacion:
    conversacion = db.scalar(
        select(Conversacion).where(Conversacion.id == id_conversacion).options(selectinload(Conversacion.turnos))
    )
    if conversacion is None:
        raise ConversacionNotFoundException(id_conversacion)
    return conversacion


def cambiar_estado(db: Session, id_conversacion: int, estado: str) -> Conversacion:
    conversacion = obtener(db, id_conversacion)
    conversacion.estado = estado
    db.commit()
    return conversacion


# --- WebSocket: sesiones cortas (corren en hilos) -------------------------------------------------

def abrir(abrir_sesion: Callable, id_conversacion: int | None) -> int:
    """Retoma una conversación activa; si no se indica, no existe o está anulada, crea una nueva."""
    with abrir_sesion() as db:
        conversacion = db.get(Conversacion, id_conversacion) if id_conversacion else None
        if conversacion is None or conversacion.estado != "ACTIVA":
            conversacion = Conversacion(titulo=TITULO_INICIAL)
            db.add(conversacion)
        db.commit()
        return conversacion.id


def historial(abrir_sesion: Callable, id_conversacion: int) -> list[tuple[str, str, list[dict]]]:
    with abrir_sesion() as db:
        turnos = db.scalars(
            select(Turno).where(Turno.id_conversacion == id_conversacion, Turno.texto_respuesta != INTERRUMPIDA)
            .order_by(Turno.id.desc()).limit(config.AGENTE_TURNOS_HISTORIAL)
        ).all()[::-1]
        pares = [(t.texto_usuario, t.texto_respuesta, t.herramientas) for t in turnos]
        db.commit()
    return pares


def guardar(abrir_sesion: Callable, id_conversacion: int, datos: dict) -> int:
    with abrir_sesion() as db:
        conversacion = db.get(Conversacion, id_conversacion)
        if conversacion.titulo == TITULO_INICIAL:
            conversacion.titulo = datos["texto_usuario"][:80]
        turno = Turno(id_conversacion=id_conversacion, **limpiar(datos))
        db.add(turno)
        db.commit()
        return turno.id


# --- El turno -------------------------------------------------------------------------------------

@dataclass
class Servicios:
    ollama: OllamaClient
    stt: SttWhisper
    tts: TtsPiper
    pronostico: PronosticoClient
    herramientas: Herramientas
    abrir_sesion: Callable


@dataclass
class Turno_:
    """Lo que se va juntando de un turno mientras se responde."""
    inicio: float
    origen: str
    texto: str = ""
    frases: list[str] = field(default_factory=list)
    herramientas: list[dict] = field(default_factory=list)
    stt_ms: int | None = None
    llm_primer_token_ms: int | None = None
    primer_audio_ms: int | None = None
    segundos_audio: float | None = None

    def ms(self, desde: float | None = None) -> int:
        return round((time.monotonic() - (desde or self.inicio)) * 1000)

    def datos(self, respuesta: str) -> dict:
        return {
            "texto_usuario": self.texto, "origen": self.origen, "texto_respuesta": respuesta,
            "herramientas": self.herramientas, "stt_ms": self.stt_ms,
            "llm_primer_token_ms": self.llm_primer_token_ms, "primer_audio_ms": self.primer_audio_ms,
            "total_ms": self.ms(), "segundos_audio": self.segundos_audio,
        }


Enviar = Callable[..., Awaitable[None]]  # enviar(dict) → JSON; enviar(bytes) → binario


async def responder_turno(servicios: Servicios, enviar: Enviar, id_conversacion: int,
                          texto: str | None = None, audio: bytes | None = None) -> None:
    """Atiende un turno completo. Si se cancela la tarea, guarda lo que alcanzó a decir."""
    turno = Turno_(inicio=time.monotonic(), origen="texto" if audio is None else "voz", texto=texto or "")
    guardado = False
    try:
        if audio is not None:
            turno.segundos_audio = round(len(audio) / 32000, 2)
            turno.texto = limpiar(await asyncio.to_thread(servicios.stt.transcribir, audio)) if audio else ""
            turno.stt_ms = turno.ms()
            turno.texto = turno.texto[:config.TEXTO_MAX_CARACTERES]
            await enviar({"tipo": "transcripcion", "texto": turno.texto, "ms": turno.stt_ms})
            if not turno.texto:
                await enviar(error("AUDIO_SIN_VOZ", "No escuché ninguna voz. Intenta de nuevo."))
                return

        await _generar(servicios, enviar, id_conversacion, turno)
        respuesta = " ".join(turno.frases)
        datos = turno.datos(respuesta)
        guardado = True
        turno_id = await asyncio.shield(asyncio.to_thread(guardar, servicios.abrir_sesion, id_conversacion, datos))
        metricas = {n: datos[n] for n in
                    ("stt_ms", "llm_primer_token_ms", "primer_audio_ms", "total_ms", "segundos_audio")}
        await enviar({"tipo": "respuesta", "texto": respuesta, "turno_id": turno_id, "metricas": metricas})
    except asyncio.CancelledError:
        if turno.texto and not guardado:
            await _guardar_parcial(servicios, id_conversacion, turno, " ".join(turno.frases) or INTERRUMPIDA)
        raise
    except AppException as e:
        await enviar(error(e.codigo, e.message))
        if turno.texto and not guardado:
            await _guardar_parcial(servicios, id_conversacion, turno, INTERRUMPIDA)
    except Exception:
        logger.exception("Error respondiendo un turno de la conversación %s", id_conversacion)
        with contextlib.suppress(Exception):
            await enviar(error("ERROR_INTERNO", "Ocurrió un error inesperado al responder."))


async def _guardar_parcial(servicios: Servicios, id_conversacion: int, turno: Turno_, respuesta: str) -> None:
    try:
        await asyncio.shield(asyncio.to_thread(
            guardar, servicios.abrir_sesion, id_conversacion, turno.datos(respuesta)))
    except Exception:
        logger.exception("No se pudo guardar el turno interrumpido")


async def _generar(servicios: Servicios, enviar: Enviar, id_conversacion: int, turno: Turno_) -> None:
    """El modelo produce frases en una tarea; aquí se sintetizan y envían en orden, a la par."""
    anteriores = await asyncio.to_thread(historial, servicios.abrir_sesion, id_conversacion)
    try:
        catalogo = await servicios.pronostico.catalogo()
    except HerramientaError:
        catalogo = None
    sistema = agente.armar_sistema(catalogo)
    servicios.herramientas.dicho = " ".join([t for par in anteriores for t in par[:2]] + [turno.texto])
    cola: asyncio.Queue = asyncio.Queue()
    empezo_llm = time.monotonic()

    async def producir():
        cortador = CortadorFrases(config.FRASE_MAX_CARACTERES)
        dicho = False
        try:
            async with asyncio.timeout(config.AGENTE_MAX_SEGUNDOS):
                eventos = agente.responder(turno.texto, anteriores, servicios.ollama, servicios.herramientas,
                                           sistema, config.AGENTE_MAX_PASOS)
                async with contextlib.aclosing(eventos):
                    async for evento in eventos:
                        if evento[0] == "primer_token":
                            turno.llm_primer_token_ms = turno.ms(empezo_llm)
                        elif evento[0] == "texto":
                            for frase in cortador.agregar(evento[1]):
                                dicho = True
                                cola.put_nowait(("frase", frase))
                        else:
                            cola.put_nowait(evento)
                for frase in cortador.resto():
                    dicho = True
                    cola.put_nowait(("frase", frase))
            if not dicho:
                cola.put_nowait(("frase", SIN_RESPUESTA))
        except TimeoutError:
            cola.put_nowait(("frase", DEMORA))
        finally:
            cola.put_nowait(None)

    productor = asyncio.create_task(producir())
    try:
        while (evento := await cola.get()) is not None:
            tipo, dato = evento
            if tipo == "herramienta":
                await enviar({"tipo": "herramienta", **dato})
            elif tipo == "herramienta_fin":
                turno.herramientas.append(dato)
                await enviar({"tipo": "herramienta_fin",
                              **{k: dato[k] for k in ("nombre", "ms", "ok", "resumen")}})
            else:
                indice = len(turno.frases)
                voz = hablar(dato)
                # La síntesis va antes del aviso: así cada "frase" llega junto con su audio.
                wav = await asyncio.to_thread(servicios.tts.sintetizar, voz or dato)
                turno.frases.append(dato)
                await enviar({"tipo": "frase", "indice": indice, "texto": dato}, wav)
                if turno.primer_audio_ms is None:
                    turno.primer_audio_ms = turno.ms()
        await productor  # aquí salen sus errores (Ollama caído)
    finally:
        productor.cancel()
        with contextlib.suppress(BaseException):
            await productor


def error(codigo: str, detalle: str) -> dict:
    return {"tipo": "error", "code": codigo, "detail": detalle}
