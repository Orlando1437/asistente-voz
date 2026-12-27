from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class EstadoUpdate(BaseModel):
    estado: Literal["ACTIVA", "ANULADA"]


class Metricas(BaseModel):
    stt_ms: int | None
    llm_primer_token_ms: int | None
    primer_audio_ms: int | None
    total_ms: int | None
    segundos_audio: float | None


class HerramientaUsada(BaseModel):
    nombre: str
    argumentos: dict[str, Any]
    ms: int
    ok: bool
    resumen: str


class TurnoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    texto_usuario: str
    origen: str
    texto_respuesta: str
    herramientas: list[HerramientaUsada]
    metricas: Metricas
    creado_en: datetime


class ConversacionResumen(BaseModel):
    id: int
    titulo: str
    creado_en: datetime
    turnos: int


class ConversacionDetalle(BaseModel):
    id: int
    titulo: str
    creado_en: datetime
    turnos: list[TurnoOut]


class EstadoOut(BaseModel):
    id: int
    titulo: str
    estado: str
    creado_en: datetime
