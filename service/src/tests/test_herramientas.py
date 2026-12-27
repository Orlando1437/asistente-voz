import asyncio

from app.services.herramientas import Herramientas


def _ejecutar(pronostico, datos, nombre, **argumentos):
    return asyncio.run(Herramientas(pronostico, datos).ejecutar(nombre, argumentos))


def test_pronostico(pronostico, datos):
    r = _ejecutar(pronostico, datos, "consultar_pronostico", producto="teclado K5", tienda="miraflores", semanas=2)
    assert r.ok and "en Miraflores" in r.para_modelo and "unas 2900 unidades" in r.para_modelo
    assert pronostico.pedidos[-1]["tienda_id"] == 2 and pronostico.pedidos[-1]["hasta"] == "2027-01-03"
    r = _ejecutar(pronostico, datos, "consultar_pronostico", tienda="online", semanas="cuatro")
    assert r.ok and r.resumen == "Total en Tienda online: 1700 unidades en 4 semanas"
    r = _ejecutar(pronostico, datos, "consultar_pronostico", categoria="celulares")
    assert r.ok and "Categoría Celulares: unas 500" in r.para_modelo
    r = _ejecutar(pronostico, datos, "consultar_pronostico", producto="accesorios")  # era una categoría
    assert r.ok and r.resumen.startswith("Accesorios:")


def test_pronostico_casos_sin_cifra(pronostico, datos):
    def pedir(**a):
        return _ejecutar(pronostico, datos, "consultar_pronostico", **a)

    assert not pedir(producto="refrigeradora").ok
    assert "descontinuado" in pedir(producto="Pulsar 5").para_modelo
    varios = pedir(producto="teclado")
    assert varios.ok and "cuál" in varios.para_modelo and "T7" in varios.para_modelo
    assert not pedir(tienda="Cusco").ok
    assert not pedir(categoria="Muebles").ok
    assert pronostico.pedidos == []


def test_ventas_quita_markdown(pronostico, datos):
    r = _ejecutar(pronostico, datos, "consultar_ventas", pregunta="ventas 2026")
    assert r.ok and "**" not in r.para_modelo and "S/ 1,234.56" in r.resumen
    assert not _ejecutar(pronostico, datos, "consultar_ventas", pregunta="").ok


def test_no_usa_filtros_que_nadie_nombro(pronostico, datos):
    h = Herramientas(pronostico, datos)
    h.dicho = "¿Cuántos teclados K5 venderemos? ¿Y por internet?"
    asyncio.run(h.ejecutar("consultar_pronostico", {"tienda": "Miraflores", "categoria": "Gaming"}))
    assert all(p["tienda_id"] is None and p.get("categoria") is None for p in pronostico.pedidos)
    r = asyncio.run(h.ejecutar("consultar_pronostico", {"tienda": "Tienda online"}))
    assert r.resumen.startswith("Total en Tienda online")


def test_valores_vacios_del_modelo(pronostico, datos):
    r = _ejecutar(pronostico, datos, "consultar_pronostico", producto="<nil>", tienda="Miraflores", categoria="null")
    assert r.ok and r.resumen.startswith("Total en Miraflores")


def test_depurar(pronostico, datos):
    h = Herramientas(pronostico, datos)
    h.dicho = "¿Qué se venderá más en Miraflores?"
    assert h.depurar("consultar_pronostico", {"tienda": "Miraflores", "categoria": "Gaming", "producto": "<nil>",
                                              "semanas": 2}) == {"tienda": "Miraflores", "semanas": 2}
