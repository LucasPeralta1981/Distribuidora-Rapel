"""Descuentos especiales por cliente, marca o rubro (categoría).

Regla: por cada artículo se aplica el MEJOR descuento no acumulable que
corresponda; los marcados como acumulables se suman encima (en cascada).
El total de descuento de un artículo nunca supera MAXIMO_PORCENTAJE.

Si la colección no existe o falla la lectura, no se aplica ningún descuento
(el precio queda exactamente como antes).
"""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

TIPOS = ("cliente", "marca", "categoria")
MAXIMO_PORCENTAJE = Decimal("90")
CENTAVOS = Decimal("0.01")


def _texto(valor) -> str:
    return str(valor or "").strip().lower()


def _vigente(descuento: dict, ahora: datetime) -> bool:
    if not descuento.get("activo", True):
        return False
    for campo, comparar in (("desde", lambda f: ahora < f), ("hasta", lambda f: ahora > f)):
        fecha = descuento.get(campo)
        if isinstance(fecha, datetime):
            if fecha.tzinfo is None:
                fecha = fecha.replace(tzinfo=timezone.utc)
            if comparar(fecha):
                return False
    return True


def descuentos_vigentes(database, cliente_email: str | None) -> list[dict]:
    """Descuentos activos que pueden tocar a este cliente."""
    try:
        coleccion = getattr(database, "descuentos", None)
        if coleccion is None:
            return []
        email = _texto(cliente_email)
        cursor = coleccion.find({"activo": True})
        ahora = datetime.now(timezone.utc)
        resultado = []
        for descuento in cursor:
            if not isinstance(descuento, dict) or not _vigente(descuento, ahora):
                continue
            restringido = _texto(descuento.get("cliente_email"))
            if descuento.get("tipo") == "cliente":
                if not email or _texto(descuento.get("valor")) != email:
                    continue
            elif restringido and restringido != email:
                continue
            resultado.append(descuento)
        return resultado
    except Exception:
        return []


def _aplica(descuento: dict, producto: dict) -> bool:
    tipo = descuento.get("tipo")
    if tipo == "cliente":
        return True
    if tipo == "marca":
        return _texto(descuento.get("valor")) == _texto(producto.get("marca"))
    if tipo == "categoria":
        return _texto(descuento.get("valor")) == _texto(producto.get("categoria"))
    return False


def _porcentaje(descuento: dict) -> Decimal:
    try:
        valor = Decimal(str(descuento.get("porcentaje", 0)))
    except Exception:
        return Decimal("0")
    if not valor.is_finite() or valor <= 0:
        return Decimal("0")
    return min(valor, MAXIMO_PORCENTAJE)


def porcentaje_para_producto(descuentos: list[dict], producto: dict) -> tuple[Decimal, list[dict]]:
    """Devuelve (porcentaje total, descuentos usados) para un producto."""
    if producto.get("venta_habilitada") is False or producto.get("solo_consulta"):
        return Decimal("0"), []
    aplicables = [d for d in descuentos if _aplica(d, producto) and _porcentaje(d) > 0]
    if not aplicables:
        return Decimal("0"), []
    simples = [d for d in aplicables if not d.get("acumulable")]
    acumulables = [d for d in aplicables if d.get("acumulable")]
    usados = []
    factor = Decimal("1")
    if simples:
        mejor = max(simples, key=_porcentaje)
        usados.append(mejor)
        factor *= Decimal("1") - _porcentaje(mejor) / 100
    for descuento in acumulables:
        usados.append(descuento)
        factor *= Decimal("1") - _porcentaje(descuento) / 100
    total = ((Decimal("1") - factor) * 100).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    return min(total, MAXIMO_PORCENTAJE), usados


def descripcion(descuento: dict) -> str:
    etiquetas = {"cliente": "Cliente", "marca": "Marca", "categoria": "Rubro"}
    nombre = descuento.get("nombre") or f"{etiquetas.get(descuento.get('tipo'), '')} {descuento.get('valor', '')}".strip()
    return f"{nombre} ({_porcentaje(descuento).normalize():f}%)"


def calcular_linea(descuentos: list[dict], producto: dict, subtotal: Decimal) -> dict:
    """Descuento de una línea del pedido (subtotal ya con IVA incluido)."""
    porcentaje, usados = porcentaje_para_producto(descuentos, producto)
    if porcentaje <= 0:
        return {"porcentaje": 0.0, "monto": Decimal("0.00"), "detalle": []}
    monto = (Decimal(str(subtotal)) * porcentaje / 100).quantize(CENTAVOS, rounding=ROUND_HALF_UP)
    monto = min(max(monto, Decimal("0.00")), Decimal(str(subtotal)))
    return {
        "porcentaje": float(porcentaje),
        "monto": monto,
        "detalle": [descripcion(d) for d in usados],
        "ids": [str(d.get("_id")) for d in usados if d.get("_id") is not None],
    }
