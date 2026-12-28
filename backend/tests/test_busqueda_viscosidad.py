import re

from services.catalogo_service import palabras_busqueda, patron_busqueda


def _coincide(consulta, texto):
    return all(re.search(patron_busqueda(p), texto, re.I) for p in palabras_busqueda(consulta))


def test_viscosidad_sin_importar_formato():
    nombres = ["Shell Helix 5W-30", "YPF Elaion 5W30", "Valvoline 5w/30", "Total 5 W 30"]
    for consulta in ("5w30", "5W30", "5w 30", "5W-30", "5w/30"):
        assert all(_coincide(consulta, n) for n in nombres), consulta
    assert not _coincide("5w30", "Shell 15W-40")


def test_codigos_con_guion():
    assert _coincide("6204zz", "Rulemán 6204-ZZ")
    assert _coincide("rulemán", "Ruleman 6204-ZZ")
