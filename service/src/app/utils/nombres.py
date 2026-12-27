"""Búsqueda por parecido de productos, categorías y tiendas (sin tildes ni mayúsculas)."""
import re
import unicodedata
from difflib import SequenceMatcher

_SIN_VALOR = {"el", "la", "los", "las", "de", "del", "tienda", "sede", "producto", "categoria"}


def normalizar(texto: str) -> str:
    plano = unicodedata.normalize("NFKD", str(texto).lower()).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", plano).split())


def _palabras(texto: str) -> list[str]:
    """Palabras útiles, en singular y con los números escritos pegados a su letra ("k 5" → "k5")."""
    unido = re.sub(r"\b([a-z]) (\d+)\b", r"\1\2", normalizar(texto))
    # Las letras sueltas que no son parte de un modelo ("sillas a M3R1") son ruido de la transcripción.
    utiles = [p for p in unido.split() if p not in _SIN_VALOR and (len(p) > 1 or p.isdigit())] or unido.split()
    return [p[:-1] if len(p) > 3 and p.endswith("s") else p for p in utiles]


def buscar(consulta: str, nombres: list[str], maximo: int = 6) -> list[str]:
    """Un solo nombre si hay coincidencia clara; varios si hay duda; vacío si no se parece a nada."""
    q = _palabras(consulta)
    if not q:
        return []
    claves = {n: _palabras(n) for n in nombres}
    exactos = [n for n, p in claves.items() if p == q or "".join(p) == "".join(q)]
    if exactos:
        return exactos[:1]
    # El nombre completo está dentro de lo dicho ("celular Pulsar 5" → "Pulsar 5", no "Pulsar 5 Lite"):
    # gana el nombre más largo que cabe entero en la frase.
    dentro = [n for n, p in claves.items() if p and all(x in q for x in p)]
    if dentro:
        return [max(dentro, key=lambda n: len(claves[n]))]
    # Todas las palabras pedidas están en el nombre ("teclado" → los dos teclados).
    contienen = [n for n, p in claves.items() if all(x in p for x in q)]
    if contienen:
        return contienen[:maximo]
    puntajes = sorted(((_parecido(q, p), n) for n, p in claves.items()), reverse=True)
    if not puntajes or puntajes[0][0] < 0.72:
        return []
    mejor = puntajes[0][0]
    return [n for s, n in puntajes if s >= mejor - 0.04][:maximo]


def _parecido(a: list[str], b: list[str]) -> float:
    entero = SequenceMatcher(None, "".join(a), "".join(b)).ratio()
    # Los números de modelo tienen que coincidir: "Pulsar 7" no es "Pulsar 6".
    numeros_a = {x for x in a if any(c.isdigit() for c in x)}
    numeros_b = {x for x in b if any(c.isdigit() for c in x)}
    # Whisper a veces pega letras al modelo ("gamer R1" → "M3R1"): vale si uno termina en el otro.
    if numeros_a and not all(any(x == y or x.endswith(y) or y.endswith(x) for y in numeros_b) for x in numeros_a):
        return min(entero, 0.5)
    por_palabra = sum(max(SequenceMatcher(None, x, y).ratio() for y in b) for x in a) / len(a)
    return max(entero, por_palabra * 0.97)


_SINONIMOS = {"online": ("online", "linea", "internet", "web", "virtual")}


def mencionado(valor: str, conversacion: str) -> bool:
    """¿La persona (o la conversación) nombró eso? El modelo a veces agrega filtros que nadie pidió."""
    dichas = _palabras(conversacion)
    claves = [s for p in _palabras(valor) for s in _SINONIMOS.get(p, (p,))]
    return any(SequenceMatcher(None, c, d).ratio() >= 0.8 for c in claves for d in dichas)
