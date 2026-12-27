"""Cliente de Ollama en streaming, con herramientas (tool calling).

Es asíncrono para que `cancelar` corte la conexión: Ollama deja de generar en cuanto se cierra.
"""
import json
import re
from collections.abc import AsyncIterator

import httpx

from app.exceptions.llm import OllamaNoDisponibleException


class OllamaClient:
    def __init__(self, url: str, modelo: str, timeout_segundos: float = 60, temperatura: float = 0.1,
                 transport: httpx.AsyncBaseTransport | None = None):  # transport: solo para pruebas
        self.modelo = modelo
        self.temperatura = temperatura
        self._http = httpx.AsyncClient(
            base_url=url, timeout=httpx.Timeout(timeout_segundos, connect=5), transport=transport
        )

    async def chat(self, mensajes: list[dict], herramientas: list[dict] | None = None
                   ) -> AsyncIterator[dict]:
        """Va entregando {"contenido": trozo, "llamadas": [{"nombre", "argumentos"}]}."""
        cuerpo = {
            "model": self.modelo,
            "messages": mensajes,
            "stream": True,
            "think": False,  # sin el modo "razonamiento": hablando, cada segundo cuenta
            "options": {"temperature": self.temperatura},
        }
        if herramientas:
            cuerpo["tools"] = herramientas
        filtro = _SinRazonamiento()
        try:
            async with self._http.stream("POST", "/api/chat", json=cuerpo) as r:
                if r.status_code >= 400:
                    raise OllamaNoDisponibleException(f"Ollama respondió con error {r.status_code}.")
                async for linea in r.aiter_lines():
                    if not linea.strip():
                        continue
                    datos = json.loads(linea)
                    if datos.get("error"):
                        raise OllamaNoDisponibleException("Ollama falló al generar la respuesta.")
                    mensaje = datos.get("message") or {}
                    llamadas = [
                        {"nombre": str(t["function"]["name"]), "argumentos": t["function"].get("arguments") or {}}
                        for t in mensaje.get("tool_calls") or []
                    ]
                    contenido = filtro.filtrar(mensaje.get("content") or "")
                    if contenido or llamadas:
                        yield {"contenido": contenido, "llamadas": llamadas}
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
            raise OllamaNoDisponibleException() from e

    async def precargar(self) -> None:
        """Deja el modelo en memoria para que la primera pregunta no espere la carga (varios segundos)."""
        try:
            await self._http.post("/api/chat", json={"model": self.modelo, "messages": []})
        except httpx.HTTPError:
            pass  # no es grave: se cargará con la primera pregunta

    async def estado(self) -> bool:
        try:
            r = await self._http.get("/api/tags", timeout=3)
            r.raise_for_status()
            instalados = {m.get("name", "") for m in r.json().get("models", [])}
        except (httpx.HTTPError, ValueError, AttributeError):
            return False
        nombre = self.modelo if ":" in self.modelo else f"{self.modelo}:latest"
        return nombre in instalados


class _SinRazonamiento:
    """Quita los bloques <think>...</think> que algún modelo manda aunque se le pida que no."""

    def __init__(self):
        self._dentro = False

    def filtrar(self, trozo: str) -> str:
        salida = []
        for parte in re.split(r"(</?think>)", trozo):
            if parte in ("<think>", "</think>"):
                self._dentro = parte == "<think>"
            elif not self._dentro:
                salida.append(parte)
        return "".join(salida)
