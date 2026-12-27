"""Prepara un texto para que la voz lo lea bien (solo afecta al audio, no al texto en pantalla)."""
import re
import unicodedata

_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")

# Un número con separadores: 2944, 1 234,5, 1,234.56, 1.234,50
_NUMERO = r"\d+(?:(?:[ \u00a0\u202f](?=\d{3}(?!\d))|[.,](?=\d))\d+)*"

_REEMPLAZOS = [
    (r"\bp\s?10\b", "el escenario bajo"),
    (r"\bp\s?50\b", "la estimación central"),
    (r"\bp\s?90\b", "el escenario alto"),
    (r"\baprox\.?(?!\w)", "aproximadamente"),
    (r"\bunds?\.?(?!\w)|\bunid\.?(?!\w)|\buds?\.?(?!\w)", "unidades"),
    (r"\betc\.?(?!\w)", "etcétera"),
    (r"\bvs\.?(?!\w)", "contra"),
    (r"\bp\.\s?ej\.", "por ejemplo"),
    (r"\bN[°º]\s?", "número "),
    (r"(?<=\d)\s?GB\b", " gigas"),
    (r"(?<=\d)\s?TB\b", " teras"),
    (r"(?<=\d)\s?Hz\b", " hercios"),
    (r"(?<=\d)\s?W\b", " vatios"),
]


def _partes(numero: str) -> tuple[str, str]:
    """Separa un número escrito en (entero, decimales), entienda como entienda los miles."""
    numero = re.sub(r"[ \u00a0\u202f]", "", numero)
    separadores = re.findall(r"[.,]", numero)
    if not separadores:
        return numero, ""
    cabeza, _, cola = numero.rpartition(separadores[-1])
    # El último separador es decimal salvo que sea de miles: grupos de 3 con el mismo signo (1,234 · 1.234.567).
    es_miles = len(cola) == 3 and len(set(separadores)) == 1 and cabeza != "0"
    entero = re.sub(r"[.,]", "", numero if es_miles else cabeza)
    return entero, "" if es_miles else cola


def redondear(valor: float) -> int:
    """Como se dice al hablar: 2944 → 2900, 318 → 320, 47 → 47."""
    n = round(valor)
    if abs(n) < 100:
        return n
    return round(n, -1 if abs(n) < 1000 else 2 - len(str(abs(n))))


def _monto_redondo(m: re.Match) -> str:
    entero, decimales = _partes(m.group("n"))
    valor = float(f"{entero}.{decimales or 0}")
    if valor >= 1_000_000:
        millones = f"{valor / 1_000_000:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{millones} {'millón' if millones == '1' else 'millones'} de soles"
    if valor >= 10_000:
        return f"{round(valor / 1000)} mil soles"
    return f"{round(valor)} soles"


def redondear_montos(texto: str) -> str:
    """"S/ 3,531,633.55" → "3,53 millones de soles" (para que el modelo no dicte céntimos)."""
    return re.sub(rf"S/\.?\s?(?P<n>{_NUMERO})(?![.,]?\d|\s(?:mil|millón|millones)\b)", _monto_redondo, texto)


def _numero(m: re.Match) -> str:
    entero, decimales = _partes(m.group(0))
    if not decimales or not decimales.strip("0"):
        return entero
    return f"{entero} coma {decimales}"


def _soles(m: re.Match) -> str:
    entero, decimales = _partes(m.group("n"))
    escala = m.group("escala") or ""
    if escala:  # "S/ 1,5 millones"
        cifra = entero if not decimales.strip("0") else f"{entero} coma {decimales}"
        de = " de" if "mill" in escala else ""
        return f"{cifra} {escala.strip()}{de} soles"
    centimos = int((decimales + "00")[:2])
    base = "1 sol" if entero == "1" else f"{entero} soles"
    return f"{base} con {centimos}" if centimos else base


def _fecha(m: re.Match) -> str:
    anio, mes, dia = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not 1 <= mes <= 12:
        return m.group(0)
    return f"{dia} de {_MESES[mes - 1]} de {anio}"


def hablar(texto: str) -> str:
    # Markdown: bloques de código, enlaces, énfasis, encabezados, viñetas y tablas.
    texto = re.sub(r"```.*?```", " ", texto, flags=re.DOTALL)
    texto = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", texto)
    texto = re.sub(r"https?://\S+", " ", texto)
    texto = re.sub(r"(?m)^\s{0,3}(?:#{1,6}|>|[-*+•])\s+", "", texto)
    texto = re.sub(r"(?m)^\s*\|?[\s:|-]*-{3,}[\s:|-]*$", " ", texto)
    texto = re.sub(r"[*_`#~]|\[\d+\]", "", texto).replace("|", ", ")
    # Emojis y otros símbolos decorativos.
    texto = "".join(" " if unicodedata.category(c) in ("So", "Cs", "Co", "Cn") and c != "°" else c
                    for c in texto).replace("\ufe0f", "")

    texto = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", _fecha, texto)
    # "S/ 3 millones 531 soles": ya dice "soles", sobra el símbolo.
    texto = re.sub(r"S/\.?\s?(?=\d[\d.,]*(?:\s(?:mil(?:lones)?|millón|y|\d[\d.,]*))*(?:\sde)?\ssoles\b)", "", texto)
    texto = re.sub(rf"S/\.?\s?(?P<n>{_NUMERO})(?P<escala>\s(?:mil(?:lones|lón)?)\b)?", _soles, texto)
    texto = re.sub(r"S/\.?", "soles", texto)
    for patron, nuevo in _REEMPLAZOS:
        texto = re.sub(patron, nuevo, texto, flags=re.IGNORECASE)
    texto = re.sub(r"(\d)\s?[\"”](?!\w)", r"\1 pulgadas", texto)
    texto = re.sub(r"(?<![\w.,])[-−](?=\d)", "menos ", texto)
    texto = re.sub(r"(?<![\w.,])\+(?=\d)", "más ", texto)
    texto = re.sub(r"(?<![A-Za-z\d])" + _NUMERO, _numero, texto)
    texto = texto.replace("%", " por ciento").replace("&", " y ").replace("=", " igual a ")
    return " ".join(texto.split())
