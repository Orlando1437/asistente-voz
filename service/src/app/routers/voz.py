"""WebSocket /ws/conversacion (ver docs/contrato-api.md)."""
import asyncio
import contextlib
import logging

from fastapi import APIRouter, Depends, WebSocket
from pydantic import ValidationError

from app.clients.datos import DatosClient
from app.clients.ollama import OllamaClient
from app.clients.pronostico import PronosticoClient
from app.clients.stt import SttWhisper
from app.clients.tts import TtsPiper
from app.core import config
from app.dependencies.servicios import (
    get_abrir_sesion,
    get_datos,
    get_ollama,
    get_pronostico,
    get_stt,
    get_tts,
)
from app.schemas.voz import Cancelar, FinAudio, Inicio, MensajeCliente, Texto
from app.services import conversacion_service
from app.services.conversacion_service import Servicios, error
from app.services.herramientas import Herramientas

logger = logging.getLogger(__name__)
router = APIRouter()

INVALIDOS_MAXIMOS = 5  # seguidos: al llegar se cierra la conexión
MENSAJE_TEXTO_MAXIMO = 16000


class _Sesion:
    """Estado de una conexión: audio acumulado y la respuesta en curso."""

    def __init__(self, ws: WebSocket, servicios: Servicios):
        self.ws = ws
        self.servicios = servicios
        self.conversacion_id: int | None = None
        self.audio = bytearray()
        self.descartando = False  # audio demasiado largo: se ignora hasta fin_audio
        self.tarea: asyncio.Task | None = None
        self.invalidos = 0
        self._candado = asyncio.Lock()

    async def enviar(self, mensaje: dict, binario: bytes | None = None) -> None:
        async with self._candado:  # así nada se cuela entre una "frase" y su WAV
            await self.ws.send_json(mensaje)
            if binario is not None:
                await self.ws.send_bytes(binario)

    async def cancelar(self) -> bool:
        """Detiene la respuesta en curso y espera a que termine. True si había una."""
        tarea, self.tarea = self.tarea, None
        if tarea is None or tarea.done():
            return False
        tarea.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await tarea
        return True

    async def responder(self, **turno) -> None:
        if await self.cancelar():
            await self.enviar({"tipo": "cancelado"})
        self.tarea = asyncio.create_task(conversacion_service.responder_turno(
            self.servicios, self.enviar, self.conversacion_id, **turno))

    async def invalido(self, detalle: str) -> bool:
        """Avisa. Devuelve False si ya son demasiados y hay que cerrar."""
        self.invalidos += 1
        await self.enviar(error("MENSAJE_INVALIDO", detalle))
        return self.invalidos < INVALIDOS_MAXIMOS

    async def recibir_audio(self, trozo: bytes) -> bool:
        if self.conversacion_id is None:
            return await self.invalido("Primero envía el mensaje «inicio».")
        if len(trozo) % 2:
            return await self.invalido("El audio debe ser PCM de 16 bits.")
        if self.descartando:
            return True
        if len(self.audio) + len(trozo) > config.AUDIO_MAX_SEGUNDOS * 32000:
            self.audio.clear()
            self.descartando = True
            await self.enviar(error("AUDIO_MUY_LARGO",
                                    f"El audio supera los {config.AUDIO_MAX_SEGUNDOS:g} segundos por turno."))
            return True
        self.audio += trozo
        self.invalidos = 0
        return True

    async def recibir_texto(self, crudo: str) -> bool:
        if len(crudo) > MENSAJE_TEXTO_MAXIMO:
            return await self.invalido("El mensaje es demasiado grande.")
        try:
            mensaje = MensajeCliente.validate_json(crudo)
        except ValidationError:
            return await self.invalido("Mensaje no reconocido.")

        if isinstance(mensaje, Inicio):
            await self.cancelar()
            self.audio.clear()
            self.descartando = False
            abierta = await asyncio.to_thread(
                conversacion_service.abrir, self.servicios.abrir_sesion, mensaje.conversacion_id)
            if abierta != self.conversacion_id:
                self.servicios.herramientas = Herramientas(
                    self.servicios.pronostico, self.servicios.herramientas.datos)
            self.conversacion_id = abierta
            await self.enviar({"tipo": "listo", "conversacion_id": abierta})
        elif self.conversacion_id is None:
            return await self.invalido("Primero envía el mensaje «inicio».")
        elif isinstance(mensaje, FinAudio):
            if self.descartando:
                self.descartando = False
            else:
                audio = bytes(self.audio)
                self.audio.clear()
                await self.responder(audio=audio)
        elif isinstance(mensaje, Texto):
            texto = " ".join(mensaje.texto.replace("\x00", "").split())
            if not texto or len(texto) > config.TEXTO_MAX_CARACTERES:
                return await self.invalido(
                    f"La pregunta debe tener entre 1 y {config.TEXTO_MAX_CARACTERES} caracteres.")
            await self.responder(texto=texto)
        elif isinstance(mensaje, Cancelar):
            await self.cancelar()
            # Lo que se estaba grabando se descarta: no debe pegarse al turno siguiente.
            self.audio.clear()
            self.descartando = False
            await self.enviar({"tipo": "cancelado"})
        self.invalidos = 0
        return True


@router.websocket("/ws/conversacion")
async def conversacion(
    ws: WebSocket,
    ollama: OllamaClient = Depends(get_ollama),
    stt: SttWhisper = Depends(get_stt),
    tts: TtsPiper = Depends(get_tts),
    pronostico: PronosticoClient = Depends(get_pronostico),
    datos: DatosClient = Depends(get_datos),
    abrir_sesion=Depends(get_abrir_sesion),
):
    # CORS no protege los WebSocket: cualquier página abierta en el navegador podría conectarse.
    origen = ws.headers.get("origin")
    if origen is not None and origen not in config.CORS_ORIGINS:
        await ws.close(code=1008)
        return
    await ws.accept()
    sesion = _Sesion(ws, Servicios(ollama, stt, tts, pronostico, Herramientas(pronostico, datos), abrir_sesion))
    try:
        while True:
            evento = await ws.receive()
            if evento["type"] == "websocket.disconnect":
                break
            if evento.get("bytes") is not None:
                seguir = await sesion.recibir_audio(evento["bytes"])
            else:
                seguir = await sesion.recibir_texto(evento.get("text") or "")
            if not seguir:
                await ws.close(code=1008)
                break
    except Exception:
        logger.exception("Error en el WebSocket")
        with contextlib.suppress(Exception):
            await sesion.enviar(error("ERROR_INTERNO", "Ocurrió un error inesperado."))
            await ws.close(code=1011)
    finally:
        await sesion.cancelar()
