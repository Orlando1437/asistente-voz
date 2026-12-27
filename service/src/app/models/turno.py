from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.conversacion import Conversacion


class Turno(Base):
    __tablename__ = "turnos"
    __table_args__ = (CheckConstraint("origen IN ('voz', 'texto')", name="origen"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    id_conversacion: Mapped[int] = mapped_column(ForeignKey("conversaciones.id"), index=True)
    texto_usuario: Mapped[str] = mapped_column(Text)
    origen: Mapped[str] = mapped_column(String(5))
    texto_respuesta: Mapped[str] = mapped_column(Text)
    herramientas: Mapped[list] = mapped_column(JSONB)
    stt_ms: Mapped[int | None] = mapped_column(Integer)
    llm_primer_token_ms: Mapped[int | None] = mapped_column(Integer)
    primer_audio_ms: Mapped[int | None] = mapped_column(Integer)
    total_ms: Mapped[int | None] = mapped_column(Integer)
    segundos_audio: Mapped[float | None] = mapped_column(Float)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversacion: Mapped["Conversacion"] = relationship(back_populates="turnos")

    @property
    def metricas(self) -> dict:
        return {n: getattr(self, n) for n in
                ("stt_ms", "llm_primer_token_ms", "primer_audio_ms", "total_ms", "segundos_audio")}
