from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.turno import Turno


class Conversacion(Base):
    __tablename__ = "conversaciones"
    __table_args__ = (CheckConstraint("estado IN ('ACTIVA', 'ANULADA')", name="estado"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(120))
    estado: Mapped[str] = mapped_column(String(10), default="ACTIVA", server_default="ACTIVA")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    turnos: Mapped[list["Turno"]] = relationship(back_populates="conversacion", order_by="Turno.id")
