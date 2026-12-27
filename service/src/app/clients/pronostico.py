"""API de pronostico-ventas (su docs/contrato-api.md)."""
import time

import httpx

from app.exceptions.herramientas import HerramientaError


class PronosticoClient:
    CACHE_SEGUNDOS = 300

    def __init__(self, url: str, timeout_segundos: float = 15, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(
            base_url=url, timeout=httpx.Timeout(timeout_segundos, connect=3), transport=transport
        )
        self._catalogo: tuple[float, dict] | None = None

    async def _get(self, ruta: str, **parametros):
        try:
            r = await self._http.get(ruta, params={k: v for k, v in parametros.items() if v is not None})
            r.raise_for_status()
            return r.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 409:
                raise HerramientaError("El sistema de pronóstico todavía no terminó de entrenar su modelo.") from e
            raise HerramientaError("El sistema de pronóstico respondió con un error.") from e
        except (httpx.HTTPError, ValueError) as e:
            raise HerramientaError("El sistema de pronóstico no está disponible en este momento.") from e

    async def catalogo(self) -> dict:
        """{"productos": [...], "tiendas": [...], "categorias": [...]}, con cache."""
        if self._catalogo and time.monotonic() - self._catalogo[0] < self.CACHE_SEGUNDOS:
            return self._catalogo[1]
        datos = {n: await self._get(f"/api/{n}") for n in ("productos", "tiendas", "categorias")}
        self._catalogo = (time.monotonic(), datos)
        return datos

    async def resumen(self, agrupar: str, *, hasta: str | None = None, categoria: str | None = None,
                      tienda_id: int | None = None, limite: int = 500) -> dict:
        return await self._get("/api/pronosticos/resumen", agrupar=agrupar, hasta=hasta,
                               categoria=categoria, tienda_id=tienda_id, limite=limite)

    async def estado(self) -> bool:
        try:
            r = await self._http.get("/health", timeout=3)
            return r.status_code == 200
        except httpx.HTTPError:
            return False
