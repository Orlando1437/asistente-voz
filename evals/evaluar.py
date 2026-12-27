"""Evals de punta a punta contra la API real: manda el audio por WebSocket como lo haría el navegador.

    service/.venv/Scripts/python evals/generar_audios.py
    service/.venv/Scripts/python evals/evaluar.py --etiqueta v1 [--variante limpio|ruido|ambas] [--solo p01,v01]

Mide WER, nombres reconocidos, herramienta correcta, cifra correcta y latencias. Las cifras esperadas se
piden a pronostico-ventas (:8007) y, para las ventas pasadas, salen de la base de asistente-datos-ia.
Las conversaciones que crea (aquí y en asistente-datos-ia) se anulan al terminar.
"""
import argparse
import asyncio
import json
import re
import sqlite3
import statistics
import sys
import time
import wave
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
import websockets

EVALS = Path(__file__).resolve().parent
sys.path.insert(0, str(EVALS))

from metricas import cifra_correcta, cifras, contiene_nombre, wer  # noqa: E402

BASE_DATOS = EVALS.parents[1] / "asistente-datos-ia" / "datos" / "tienda.db"
ORIGEN = "http://localhost:5172"


def esperado(referencia: dict, pronostico: httpx.Client):
    tipo = referencia["tipo"]
    if tipo in ("sql", "sql_texto"):
        con = sqlite3.connect(f"file:{BASE_DATOS.as_posix()}?mode=ro", uri=True)
        try:
            return con.execute(referencia["sql"]).fetchone()[0]
        finally:
            con.close()
    if tipo not in ("pronostico", "pronostico_mejor"):
        return None
    parametros = {"agrupar": referencia["agrupar"], "limite": 500}
    if referencia.get("tienda"):
        tiendas = pronostico.get("/api/tiendas").json()
        parametros["tienda_id"] = next(t["id"] for t in tiendas if t["nombre"] == referencia["tienda"])
    inicio = date.fromisoformat(pronostico.get("/api/pronosticos/resumen", params=parametros).json()["desde"])
    parametros["hasta"] = (inicio + timedelta(days=7 * referencia["semanas"] - 1)).isoformat()
    filas = pronostico.get("/api/pronosticos/resumen", params=parametros).raise_for_status().json()["filas"]
    if tipo == "pronostico_mejor":
        return filas[0]["nombre"]
    return next(f["p50"] for f in filas if f["nombre"] == referencia["nombre"])


async def preguntar(url: str, audio: bytes, tiempo_real: bool) -> dict:
    """Un turno completo en una conversación nueva."""
    r = {"herramientas": [], "frases": [], "transcripcion": "", "respuesta": "", "error": None,
         "metricas": {}, "conversacion_id": None, "primer_audio_cliente_ms": None}
    async with websockets.connect(url, origin=ORIGEN, max_size=None) as ws:
        await ws.send(json.dumps({"tipo": "inicio", "conversacion_id": None}))
        r["conversacion_id"] = json.loads(await ws.recv())["conversacion_id"]
        for i in range(0, len(audio), 3200):  # trozos de 100 ms
            await ws.send(audio[i:i + 3200])
            if tiempo_real:
                await asyncio.sleep(0.1)
        fin = time.monotonic()
        await ws.send(json.dumps({"tipo": "fin_audio"}))
        while True:
            mensaje = await asyncio.wait_for(ws.recv(), 180)
            if isinstance(mensaje, bytes):
                if r["primer_audio_cliente_ms"] is None:
                    r["primer_audio_cliente_ms"] = round((time.monotonic() - fin) * 1000)
                continue
            m = json.loads(mensaje)
            if m["tipo"] == "transcripcion":
                r["transcripcion"] = m["texto"]
            elif m["tipo"] == "herramienta":
                r["herramientas"].append({"nombre": m["nombre"], "argumentos": m["argumentos"]})
            elif m["tipo"] == "herramienta_fin":
                r["herramientas"][-1].update(ok=m["ok"], resumen=m["resumen"], ms=m["ms"])
            elif m["tipo"] == "frase":
                r["frases"].append(m["texto"])
            elif m["tipo"] == "respuesta":
                r["respuesta"], r["metricas"] = m["texto"], m["metricas"]
                return r
            elif m["tipo"] == "error":
                r["error"] = m["code"]
                return r


def calificar(caso: dict, r: dict, valor) -> dict:
    ref, respuesta = caso["referencia"], r["respuesta"]
    usadas = [h["nombre"] for h in r["herramientas"]]
    nota = {
        "wer": round(wer(caso["pregunta"], r["transcripcion"]), 3),
        "nombres": [contiene_nombre(r["transcripcion"], n) for n in caso["nombres"]],
        "herramienta": (caso["herramienta"] in usadas) if caso["herramienta"] else not usadas,
    }
    tipo = ref["tipo"]
    if tipo in ("pronostico", "sql"):
        nota["cifra"] = cifra_correcta(respuesta, float(valor))
    elif tipo in ("pronostico_mejor", "sql_texto"):
        nota["cifra"] = contiene_nombre(respuesta, str(valor))
    else:
        bien = bool(respuesta)
        if tipo == "sin_cifras":
            # Vale repetir un número que venía en la pregunta ("Pulsar 5") o nombrar un año.
            permitidas = set(cifras(caso["pregunta"])) | {2025.0, 2026.0, 2027.0, 12.0}
            bien = bien and not (set(cifras(respuesta)) - permitidas)
        if "debe" in ref:
            bien = bien and re.search(ref["debe"], respuesta, re.IGNORECASE) is not None
        if "no_debe" in ref:
            bien = bien and re.search(ref["no_debe"], respuesta, re.IGNORECASE) is None
        nota["cifra"] = bien
    return nota


def percentil(valores: list, q: int):
    if not valores:
        return None
    return valores[0] if len(valores) == 1 else round(statistics.quantiles(valores, n=100, method="inclusive")[q - 1])


def resumir(filas: list[dict]) -> dict:
    nombres = [x for f in filas for x in f["nota"]["nombres"]]
    primer = [f["metricas"]["primer_audio_ms"] for f in filas if f["metricas"].get("primer_audio_ms")]
    total = [f["metricas"]["total_ms"] for f in filas if f["metricas"].get("total_ms")]

    def por_ciento(valores):
        return round(100 * sum(valores) / len(valores), 1) if valores else None

    return {
        "turnos": len(filas),
        "errores": sum(1 for f in filas if f["error"]),
        "wer_medio_pct": round(100 * statistics.mean(f["nota"]["wer"] for f in filas), 1),
        "nombres_pct": por_ciento(nombres),
        "herramienta_pct": por_ciento([f["nota"]["herramienta"] for f in filas]),
        "cifra_pct": por_ciento([f["nota"]["cifra"] for f in filas]),
        "primer_audio_ms_p50": percentil(primer, 50), "primer_audio_ms_p95": percentil(primer, 95),
        "total_ms_p50": percentil(total, 50), "total_ms_p95": percentil(total, 95),
    }


async def correr(args) -> None:
    casos = json.loads(args.casos.read_text(encoding="utf-8"))
    if args.solo:
        casos = [c for c in casos if c["id"] in args.solo.split(",")]
    variantes = ["limpio", "ruido"] if args.variante == "ambas" else [args.variante]
    url = args.api.replace("http", "ws", 1) + "/ws/conversacion"
    filas, creadas = [], []

    with httpx.Client(base_url=args.pronostico, timeout=30) as pronostico, \
            httpx.Client(base_url=args.datos, timeout=30) as datos, \
            httpx.Client(base_url=args.api, timeout=30) as api:
        previas = datos.get("/api/conversaciones", params={"limit": 1}).json()["data"]["items"]
        ultima = previas[0]["id"] if previas else 0
        try:
            for variante in variantes:
                for caso in casos:
                    with wave.open(str(EVALS / "audios" / f"{caso['id']}_{variante}.wav")) as w:
                        audio = w.readframes(w.getnframes())
                    valor = esperado(caso["referencia"], pronostico)
                    r = await preguntar(url, audio, args.tiempo_real)
                    creadas.append(r["conversacion_id"])
                    fila = {"id": caso["id"], "variante": variante, "pregunta": caso["pregunta"],
                            "esperado": valor, **r, "nota": calificar(caso, r, valor)}
                    filas.append(fila)
                    n = fila["nota"]
                    print(f"{caso['id']} {variante:6} wer={n['wer']:.2f} herr={'ok' if n['herramienta'] else 'NO'} "
                          f"cifra={'ok' if n['cifra'] else 'NO'} audio={r['metricas'].get('primer_audio_ms')}ms "
                          f"| {r['transcripcion']} → {r['respuesta'] or r['error']}", flush=True)
        finally:
            for cid in creadas:
                api.patch(f"/api/conversaciones/{cid}/estado", json={"estado": "ANULADA"})
            nuevas = datos.get("/api/conversaciones", params={"limit": 200}).json()["data"]["items"]
            for c in nuevas:
                if c["id"] > ultima and c["titulo"] == "Asistente por voz":
                    datos.patch(f"/api/conversaciones/{c['id']}/estado", json={"estado": "ANULADA"})

    resumen = {"etiqueta": args.etiqueta, "fecha": datetime.now().isoformat(timespec="seconds"),
               "variante": args.variante, "total": resumir(filas),
               "por_variante": {v: resumir([f for f in filas if f["variante"] == v]) for v in variantes}}
    carpeta = EVALS / "resultados"
    carpeta.mkdir(exist_ok=True)
    salida = carpeta / f"{datetime.now():%Y%m%d-%H%M%S}_{args.etiqueta}.json"
    salida.write_text(json.dumps({**resumen, "turnos": filas}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resumen, ensure_ascii=False, indent=2))
    print(f"Guardado en {salida}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--casos", type=Path, default=EVALS / "casos.json")
    p.add_argument("--api", default="http://localhost:8008")
    p.add_argument("--pronostico", default="http://localhost:8007")
    p.add_argument("--datos", default="http://localhost:8035")
    p.add_argument("--variante", choices=["limpio", "ruido", "ambas"], default="ambas")
    p.add_argument("--solo", help="ids separados por comas")
    p.add_argument("--tiempo-real", action="store_true", help="envía el audio a la velocidad del habla")
    p.add_argument("--etiqueta", default="sin-etiqueta")
    asyncio.run(correr(p.parse_args()))


if __name__ == "__main__":
    main()
