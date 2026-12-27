"""Vocabulario del negocio para Whisper (`initial_prompt`): nombres del catálogo del pronóstico."""
import asyncio
import logging

from app.clients.pronostico import PronosticoClient
from app.clients.stt import SttWhisper
from app.exceptions.herramientas import HerramientaError

logger = logging.getLogger(__name__)

# Whisper solo atiende a los últimos ~220 tokens del prompt: se acota el texto.
MAXIMO_CARACTERES = 600


def armar(catalogo: dict) -> str:
    cierre = (" Tiendas: " + ", ".join(t["nombre"] for t in catalogo["tiendas"])
              + ". Categorías: " + ", ".join(catalogo["categorias"]) + "."
              # Verbos de pedidos que el asistente debe rechazar: sin ellos "Borra" se oía "Vora".
              + " Pedidos: consulta, borra, elimina, modifica.")
    nombres: list[str] = []
    largo = len(cierre)
    for producto in catalogo["productos"]:
        nombre = producto["nombre"]
        if largo + len(nombre) + 2 > MAXIMO_CARACTERES:
            continue
        nombres.append(nombre)
        largo += len(nombre) + 2
    return "Productos: " + ", ".join(nombres) + "." + cierre


async def cargar(stt: SttWhisper, pronostico: PronosticoClient, espera: float = 30) -> None:
    """Si el pronóstico todavía no responde, se reintenta cada cierto tiempo."""
    while True:
        try:
            stt.vocabulario = armar(await pronostico.catalogo())
            logger.info("Vocabulario de Whisper cargado del catálogo")
            return
        except (HerramientaError, KeyError, TypeError):
            await asyncio.sleep(espera)
