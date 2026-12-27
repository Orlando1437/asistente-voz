"""Las pruebas usan la base voz_test (nunca la de trabajo). Whisper, Piper, Ollama y las APIs de las
herramientas son simulados: corren rápido y sin GPU ni internet."""
import io
import os
import time
import wave
from pathlib import Path

from dotenv import dotenv_values

_SRC = Path(__file__).resolve().parents[1]

# Antes de importar la app: apuntar DATABASE_URL a la base de pruebas.
_url = os.environ.get("TEST_DATABASE_URL")
if not _url:
    _base = dotenv_values(_SRC / ".env").get("DATABASE_URL")
    if not _base:
        raise RuntimeError("Define TEST_DATABASE_URL o DATABASE_URL en src/.env (ver .env.example)")
    _url = _base.rsplit("/", 1)[0] + "/voz_test"
if not _url.rsplit("/", 1)[-1].endswith("_test"):
    raise RuntimeError("Las pruebas solo corren contra una base cuyo nombre termine en _test")
os.environ["DATABASE_URL"] = _url
os.environ["CORS_ORIGINS"] = "http://localhost:5172"

import asyncio  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.dependencies import servicios  # noqa: E402
from app.exceptions.herramientas import HerramientaError  # noqa: E402
from app.exceptions.llm import OllamaNoDisponibleException  # noqa: E402
from app.main import app  # noqa: E402


def texto(*trozos: str) -> dict:
    """Respuesta guionada del modelo, entregada en trozos (streaming)."""
    return {"trozos": list(trozos), "llamadas": []}


def llamada(nombre: str, **argumentos) -> dict:
    return {"trozos": [], "llamadas": [{"nombre": nombre, "argumentos": argumentos}]}


class OllamaSimulado:
    modelo = "modelo-simulado"

    def __init__(self):
        self.guion: list[dict] = []
        self.recibidas: list[dict] = []
        self.caido = False
        self.pausa = 0.0  # segundos entre trozos

    async def chat(self, mensajes, herramientas=None):
        if self.caido:
            raise OllamaNoDisponibleException()
        self.recibidas.append({"mensajes": [dict(m) for m in mensajes], "herramientas": herramientas})
        turno = self.guion.pop(0) if self.guion else texto("Respuesta por defecto.")
        for trozo in turno["trozos"]:
            if self.pausa:
                await asyncio.sleep(self.pausa)
            yield {"contenido": trozo, "llamadas": []}
        if turno["llamadas"]:
            yield {"contenido": "", "llamadas": turno["llamadas"]}

    async def precargar(self):
        pass

    async def estado(self):
        return not self.caido


class SttSimulado:
    listo = True
    vocabulario = ""

    def __init__(self):
        self.texto = "¿Cuántos teclados K5 venderemos?"
        self.audios: list[int] = []

    def cargar(self):
        pass

    def transcribir(self, pcm: bytes) -> str:
        self.audios.append(len(pcm))
        return self.texto


class TtsSimulado:
    listo = True

    def __init__(self):
        self.textos: list[str] = []

    def cargar(self):
        pass

    def sintetizar(self, frase: str) -> bytes:
        self.textos.append(frase)
        salida = io.BytesIO()
        with wave.open(salida, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(b"\x00\x00" * 100)
        return salida.getvalue()


PRODUCTOS = [
    {"id": 1, "nombre": "Teclado K5", "categoria": "Accesorios", "vigente": True},
    {"id": 2, "nombre": "Teclado mecánico T7", "categoria": "Gaming", "vigente": True},
    {"id": 3, "nombre": "Pulsar 6", "categoria": "Celulares", "vigente": True},
    {"id": 4, "nombre": "Pulsar 5", "categoria": "Celulares", "vigente": False},
    {"id": 5, "nombre": "Mouse inalámbrico M2", "categoria": "Accesorios", "vigente": True},
]
TIENDAS = [{"id": 1, "nombre": "Lima Centro", "ciudad": "Lima"},
           {"id": 2, "nombre": "Miraflores", "ciudad": "Lima"},
           {"id": 3, "nombre": "Arequipa", "ciudad": "Arequipa"},
           {"id": 5, "nombre": "Tienda online", "ciudad": "Lima"}]
CATEGORIAS = ["Accesorios", "Celulares", "Gaming"]


class PronosticoSimulado:
    def __init__(self):
        self.caido = False
        self.pedidos: list[dict] = []

    async def catalogo(self):
        if self.caido:
            raise HerramientaError("El sistema de pronóstico no está disponible en este momento.")
        return {"productos": PRODUCTOS, "tiendas": TIENDAS, "categorias": CATEGORIAS}

    async def resumen(self, agrupar, **filtros):
        await self.catalogo()
        self.pedidos.append({"agrupar": agrupar, **filtros})

        def fila(identificador, nombre, p50):
            return {"id": identificador, "nombre": nombre, "p50": p50, "p10": p50 - 100, "p90": p50 + 200,
                    "mismo_periodo_anio_pasado": p50 // 2, "variacion": 1.0}

        filas = {"categoria": [fila(None, "Accesorios", 1000), fila(None, "Celulares", 500),
                               fila(None, "Gaming", 200)],
                 "producto": [fila(1, "Teclado K5", 2944), fila(3, "Pulsar 6", 300)],
                 "tienda": [fila(5, "Tienda online", 900)]}[agrupar]
        return {"desde": "2026-12-21", "hasta": filtros.get("hasta") or "2027-01-17", "filas": filas}

    async def estado(self):
        return not self.caido


class DatosSimulado:
    def __init__(self):
        self.caido = False
        self.preguntas: list[tuple[int, str]] = []
        self.creadas = 0
        self.demora = 0.0

    async def crear_conversacion(self):
        if self.caido:
            raise HerramientaError("El sistema de datos de ventas no está disponible en este momento.")
        self.creadas += 1
        return self.creadas

    async def preguntar(self, id_conversacion, pregunta):
        self.preguntas.append((id_conversacion, pregunta))
        await asyncio.sleep(self.demora)
        return "En 2026 se vendieron **S/ 1,234.56**."

    async def estado(self):
        return not self.caido


def _crear_base():
    url = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as con:
        if not con.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}):
            con.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def _base_de_pruebas():
    """Recrea las tablas con las migraciones (así también se prueban)."""
    _crear_base()
    cfg = Config(str(_SRC / "alembic.ini"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def _limpiar():
    # El WebSocket usa sus propias sesiones desde varios hilos: se confirma de verdad y se vacía después.
    yield
    with engine.begin() as con:
        con.execute(text("TRUNCATE turnos, conversaciones RESTART IDENTITY"))


@pytest.fixture
def ollama():
    return OllamaSimulado()


@pytest.fixture
def stt():
    return SttSimulado()


@pytest.fixture
def tts():
    return TtsSimulado()


@pytest.fixture
def pronostico():
    return PronosticoSimulado()


@pytest.fixture
def datos():
    return DatosSimulado()


@pytest.fixture
def client(ollama, stt, tts, pronostico, datos, monkeypatch):
    simulados = {servicios.get_ollama: ollama, servicios.get_stt: stt, servicios.get_tts: tts,
                 servicios.get_pronostico: pronostico, servicios.get_datos: datos,
                 servicios.get_abrir_sesion: SessionLocal}
    for dependencia, valor in simulados.items():
        app.dependency_overrides[dependencia] = _devolver(valor)
    import app.main as principal

    monkeypatch.setattr(principal, "get_ollama", lambda: ollama)
    monkeypatch.setattr(principal, "get_stt", lambda: stt)
    monkeypatch.setattr(principal, "get_tts", lambda: tts)
    monkeypatch.setattr(principal, "get_pronostico", lambda: pronostico)
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def _devolver(valor):
    return lambda: valor  # sin parámetros: FastAPI los tomaría como de la petición


def recibir(ws) -> tuple[str, object]:
    """El siguiente mensaje: (tipo, datos) o ("wav", bytes)."""
    m = ws.receive()
    if m.get("bytes") is not None:
        return "wav", m["bytes"]
    import json

    if m.get("text") is None:
        return "cierre", m
    datos = json.loads(m["text"])
    return datos["tipo"], datos


def hasta(ws, *finales: str) -> list[tuple[str, object]]:
    """Lee hasta recibir uno de los tipos indicados."""
    eventos = []
    while True:
        eventos.append(recibir(ws))
        if eventos[-1][0] in finales:
            return eventos


def abrir(ws, conversacion_id=None) -> int:
    ws.send_json({"tipo": "inicio", "conversacion_id": conversacion_id})
    tipo, datos_ = recibir(ws)
    assert tipo == "listo", datos_
    return datos_["conversacion_id"]


def esperar(condicion, segundos=5):
    fin = time.monotonic() + segundos
    while not condicion():
        assert time.monotonic() < fin, "no ocurrió a tiempo"
        time.sleep(0.02)
