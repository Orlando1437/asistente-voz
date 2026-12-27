import pytest

from app.utils.cifras import sin_respaldo
from app.utils.frases import CortadorFrases
from app.utils.hablado import hablar, redondear, redondear_montos
from app.utils.nombres import buscar


@pytest.mark.parametrize("entrada,salida", [
    ("S/ 1 234,5", "1234 soles con 50"),
    ("S/ 1,234.56", "1234 soles con 56"),
    ("S/ 1.234,50", "1234 soles con 50"),
    ("S/. 45,000", "45000 soles"),
    ("S/ 1 en caja", "1 sol en caja"),
    ("S/ 1,5 millones", "1 coma 5 millones de soles"),
    ("S/ 45 mil", "45 mil soles"),
    ("Subió 12,5%.", "Subió 12 coma 5 por ciento."),
    ("unas 2,900 unidades", "unas 2900 unidades"),
    ("**El Teclado K5**: 3 und. aprox.", "El Teclado K5: 3 unidades aproximadamente"),
    ("El p50 es 10", "El la estimación central es 10"),
    ("- uno\n- dos ✅ ⚠️", "uno dos"),
    ('Smart TV 50" y SSD 2 TB', "Smart TV 50 pulgadas y SSD 2 teras"),
    ("Del 2026-12-21", "Del 21 de diciembre de 2026"),
    ("Cayó -5% [1]", "Cayó menos 5 por ciento"),
    ("Ver [el informe](http://x.y/z) `ya`", "Ver el informe ya"),
    ("S/ 3 millones 531 mil 633 soles", "3 millones 531 mil 633 soles"),
    ("Son S/ 45 mil soles", "Son 45 mil soles"),
    ("", ""),
])
def test_hablar(entrada, salida):
    assert hablar(entrada) == salida


def _cortar(trozos, maximo=180):
    cortador = CortadorFrases(maximo)
    frases = [f for t in trozos for f in cortador.agregar(t)]
    return frases + cortador.resto()


def test_corte_en_frases():
    assert _cortar(["Vendimos S/ 1,234.", "56 en total. ¿Quie", "res más? Sí; claro"]) == [
        "Vendimos S/ 1,234.56 en total.", "¿Quieres más?", "Sí;", "claro"]
    assert _cortar(["Son aprox. 20 y S/. 5 más."]) == ["Son aprox. 20 y S/. 5 más."]
    assert _cortar(["Uno\nDos\n\n- ...\n"]) == ["Uno", "Dos"]


def test_el_punto_no_corta_hasta_saber_que_sigue():
    cortador = CortadorFrases()
    assert cortador.agregar("Son 3.") == []
    assert cortador.agregar("5 millones. ") == ["Son 3.5 millones."]


def test_frases_largas():
    frases = _cortar(["palabra, " * 60 + "fin."])
    assert all(len(f) <= 180 for f in frases) and frases[0].endswith(",")
    assert all(len(f) <= 50 for f in _cortar(["x" * 200], 50))


NOMBRES = ["Teclado K5", "Teclado mecánico T7", "Pulsar 5", "Pulsar 5 Lite", "Pulsar 6", "Mouse inalámbrico M2",
           "Audífonos Onda", "Audífonos Onda Pro", "Vértice 14", "Silla Gamer R1"]


@pytest.mark.parametrize("consulta,esperado", [
    ("teclado k 5", ["Teclado K5"]),
    ("los teclados", ["Teclado K5", "Teclado mecánico T7"]),
    ("audifonos onda", ["Audífonos Onda"]),
    ("Pulsar 6", ["Pulsar 6"]),
    ("Pulsar 7", []),
    ("mause inalambrico", ["Mouse inalámbrico M2"]),
    ("Vertise 14", ["Vértice 14"]),
    ("refrigeradora", []),
    # Fallos medidos en las evals de voz:
    ("celular Pulsar 5", ["Pulsar 5"]),          # el nombre completo cabe en la frase: no es "Pulsar 5 Lite"
    ("pulsar cinco lite", ["Pulsar 5 Lite"]),
    ("sillas a M3R1", ["Silla Gamer R1"]),       # Whisper pegó letras al modelo ("gamer R1" → "M3R1")
    ("", []),
])
def test_buscar_nombres(consulta, esperado):
    assert buscar(consulta, NOMBRES) == esperado


def test_redondeo_hablado():
    assert [redondear(v) for v in (47.4, 318, 2944.37, 11813.6, 999)] == [47, 320, 2900, 12000, 1000]
    assert redondear_montos("S/ 3,531,633.55 y S/ 45,678.9 y S/ 99.90 y S/ 12 millones") == (
        "3,53 millones de soles y 46 mil soles y 100 soles y S/ 12 millones")


def test_cifras_sin_respaldo():
    assert sin_respaldo("Unas 2900 en 4 semanas de 2026", ["2944 unidades"]) == []
    assert sin_respaldo("Cerca de 3 millones 530 mil soles", ["3,53 millones de soles"]) == []
    assert sin_respaldo("Unas 1200 unidades", ["2944 unidades"]) == [1200]
