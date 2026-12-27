from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.dependencies.database import get_db
from app.schemas.conversacion import ConversacionDetalle, ConversacionResumen, EstadoOut, EstadoUpdate
from app.services import conversacion_service

router = APIRouter(prefix="/api/conversaciones", tags=["Conversaciones"])

# Rango de un entero de PostgreSQL: fuera de él la consulta fallaba con un 500.
IdConversacion = Annotated[int, Path(ge=-(2**31), le=2**31 - 1)]


@router.get("", response_model=list[ConversacionResumen], summary="Listar conversaciones activas")
def listar(limite: Annotated[int, Query(ge=1, le=200)] = 20, db: Session = Depends(get_db)):
    return conversacion_service.listar(db, limite)


@router.get("/{id_conversacion}", response_model=ConversacionDetalle, summary="Ver conversación")
def obtener(id_conversacion: IdConversacion, db: Session = Depends(get_db)):
    return conversacion_service.obtener(db, id_conversacion)


@router.patch("/{id_conversacion}/estado", response_model=EstadoOut, summary="Activar o anular (no se borra)")
def cambiar_estado(id_conversacion: IdConversacion, datos: EstadoUpdate, db: Session = Depends(get_db)):
    return conversacion_service.cambiar_estado(db, id_conversacion, datos.estado)
