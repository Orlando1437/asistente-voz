"""Pruebas de las comparaciones de las evals: si miden mal, las cifras de calidad no valen nada."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from metricas import cifra_correcta, cifras, contiene_nombre, wer  # noqa: E402


def test_wer():
    assert wer("¿Cuántos teclados, en cuatro semanas?", "cuantos teclados en 4 semanas") == 0
    assert wer("uno dos tres cuatro", "uno dos") == 0.5


def test_nombres():
    assert contiene_nombre("el teclado K 5 por favor", "Teclado K5")
    assert not contiene_nombre("el teclado T7", "Teclado K5")


def test_cifras():
    assert cifras("unas 2900 unidades") == [2900]
    assert cifras("cerca de 45 mil soles") == [45000]
    assert cifras("1,2 millones") == [1_200_000]
    assert cifras("S/ 1,234.56 y 2.900") == [1234.56, 2900]
    assert cifra_correcta("unas 2900 unidades", 2944.37)
    assert not cifra_correcta("unas 2000 unidades", 2944.37)
    assert cifras("cerca de 3 millones 530 mil soles") == [3_530_000]
