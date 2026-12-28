"""Base de los conectores de proveedores (sincronización de stock y precio)."""

from dataclasses import dataclass, field


class ErrorConector(Exception):
    """Error que corta la corrida completa (login rechazado, sitio caído...)."""


class BloqueoAntibot(ErrorConector):
    """El sitio respondió con un desafío anti-bot: se frena para no insistir."""


class LimiteDeTasa(ErrorConector):
    """El sitio pidió bajar la velocidad (HTTP 429)."""


@dataclass
class ResultadoConsulta:
    encontrado: bool
    precio: float | None = None   # precio de lista del proveedor, SIN IVA
    costo: float | None = None    # costo para el comercio, SIN IVA (si el sitio lo muestra)
    stock: int | None = None
    disponibilidad: str = "DESCONOCIDO"
    codigo: str = ""
    link: str = ""
    error: str = ""
    extra: dict = field(default_factory=dict)


class Conector:
    """Contrato de un conector. Cada proveedor implementa uno."""

    nombre = "base"
    descripcion = ""

    def habilitado(self) -> bool:
        return False

    def motivo_deshabilitado(self) -> str:
        return "Conector base: no hace nada."

    def iniciar_sesion(self) -> None:
        """Abre sesión si el proveedor la necesita. Lanza ErrorConector si falla."""

    def consultar(self, oferta: dict) -> ResultadoConsulta:
        raise NotImplementedError

    def cerrar(self) -> None:
        """Libera la sesión."""
