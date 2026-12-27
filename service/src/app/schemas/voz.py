"""Mensajes de texto que envía el cliente por el WebSocket (docs/contrato-api.md)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class _Mensaje(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)


class Inicio(_Mensaje):
    tipo: Literal["inicio"]
    conversacion_id: int | None = Field(default=None, ge=1, le=2**31 - 1)


class FinAudio(_Mensaje):
    tipo: Literal["fin_audio"]


class Texto(_Mensaje):
    tipo: Literal["texto"]
    texto: str


class Cancelar(_Mensaje):
    tipo: Literal["cancelar"]


MensajeCliente = TypeAdapter(Inicio | FinAudio | Texto | Cancelar)
