"""Limpieza de datos que vienen de fuera (usuario, modelo, base) antes de guardarlos o enviarlos.

PostgreSQL no admite el carácter nulo en text/jsonb ni NaN/Infinity en JSON, y un "surrogate" suelto
no se puede codificar en UTF-8: cualquiera de los tres rompía la respuesta.
"""
import math
from typing import Any


def limpiar(valor: Any) -> Any:
    if isinstance(valor, str):
        return valor.replace("\x00", "").encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if isinstance(valor, float):
        return valor if math.isfinite(valor) else None
    if isinstance(valor, dict):
        return {limpiar(k): limpiar(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [limpiar(v) for v in valor]
    return valor
