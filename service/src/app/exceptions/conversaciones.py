from app.exceptions.base import NotFoundException


class ConversacionNotFoundException(NotFoundException):
    codigo = "CONVERSACION_NO_ENCONTRADA"
    titulo = "Conversación no encontrada"

    def __init__(self, id_conversacion: int):
        super().__init__(f"No existe la conversación {id_conversacion}.")
