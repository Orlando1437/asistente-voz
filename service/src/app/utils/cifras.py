"""Cifras de una respuesta que no salen de ningún lado (el modelo las inventó o las recordó mal)."""
import re

_NUMERO = re.compile(r"(?<![A-Za-z\d])(\d+(?:[.,  ]\d{3})*(?:[.,]\d+)?)(\s(?:mil|millón|millones)\b)?")


def cifras(texto: str) -> list[float]:
    # "3 millones 530 mil" es un solo número.
    texto = re.sub(r"(\d+(?:[.,]\d+)?)\s(?:millones|millón)\s(?:y\s)?(\d{1,3})\smil\b",
                   lambda m: str(round(float(m[1].replace(",", ".")) * 1_000_000 + int(m[2]) * 1000)), texto)
    halladas = []
    for numero, escala in _NUMERO.findall(texto):
        numero = re.sub(r"[  ]", "", numero)
        miles = re.fullmatch(r"(\d{1,3}(?:([.,])\d{3})(?:\2\d{3})*)(?:[.,](\d{1,2}))?", numero)
        if miles:
            valor = float(re.sub(r"[.,]", "", miles.group(1)) + "." + (miles.group(3) or "0"))
        else:
            valor = float(numero.replace(",", "."))
        escala = escala.strip()
        halladas.append(valor * (1_000_000 if escala.startswith("mill") else 1000 if escala == "mil" else 1))
    return halladas


def sin_respaldo(respuesta: str, fuentes: list[str]) -> list[float]:
    """Se toleran el redondeo (5 %), los números pequeños (semanas, "1 a 3") y los años."""
    conocidas = [v for texto in fuentes for v in cifras(texto)]
    return [v for v in cifras(respuesta)
            if v > 12 and v not in range(2024, 2029) and not any(abs(v - c) <= c * 0.05 for c in conocidas)]
