"""Errores REST como "Problem Details" (RFC 9457) con la extensión `code`."""
from http import HTTPStatus

from fastapi.responses import JSONResponse

from app.core.config import ERRORES_URL_BASE

PROBLEM_JSON = "application/problem+json"


def problema(http_status: int, detalle: str, codigo: str, titulo: str | None = None) -> JSONResponse:
    contenido = {
        "type": f"{ERRORES_URL_BASE}#{codigo}",
        "title": titulo or HTTPStatus(http_status).phrase,
        "status": http_status,
        "detail": detalle,
        "code": codigo,
    }
    return JSONResponse(status_code=http_status, content=contenido, media_type=PROBLEM_JSON)
