import os
from pathlib import Path

from dotenv import load_dotenv

# En local se lee src/.env; en Docker las variables vienen de docker-compose.yml.
# No pisa variables que ya existan (así las pruebas pueden usar otra base).
load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def _requerida(nombre: str) -> str:
    valor = os.getenv(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre} (ver src/.env.example)")
    return valor


def _con_driver(url: str) -> str:
    """Acepta el enlace "postgresql://..." y le pone el driver psycopg."""
    for prefijo in ("postgres://", "postgresql://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url.removeprefix(prefijo)
    return url


def _url(nombre: str, por_defecto: str) -> str:
    return (os.getenv(nombre) or por_defecto).rstrip("/")


DATABASE_URL: str = _con_driver(_requerida("DATABASE_URL"))

APP_NAME: str = os.getenv("APP_NAME", "asistente-voz")
CORS_ORIGINS: list[str] = [
    o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5172").split(",") if o.strip()
]

# --- Modelo de lenguaje (Ollama) -------------------------------------------------------------
OLLAMA_URL: str = _url("OLLAMA_URL", "http://localhost:11435")
OLLAMA_MODELO: str = os.getenv("OLLAMA_MODELO", "qwen3:8b")
OLLAMA_TIMEOUT_SEGUNDOS: float = float(os.getenv("OLLAMA_TIMEOUT_SEGUNDOS", "60"))
OLLAMA_TEMPERATURA: float = float(os.getenv("OLLAMA_TEMPERATURA", "0.1"))

# --- Voz a texto (faster-whisper) ------------------------------------------------------------
WHISPER_MODELO: str = os.getenv("WHISPER_MODELO", "small")
WHISPER_DISPOSITIVO: str = os.getenv("WHISPER_DISPOSITIVO", "auto").lower()  # auto | cuda | cpu
WHISPER_BEAM: int = int(os.getenv("WHISPER_BEAM", "5"))
# Carpeta con los modelos (la imagen los descarga al construirse).
MODELOS_DIR: Path = Path(os.getenv("MODELOS_DIR") or Path(__file__).resolve().parents[4] / "modelos")

# --- Texto a voz (Piper) ---------------------------------------------------------------------
PIPER_VOZ: str = os.getenv("PIPER_VOZ", "es_MX-claude-high")

# --- Herramientas ----------------------------------------------------------------------------
PRONOSTICO_URL: str = _url("PRONOSTICO_URL", "http://localhost:8007")
PRONOSTICO_TIMEOUT_SEGUNDOS: float = float(os.getenv("PRONOSTICO_TIMEOUT_SEGUNDOS", "15"))
DATOS_URL: str = _url("DATOS_URL", "http://localhost:8035")
DATOS_TIMEOUT_SEGUNDOS: float = float(os.getenv("DATOS_TIMEOUT_SEGUNDOS", "90"))

# --- Límites ---------------------------------------------------------------------------------
AGENTE_MAX_PASOS: int = int(os.getenv("AGENTE_MAX_PASOS", "3"))        # herramientas por turno
AGENTE_MAX_SEGUNDOS: float = float(os.getenv("AGENTE_MAX_SEGUNDOS", "120"))
AGENTE_TURNOS_HISTORIAL: int = int(os.getenv("AGENTE_TURNOS_HISTORIAL", "4"))
AUDIO_MAX_SEGUNDOS: float = float(os.getenv("AUDIO_MAX_SEGUNDOS", "30"))
TEXTO_MAX_CARACTERES: int = int(os.getenv("TEXTO_MAX_CARACTERES", "2000"))
FRASE_MAX_CARACTERES: int = int(os.getenv("FRASE_MAX_CARACTERES", "180"))

ERRORES_URL_BASE: str = os.getenv(
    "ERRORES_URL_BASE", "https://github.com/Orlando1437/asistente-voz/blob/main/docs/errores.md"
)
