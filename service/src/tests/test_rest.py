from tests.conftest import abrir, hasta


def _conversacion(client, pregunta="hola"):
    with client.websocket_connect("/ws/conversacion") as ws:
        cid = abrir(ws)
        ws.send_json({"tipo": "texto", "texto": pregunta})
        hasta(ws, "respuesta")
    return cid


def test_listar_anular_y_activar(client):
    with client.websocket_connect("/ws/conversacion") as ws:
        abrir(ws)  # sin preguntas: no aparece
    primero, segundo = _conversacion(client, "uno"), _conversacion(client, "dos " * 100)
    lista = client.get("/api/conversaciones").json()
    assert [c["id"] for c in lista] == [segundo, primero]
    assert set(lista[0]) == {"id", "titulo", "creado_en", "turnos"} and len(lista[0]["titulo"]) == 80
    assert len(client.get("/api/conversaciones?limite=1").json()) == 1

    r = client.patch(f"/api/conversaciones/{primero}/estado", json={"estado": "ANULADA"})
    assert r.status_code == 200 and r.json()["estado"] == "ANULADA"
    assert [c["id"] for c in client.get("/api/conversaciones").json()] == [segundo]
    with client.websocket_connect("/ws/conversacion") as ws:
        assert abrir(ws, primero) > segundo  # anulada: se abre una nueva
    with client.websocket_connect("/ws/conversacion") as ws:
        assert abrir(ws, 424242) != 424242  # inexistente: también
    client.patch(f"/api/conversaciones/{primero}/estado", json={"estado": "ACTIVA"})
    assert len(client.get("/api/conversaciones").json()) == 2


def test_errores_rfc_9457(client):
    r = client.get("/api/conversaciones/999")
    assert r.status_code == 404 and r.headers["content-type"] == "application/problem+json"
    assert r.json()["code"] == "CONVERSACION_NO_ENCONTRADA"
    assert set(r.json()) == {"type", "title", "status", "detail", "code"}
    for peticion, estado in ((client.get("/api/conversaciones/99999999999"), 422),
                             (client.get("/api/conversaciones?limite=0"), 422),
                             (client.patch("/api/conversaciones/1/estado", json={"estado": "X"}), 422),
                             (client.delete("/api/conversaciones/1"), 405),
                             (client.get("/nada"), 404)):
        assert peticion.status_code == estado and peticion.json()["code"]


def test_health(client, datos, ollama):
    r = client.get("/health").json()
    assert r == {"status": "ok", "componentes": {n: "ok" for n in ("stt", "tts", "ollama", "pronostico", "datos")}}
    datos.caido = True
    r = client.get("/health").json()
    assert r["status"] == "degradado" and r["componentes"]["datos"] == "caido"


def test_cors(client):
    ok = client.get("/api/conversaciones", headers={"origin": "http://localhost:5172"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5172"
    mal = client.get("/api/conversaciones", headers={"origin": "http://evil.example"})
    assert "access-control-allow-origin" not in mal.headers
