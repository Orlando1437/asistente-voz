"""API de asistente-datos-ia: se le hace la pregunta y se lee el evento `respuesta` de su SSE."""
import json

import httpx

from app.exceptions.herramientas import HerramientaError

TITULO = "Asistente por voz"
_NO_DISPONIBLE = "El sistema de datos de ventas no está disponible en este momento."


class DatosClient:
    def __init__(self, url: str, timeout_segundos: float = 90, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(
            base_url=url, timeout=httpx.Timeout(timeout_segundos, connect=3), transport=transport
        )

    async def crear_conversacion(self) -> int:
        try:
            r = await self._http.post("/api/conversaciones", json={"titulo": TITULO})
            r.raise_for_status()
            return int(r.json()["data"]["id"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            raise HerramientaError(_NO_DISPONIBLE) from e

    async def preguntar(self, id_conversacion: int, pregunta: str) -> str:
        ruta = f"/api/conversaciones/{id_conversacion}/mensajes"
        try:
            async with self._http.stream("POST", ruta, json={"pregunta": pregunta}) as r:
                r.raise_for_status()
                evento = None
                async for linea in r.aiter_lines():
                    if linea.startswith("event: "):
                        evento = linea[7:].strip()
                    elif linea.startswith("data: ") and evento in ("respuesta", "error"):
                        datos = json.loads(linea[6:])
                        if evento == "error":
                            raise HerramientaError(f"El sistema de datos falló: {datos.get('detalle', '')}"[:300])
                        return str(datos["texto"])
        except HerramientaError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, AttributeError) as e:
            raise HerramientaError(_NO_DISPONIBLE) from e
        raise HerramientaError("El sistema de datos no devolvió ninguna respuesta.")

    async def estado(self) -> bool:
        try:
            r = await self._http.get("/health", timeout=3)
            return r.status_code == 200
        except httpx.HTTPError:
            return False
