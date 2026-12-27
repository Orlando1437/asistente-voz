from app.exceptions.base import ServicioNoDisponibleException


class OllamaNoDisponibleException(ServicioNoDisponibleException):
    codigo = "OLLAMA_NO_DISPONIBLE"
    titulo = "Ollama no está disponible"
    mensaje = "No se pudo usar el modelo de lenguaje. Revisa que Ollama esté encendido."
