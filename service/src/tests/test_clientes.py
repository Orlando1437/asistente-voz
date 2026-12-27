import asyncio
import json

import httpx
import pytest

from app.clients.datos import DatosClient
from app.clients.ollama import OllamaClient
from app.clients.pronostico import PronosticoClient
from app.exceptions.herramientas import HerramientaError
from app.exceptions.llm import OllamaNoDisponibleException
from app.services import vocabulario


def _transporte(manejar):
    return httpx.MockTransport(manejar)


async def _chat(cliente):
    return [t async for t in cliente.chat([{"role": "user", "content": "x"}], [{"x": 1}])]


def test_ollama_streaming():
    lineas = [{"message": {"content": "<think>"}}, {"message": {"content": "hmm"}},
              {"message": {"content": "</think>Ho"}}, {"message": {"content": "la"}},
              {"message": {"tool_calls": [{"function": {"name": "f", "arguments": {"a": 1}}}]}},
              {"message": {"content": ""}, "done": True}]
    pedidos = []

    def manejar(request):
        pedidos.append(json.loads(request.content))
        return httpx.Response(200, text="\n".join(json.dumps(x) for x in lineas))

    trozos = asyncio.run(_chat(OllamaClient("http://o", "m", transport=_transporte(manejar))))
    assert "".join(t["contenido"] for t in trozos) == "Hola"
    assert trozos[-1]["llamadas"] == [{"nombre": "f", "argumentos": {"a": 1}}]
    assert pedidos[0]["think"] is False and pedidos[0]["stream"] is True


@pytest.mark.parametrize("respuesta", [httpx.Response(500), httpx.Response(200, text="basura"),
                                       httpx.Response(200, text='{"error":"x"}')])
def test_ollama_con_error(respuesta):
    cliente = OllamaClient("http://o", "m", transport=_transporte(lambda r: respuesta))
    with pytest.raises(OllamaNoDisponibleException):
        asyncio.run(_chat(cliente))


def test_datos_lee_el_sse():
    def manejar(request):
        if request.url.path == "/api/conversaciones":
            return httpx.Response(201, json={"data": {"id": 7}})
        return httpx.Response(200, text='event: inicio\ndata: {}\n\nevent: respuesta\ndata: {"texto":"Hola"}\n\n')

    cliente = DatosClient("http://d", transport=_transporte(manejar))
    assert asyncio.run(cliente.crear_conversacion()) == 7
    assert asyncio.run(cliente.preguntar(7, "x")) == "Hola"


@pytest.mark.parametrize("respuesta", [
    httpx.Response(500), httpx.Response(200, text='event: error\ndata: {"detalle":"mal"}\n\n'),
    httpx.Response(200, text="")])
def test_datos_con_error(respuesta):
    cliente = DatosClient("http://d", transport=_transporte(lambda r: respuesta))
    with pytest.raises(HerramientaError):
        asyncio.run(cliente.preguntar(1, "x"))


def test_pronostico_caido_y_vocabulario():
    def caido(request):
        raise httpx.ConnectError("no")

    with pytest.raises(HerramientaError):
        asyncio.run(PronosticoClient("http://p", transport=_transporte(caido)).catalogo())

    texto = vocabulario.armar({"productos": [{"nombre": f"Producto {i}"} for i in range(200)],
                               "tiendas": [{"nombre": "Miraflores"}], "categorias": ["Audio"]})
    assert len(texto) < 650 and "Miraflores" in texto
