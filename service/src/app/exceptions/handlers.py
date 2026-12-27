import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.responses import problema
from app.exceptions.base import AppException

logger = logging.getLogger(__name__)


def app_exception_handler(request: Request, exc: AppException):
    return problema(exc.http_status, exc.message, exc.codigo, exc.titulo)


def http_exception_handler(request: Request, exc: StarletteHTTPException):
    mensajes = {404: ("RUTA_NO_ENCONTRADA", "La ruta solicitada no existe."),
                405: ("METODO_NO_PERMITIDO", "Método no permitido.")}
    codigo, detalle = mensajes.get(exc.status_code, ("SOLICITUD_INVALIDA", str(exc.detail)))
    return problema(exc.status_code, detalle, codigo)


def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Sin "input": repetiría lo enviado.
    primero = exc.errors()[0] if exc.errors() else {}
    campo = ".".join(str(p) for p in primero.get("loc", []) if p not in ("body", "query", "path"))
    mensaje = str(primero.get("msg", "Datos no válidos."))
    return problema(422, f"{campo}: {mensaje}" if campo else mensaje, "DATOS_INVALIDOS", "Datos inválidos")


def generic_exception_handler(request: Request, exc: Exception):
    logger.exception("Error no controlado en %s %s", request.method, request.url.path)
    return problema(500, "Error interno del servidor.", "ERROR_INTERNO")
