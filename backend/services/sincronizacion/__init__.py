"""Conectores de proveedores. Para sumar uno: implementar Conector y registrarlo."""

from services.sincronizacion.base import Conector
from services.sincronizacion.impotools import ConectorImpotools

CONECTORES = {
    "impotools": ConectorImpotools,
}


def crear_conector(nombre: str, **kwargs) -> Conector | None:
    clase = CONECTORES.get(str(nombre or "").strip().lower())
    return clase(**kwargs) if clase else None
