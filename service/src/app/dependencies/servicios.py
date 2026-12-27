"""Un solo cliente de cada servicio para toda la app. En las pruebas se reemplazan por simulados."""
from functools import lru_cache

from app.clients.datos import DatosClient
from app.clients.ollama import OllamaClient
from app.clients.pronostico import PronosticoClient
from app.clients.stt import SttWhisper
from app.clients.tts import TtsPiper
from app.core import config
from app.core.database import SessionLocal


@lru_cache(maxsize=1)
def get_ollama() -> OllamaClient:
    return OllamaClient(config.OLLAMA_URL, config.OLLAMA_MODELO, config.OLLAMA_TIMEOUT_SEGUNDOS,
                        config.OLLAMA_TEMPERATURA)


@lru_cache(maxsize=1)
def get_pronostico() -> PronosticoClient:
    return PronosticoClient(config.PRONOSTICO_URL, config.PRONOSTICO_TIMEOUT_SEGUNDOS)


@lru_cache(maxsize=1)
def get_datos() -> DatosClient:
    return DatosClient(config.DATOS_URL, config.DATOS_TIMEOUT_SEGUNDOS)


@lru_cache(maxsize=1)
def get_stt() -> SttWhisper:
    return SttWhisper(config.WHISPER_MODELO, config.WHISPER_DISPOSITIVO, config.MODELOS_DIR / "whisper",
                      config.WHISPER_BEAM)


@lru_cache(maxsize=1)
def get_tts() -> TtsPiper:
    return TtsPiper(config.PIPER_VOZ, config.MODELOS_DIR)


def get_abrir_sesion():
    """Fábrica de sesiones cortas para el WebSocket (no se retiene conexión mientras piensa el modelo)."""
    return SessionLocal
