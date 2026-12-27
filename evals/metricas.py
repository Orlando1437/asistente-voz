"""Comparaciones de texto de las evals: WER, nombres reconocidos y cifras dichas."""
import re
import unicodedata

_UNIDADES = {"cero": "0", "uno": "1", "una": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5",
             "seis": "6", "siete": "7", "ocho": "8", "nueve": "9", "diez": "10", "doce": "12"}


def normalizar(texto: str) -> list[str]:
    plano = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    # "cuatro" y "4" cuentan como la misma palabra.
    return [_UNIDADES.get(p, p) for p in re.sub(r"[^a-z0-9]+", " ", plano).split()]


def wer(referencia: str, hipotesis: str) -> float:
    r, h = normalizar(referencia), normalizar(hipotesis)
    fila = list(range(len(h) + 1))
    for i, palabra in enumerate(r, 1):
        anterior, fila[0] = fila[0], i
        for j, otra in enumerate(h, 1):
            anterior, fila[j] = fila[j], min(fila[j] + 1, fila[j - 1] + 1, anterior + (palabra != otra))
    return fila[-1] / max(1, len(r))


def contiene_nombre(texto: str, nombre: str) -> bool:
    """El nombre aparece en el texto (sin importar tildes, mayúsculas ni espacios: "K 5" = "K5")."""
    return "".join(normalizar(nombre)) in "".join(normalizar(texto))


def cifras(texto: str) -> list[float]:
    """Números de una respuesta hablada: "unas 2900", "45 mil", "1,2 millones", "S/ 1,234.56"."""
    # "3 millones 530 mil" es un solo número.
    texto = re.sub(r"(\d+(?:[.,]\d+)?)\s(?:millones|millón)\s(?:y\s)?(\d{1,3})\smil\b",
                   lambda m: str(round(float(m[1].replace(",", ".")) * 1_000_000 + int(m[2]) * 1000)), texto)
    halladas = []
    patron = r"(\d+(?:[.,  ]\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d+(?:[.,]\d+)?)(\s*(?:mil(?:lones|lón)?)\b)?"
    for numero, escala in re.findall(patron, texto):
        numero = re.sub(r"[  ]", "", numero)
        m = re.fullmatch(r"(\d{1,3}(?:([.,])\d{3})(?:\2\d{3})*)(?:[.,](\d{1,2}))?", numero)
        if m:
            valor = float(re.sub(r"[.,]", "", m.group(1)) + "." + (m.group(3) or "0"))
        else:
            valor = float(numero.replace(",", "."))
        escala = escala.strip()
        halladas.append(valor * (1_000_000 if escala.startswith("mill") else 1000 if escala == "mil" else 1))
    return halladas


def cifra_correcta(texto: str, esperado: float, tolerancia: float = 0.05) -> bool:
    return any(abs(v - esperado) <= max(abs(esperado) * tolerancia, 0.5) for v in cifras(texto))
