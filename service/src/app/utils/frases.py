"""Corta el texto que llega del modelo en frases, para sintetizar cada una en cuanto está lista."""
import re

# Fin de frase: .?!; seguidos de espacio (así "1,234.56" no se corta), o un salto de línea.
_FIN = re.compile(r"[.?!;…]+[\"'”»)*]*(?=\s)|\n+")
# Abreviaturas cuyo punto no termina la frase.
_ABREVIATURA = re.compile(r"(?:\bS/|\baprox|\bSr|\bSra|\bDr|\bej|\bunid|\bund|\betc(?=\.\s+[a-z])|(?:^|\s)\d{1,2}(?=\.\s)|\bvs)\.$")


class CortadorFrases:
    def __init__(self, maximo: int = 180):
        self.maximo = maximo
        self._pendiente = ""

    def agregar(self, trozo: str) -> list[str]:
        self._pendiente += trozo
        frases = []
        while (corte := self._corte()) is not None:
            frase, self._pendiente = self._pendiente[:corte].strip(), self._pendiente[corte:].lstrip()
            if _dice_algo(frase):
                frases.append(frase)
        return frases

    def resto(self) -> list[str]:
        """Lo que queda cuando el modelo termina."""
        frase, self._pendiente = self._pendiente.strip(), ""
        return [frase] if _dice_algo(frase) else []

    def _corte(self) -> int | None:
        for m in _FIN.finditer(self._pendiente):
            if m.end() > self.maximo:
                break
            if not _ABREVIATURA.search(self._pendiente[:m.end()]):
                return m.end()
        if len(self._pendiente) <= self.maximo:
            return None
        # Frase demasiado larga: cortar en la última coma o, si no hay, en el último espacio.
        tramo = self._pendiente[:self.maximo]
        coma = max(tramo.rfind(", "), tramo.rfind(": "))
        if coma > self.maximo // 3:
            return coma + 1
        espacio = tramo.rfind(" ")
        return espacio if espacio > 0 else self.maximo


def _dice_algo(frase: str) -> bool:
    return any(c.isalnum() for c in frase)
