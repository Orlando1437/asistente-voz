import asyncio
import contextlib
import logging

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import APP_NAME, CORS_ORIGINS
from app.dependencies.servicios import get_ollama, get_pronostico, get_stt, get_tts
from app.exceptions.base import AppException
from app.exceptions.handlers import (
    app_exception_handler,
    generic_exception_handler,
    http_exception_handler,
    validation_exception_handler,
)
from app.routers import conversaciones, salud, voz
from app.services import vocabulario

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    """Carga los modelos una sola vez. Si uno falla, la API arranca y /health lo dice."""
    stt, tts = get_stt(), get_tts()
    for modelo in (stt, tts):
        try:
            await asyncio.to_thread(modelo.cargar)
        except Exception:
            logger.exception("No se pudo cargar %s", type(modelo).__name__)
    tareas = [asyncio.create_task(vocabulario.cargar(stt, get_pronostico())),
              asyncio.create_task(get_ollama().precargar())]
    yield
    for tarea in tareas:
        tarea.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarea


app = FastAPI(
    title=APP_NAME,
    description="Asistente por voz 100 % local: Whisper, un LLM en Ollama con herramientas y Piper. "
                "La conversación va por el WebSocket /ws/conversacion. Los errores siguen el RFC 9457.",
    version="1.0.0",
    redirect_slashes=False,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)

app.include_router(salud.router)
app.include_router(conversaciones.router)
app.include_router(voz.router)


@app.get("/", tags=["Estado"], summary="Servicio activo")
def raiz():
    return {"message": f"{APP_NAME} funcionando"}
