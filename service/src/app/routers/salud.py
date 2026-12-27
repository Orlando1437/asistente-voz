import asyncio

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.clients.datos import DatosClient
from app.clients.ollama import OllamaClient
from app.clients.pronostico import PronosticoClient
from app.clients.stt import SttWhisper
from app.clients.tts import TtsPiper
from app.dependencies.database import get_db
from app.dependencies.servicios import get_datos, get_ollama, get_pronostico, get_stt, get_tts

router = APIRouter(tags=["Estado"])


@router.get("/health", summary="Estado del servicio y de sus componentes")
async def health(
    db: Session = Depends(get_db),
    stt: SttWhisper = Depends(get_stt),
    tts: TtsPiper = Depends(get_tts),
    ollama: OllamaClient = Depends(get_ollama),
    pronostico: PronosticoClient = Depends(get_pronostico),
    datos: DatosClient = Depends(get_datos),
):
    await asyncio.to_thread(db.execute, text("SELECT 1"))
    vivos = await asyncio.gather(ollama.estado(), pronostico.estado(), datos.estado())
    ok = dict(zip(("ollama", "pronostico", "datos"), vivos), stt=stt.listo, tts=tts.listo)
    componentes = {n: "ok" if ok[n] else "caido" for n in ("stt", "tts", "ollama", "pronostico", "datos")}
    return {"status": "ok" if all(ok.values()) else "degradado", "componentes": componentes}
